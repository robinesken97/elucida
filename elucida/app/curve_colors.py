"""Kurvenfarben: die bisherige Palette oder eine für Farbsehschwäche geprüfte (Menü Format, „Kurvenfarben“).

Zustand je Verbindung in `MainWindow.curve_colors`: {"palette": "safe", "tabs": [Tabs, deren Farben sich aus der Position
der Kurve ergeben und schon umgestellt sind]}. Fehlt er, gilt überall die bisherige Palette: vorhandene Kurven wechseln nur
mit „Auf vorhandene Kurven anwenden“, nie von selbst."""
from elucida.app.i18n import T
from elucida.tabs import base as TABS

# „safe“: gleiche Reihenfolge der Farbtöne wie `TABS.PALETTE`. Je zwei Farben unterscheiden sich normalsichtig um mindestens
# 23, mit Protanopie, Deuteranopie und Tritanopie (Machado 2009, volle Stärke) um mindestens 12 (CIEDE2000), auf hellem und
# dunklem Grund (`canvas_theme.dark_pixels`); Kontrast zum Papier mindestens 3:1. Der Selbsttest rechnet beides nach.
SAFE = ["#000000", "#c41462", "#004e9d", "#897600", "#9d4eff", "#c47662", "#009db1", "#763b14"]
PALETTES = {"classic": TABS.PALETTE, "safe": SAFE}
SETTING = "ui/curve_palette"                                 # zuletzt gewählt: gilt für neue Verbindungen und Vergleiche
BY_PLACE = ("uvkin", "cv", "sec", "hcell")                   # Tabs mit Farben nach der Position der Kurve
MORE_LS = ("dashdot", "dotted")                              # ab der neunten bzw. 17. Kurve (gestrichelt sind Rechnungen)
DASH = {"dashdot": "-.", "dotted": ":"}


def name_of(main):
    """Gewählte Palette der Verbindung; in einem Vergleich und ohne Verbindung die zuletzt gewählte."""
    if main.project_dir and not main.active_comparison():
        name = main.curve_colors.get("palette")
    else:
        name = main.settings.value(SETTING, "")
    return name if name in PALETTES else "classic"


def by_place(main, tab, k):
    """Farbe und Linienart der k-ten Kurve eines Tabs aus `BY_PLACE`. Bisherige Palette: nur Farben, wie immer."""
    if tab not in (main.curve_colors.get("tabs") or ()):
        return TABS.PALETTE[k % len(TABS.PALETTE)], "-"
    return SAFE[k % len(SAFE)], ("-", *DASH.values())[k // len(SAFE) % 3]


def next_look(main, curves):
    """{"color": …} einer neuen Kurve: die erste freie Farbe; sind alle vergeben, dazu eine andere Linienart ("ls")."""
    pal, used = PALETTES[name_of(main)] if main is not None else TABS.PALETTE, [(c.get("color"), c.get("ls")) for c in curves]
    for c in pal:
        if c not in [u for u, _ls in used]:
            return {"color": c}
    for ls in MORE_LS:
        for c in pal:
            if (c, ls) not in used:
                return {"color": c, "ls": ls}
    return {"color": pal[len(used) % len(pal)]}


def member_dash(members, m):
    """Linienart einer Verbindung im Vergleich: die eigene, solange eine andere dieselbe Farbe trägt."""
    twin = any(x is not m and x.get("on", True) and x.get("color") == m.get("color") for x in members)
    return DASH.get(m.get("ls"), "-") if twin else "-"


def choose(main, name):
    """Palette für neue Kurven wählen; Tabs ohne Daten stellen ihre Farben nach Position gleich mit um."""
    main.settings.setValue(SETTING, name)
    if not main.project_dir or main.active_comparison():
        return
    main.curve_colors = dict(main.curve_colors, palette=name, tabs=_tabs(main, name, main.get_state(), False))
    _clean(main)
    main.push_undo()


def start_state(settings):
    """Zustand einer neuen Verbindung ("colors")."""
    name = settings.value(SETTING, "")
    return {"palette": name, "tabs": list(BY_PLACE)} if name in PALETTES and name != "classic" else {}


def _tabs(main, name, state, all_):
    now = set(main.curve_colors.get("tabs") or ())
    for k in BY_PLACE:
        st = state.get(k) or {}
        if all_ or not (st.get("entries") or st.get("files") or st.get("spec_files")):
            now = now | {k} if name != "classic" else now - {k}
    return sorted(now)


def _clean(main):
    if main.curve_colors.get("palette") == "classic":
        main.curve_colors.pop("palette")
    if not main.curve_colors.get("tabs"):
        main.curve_colors.pop("tabs", None)


def _map(name):
    """Farbe der jeweils anderen Palette -> Farbe an derselben Stelle; selbst gewählte Farben bleiben."""
    other = PALETTES["classic" if name != "classic" else "safe"]
    return dict(zip(other, PALETTES[name]))


def apply_existing(main):
    """Vorhandene Kurven auf die gewählte Palette umstellen -> wie viele gespeicherte Farben sich geändert haben. Ein
    Schritt für „Rückgängig“; im offenen Vergleich nur dieser."""
    name, n = name_of(main), 0
    conv = _map(name)
    cmp_ = main.active_comparison()
    if cmp_:
        for m in cmp_.tab.st["members"]:
            if m.get("color") in conv and conv[m["color"]] != m["color"]:
                m["color"], n = conv[m["color"]], n + 1
        if n:
            cmp_.tab.fill_members()
            cmp_.tab.timer.start()
        return n
    main.push_undo()
    state = main.get_state()
    for key, part in (("overlay", "entries"), ("hcell", "entries"), ("cv", "files")):
        for e in (state.get(key) or {}).get(part) or []:
            if e.get("color") in conv and conv[e["color"]] != e["color"]:
                e["color"], n = conv[e["color"]], n + 1
    own = (state.get("uvkin") or {}).get("series_colors") or {}
    for k, c in own.items():
        if conv.get(c, c) != c:
            own[k], n = conv[c], n + 1
    before = list(main.curve_colors.get("tabs") or [])
    tabs = _tabs(main, name, state, True)
    filled = {k for k in BY_PLACE if any((state.get(k) or {}).get(x) for x in ("entries", "files", "spec_files"))}
    n += len((set(tabs) ^ set(before)) & filled)
    colors = dict(main.curve_colors, tabs=tabs)
    if not tabs:
        colors.pop("tabs")
    if colors:
        state["colors"] = colors
    else:
        state.pop("colors", None)
    main.set_state(state, partial=True)
    main.push_undo()
    return n


def menu(main, parent):
    """Untermenü „Kurvenfarben“; Haken und Freigabe folgen beim Öffnen der Verbindung bzw. dem Vergleich."""
    from PySide6.QtGui import QAction, QActionGroup
    m, grp, acts = parent.addMenu(T("pal_menu")), QActionGroup(parent), {}
    for name in PALETTES:
        a = acts[name] = QAction(T("pal_" + name), parent, checkable=True)
        a.triggered.connect(lambda _=False, name=name: choose(main, name))
        grp.addAction(a)
        m.addAction(a)
    m.addSeparator()

    def apply_():
        n = apply_existing(main)
        main.notify(T("pal_done") if n else T("pal_none"), links=[(T("act_undo"), main.undo)] if n else [])
    old = QAction(T("pal_apply"), parent, triggered=lambda: apply_())
    m.addAction(old)

    def sync():
        for name, a in acts.items():
            a.setChecked(name_of(main) == name)
        old.setEnabled(bool(main.project_dir or main.active_comparison()))
    m.aboutToShow.connect(sync)
    sync()
    main.palette_actions = dict(acts, apply=old)
    return m