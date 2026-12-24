"""tools/selftest_parts.py - Selbsttest in Teilen: Zerlegung und Arbeitsprozess (gestartet von tools/run_selftest.py).

`elucida/selftest.py` bleibt, wie sie ist. Beim Laden wird ihr Quelltext umgeschrieben (nur im Speicher): jedes
`with section:` läuft nur, wenn die Zeile gewählt ist, oder still als Vorbereitung für einen gewählten Abschnitt. Zeilen,
Titel, Meldungen und sections.tsv entstehen durch denselben Code wie im vollen Lauf (`selftest()`).

Einheit = ein Abschnitt auf oberster Ebene einer Gruppe; eine Schleife oder eine Hilfsfunktion mit Abschnitten
(`_panels_pages`) ist eine Einheit. Was eine Einheit von früheren braucht:
- Gruppen in eigenen Dateien (`selftest_*.py`, Aufruf mit `section` als Argument): stehen sie allein in ihrer Gruppe, läuft
  die Gruppe als Ganzes, sonst der Aufruf als eine Einheit; erwartet wird jede `with section:`-Zeile der Datei. Dateien und
  Gruppen findet die Zerlegung selbst; was sie nicht zuordnen kann, ist ein Fehler (`missing`), nie eine stille Lücke.
- Namen: aus dem Quelltext (gelesen, bevor der Abschnitt sie selbst setzt; auch in inneren Funktionen). Importe und
  einfache Hilfsfunktionen eines früheren Abschnitts stehen auch ohne ihn bereit,
- Dateien und Ordner `out / "name"`, die ein früherer Abschnitt zuerst nennt,
- Anfangszustand des Hauptfensters (sichtbar, Größe, offener Tab): wie im vollen Lauf an dieser Stelle, dort mit
  selftest_profile.py aufgezeichnet („state“ in der Tabelle; ohne Eintrag nur sichtbar/verborgen aus dem Quelltext).
  Verborgen zeichnen Tabs und Kacheln nicht, dann prüfte ein Abschnitt weniger.
- offenes Projekt: ab dem ersten Beispiel im Hauptfenster ist im vollen Lauf immer eines offen; ein Abschnitt, der keines
  öffnet, bekommt das Beispiel S3 (sonst sähen Prüfungen über alle Tabs und Tabellen nur leere),
- Zustand des Fensters: aus der Tabelle tools/selftest_parts.json (dort gemessen: läuft allein). Ohne Eintrag gilt ein
  Abschnitt als abhängig vom vorigen seiner Gruppe, außer er legt sich sein Fenster oder Projekt sichtbar selbst an.
"""
from __future__ import annotations

import ast
import builtins
import faulthandler
import gc
import json
import marshal
import os
import re
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(os.environ.get("ELUCIDA_ROOT") or Path(__file__).resolve().parent.parent).resolve()   # --root: anderer Arbeitsbaum
SOURCE = ROOT / "elucida" / "selftest.py"
TABLE = Path(__file__).with_suffix(".json")
_FN = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
# Abschnitt ohne Eintrag in der Tabelle: legt er sich Fenster oder Projekt selbst an?
_OWN = re.compile(r"\bdemo_pub(\"\])?(\.one)?\(|\bopen_demo(_publication)?\(|\b_own_window\(|\bMainWindow\(\)|\bcreate_project\(")
_OPEN = re.compile(r"\bdemo_pub(\"\])?(\.one)?\(w,|(?<![\w.])w\.open_(demo|project|publication)\w*\(")   # Projekt im Hauptfenster
_FILE = re.compile(r"""\bout / "(input" / "[^"]+|[^"]+)\"""")            # out / "x" bzw. out / "input" / "x"


# ---------------------------------------------------------------------------- Namen
class _Names(ast.NodeVisitor):
    """Lesen ('r'), Setzen ('w') und spätes Lesen aus inneren Funktionen ('R') in Auswertungsreihenfolge."""

    def __init__(self):
        self.ev = []

    def visit_Name(self, n):
        self.ev.append(("r" if isinstance(n.ctx, ast.Load) else "w", n.id))

    def visit_Subscript(self, n):
        if isinstance(n.value, ast.Name) and n.value.id == "ctx" and isinstance(n.slice, ast.Constant):
            self.ev.append(("r" if isinstance(n.ctx, ast.Load) else "w", n.slice.value))   # ctx["w"] = w
        self.generic_visit(n)

    def visit_Assign(self, n):
        self.visit(n.value)
        for t in n.targets:
            self.visit(t)

    def visit_AnnAssign(self, n):
        if n.value:
            self.visit(n.value)
        self.visit(n.target)

    def visit_AugAssign(self, n):
        self.visit(n.value)
        if isinstance(n.target, ast.Name):
            self.ev.append(("r", n.target.id))
        self.visit(n.target)

    def visit_NamedExpr(self, n):
        self.visit(n.value)
        self.visit(n.target)

    def visit_For(self, n):
        for x in [n.iter, n.target, *n.body, *n.orelse]:
            self.visit(x)

    def visit_Import(self, n):
        self.ev += [("w", (a.asname or a.name).split(".")[0]) for a in n.names]

    visit_ImportFrom = visit_Import

    def visit_ExceptHandler(self, n):
        if n.type:
            self.visit(n.type)
        if n.name:
            self.ev.append(("w", n.name))
        for x in n.body:
            self.visit(x)

    def _function(self, n):
        a = n.args
        for d in [*a.defaults, *(x for x in a.kw_defaults if x), *getattr(n, "decorator_list", [])]:
            self.visit(d)
        sub = _Names()
        for x in n.body if isinstance(n.body, list) else [n.body]:
            sub.visit(x)
        outer = {k for x in ast.walk(n) if isinstance(x, (ast.Nonlocal, ast.Global)) for k in x.names}
        local = {x.arg for x in [*a.args, *a.posonlyargs, *a.kwonlyargs, a.vararg, a.kwarg] if x}
        local |= {k for e, k in sub.ev if e == "w"} - outer
        self.ev += [("R", k) for k in dict.fromkeys([k for e, k in sub.ev if e != "w" and k not in local] + sorted(outer))]
        if not isinstance(n, ast.Lambda):
            self.ev.append(("w", n.name))

    visit_FunctionDef = visit_AsyncFunctionDef = visit_Lambda = _function

    def visit_ClassDef(self, n):
        for b in n.bases:
            self.visit(b)
        sub = _Names()
        for x in n.body:
            sub.visit(x)
        local = {k for e, k in sub.ev if e == "w"}
        self.ev += [("R", k) for e, k in sub.ev if e != "w" and k not in local]
        self.ev.append(("w", n.name))

    def _comprehension(self, n):
        sub = _Names()
        for g in n.generators:
            for x in [g.iter, g.target, *g.ifs]:
                sub.visit(x)
        for x in [n.key, n.value] if isinstance(n, ast.DictComp) else [n.elt]:
            sub.visit(x)
        local = {x.id for g in n.generators for x in ast.walk(g.target) if isinstance(x, ast.Name)}
        self.ev += [(e, k) for e, k in sub.ev if k not in local]

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _comprehension


def _names(nodes):
    """-> (gelesen, bevor hier gesetzt; hier gesetzt)."""
    v = _Names()
    for n in nodes:
        v.visit(n)
    written = {k for e, k in v.ev if e == "w"}
    seen, need = set(), set()
    for e, k in v.ev:
        if e == "w":
            seen.add(k)
        elif (e == "r" and k not in seen) or (e == "R" and k not in written):
            need.add(k)
    return need, written


def _light(n):
    """Zeile eines Abschnitts, die auch ohne ihn laufen kann: Import oder Hilfsfunktion ohne berechnete Vorgaben."""
    return isinstance(n, (ast.Import, ast.ImportFrom)) or isinstance(n, ast.FunctionDef) and not n.decorator_list \
        and all(isinstance(d, ast.Constant) for d in [*n.args.defaults, *(k for k in n.args.kw_defaults if k)])


def _soft(section, known, last):
    """Namen, die ein nicht gewählter Abschnitt trotzdem liefert (`_Wrap`, else-Zweig) -> was sie selbst brauchen:
    {Name: ({eigene Namen des Abschnitts}, {früher gesetzte: Einheit})}."""
    light = [n for n in section.body if _light(n)]
    heavy = _names([n for n in section.body if not _light(n)])[1]
    res = {}
    for n in light:
        need, written = _names([n])
        for x in written - heavy:
            own = set(res) | heavy
            res[x] = need - known, {k: last[k] for k in need - known if k in last}
    for x, (need, before) in res.items():
        res[x] = {k for k in need if k in res or k in heavy}, {k: i for k, i in before.items() if k not in res and k not in heavy}
    return res


def _resolve(u, units):
    """Namen -> Einheiten, die laufen müssen; Importe und Hilfsfunktionen früherer Abschnitte kosten nichts."""
    out, seen, todo = set(u.files), set(), list(u.need.items())
    while todo:
        x, i = todo.pop()
        if (x, i) in seen:
            continue
        seen.add((x, i))
        if x not in units[i].soft:
            out.add(i)
            continue
        own, before = units[i].soft[x]
        todo += [(k, i) for k in own] + list(before.items())
    return out


# ---------------------------------------------------------------------------- Zerlegung
class Unit:
    """Ein Abschnitt (oder Schleife/Hilfsfunktion mit Abschnitten): line, group, key, lines (alle `with section:`)."""

    def __init__(self, group, line, end, lines, key):
        self.group, self.line, self.end, self.lines, self.key = group, line, end, lines, key
        self.names, self.after, self.known, self.own, self.window, self.sure = set(), set(), False, False, True, False
        self.solo = self.demo = False
        self.state = ""                                          # „1 1440x900 cv S3“: sichtbar, Größe, Tab, Projekt
        self.whole, self.ext = False, []                         # ganze Gruppe; [(Datei, [Zeilen])] mit ihren Abschnitten
        self.seconds, self.mb, self.loop, self.bare, self.shown = 10.0, 0, False, False, False

    @property
    def rows(self):
        """Zeilen, die im Ergebnis stehen müssen: {(Datei, Zeile): darf mehrfach}."""
        if self.ext or self.whole:                               # ganze Gruppe ohne bekannte Datei: {}, `judge` verlangt eine Zeile
            return {(f, k): True for f, v in self.ext for k in v}
        return {(SOURCE.name, k): self.loop for k in self.lines}


def _is_section(n):
    return isinstance(n, ast.With) and isinstance(n.items[0].context_expr, ast.Name) and n.items[0].context_expr.id == "section"


def _handed(n):
    """Aufruf, der `section` weiterreicht (Abschnitte in einer eigenen Datei)?"""
    return isinstance(n, ast.Call) and any(
        isinstance(a, ast.Name) and a.id == "section" or isinstance(a, ast.Subscript) and ast.unparse(a) == "ctx['section']"
        for a in [*n.args, *(k.value for k in n.keywords)])


def _files(calls, scope):
    """Dateien hinter solchen Aufrufen (`X.run(section, …)`, X aus einem Import in scope) -> [(Datei, [Zeilen])]."""
    names = {}
    for x in ast.walk(scope):
        if isinstance(x, (ast.Import, ast.ImportFrom)):
            for a in x.names:
                full = f"{x.module}.{a.name}" if isinstance(x, ast.ImportFrom) else a.name
                names[a.asname or a.name.split(".")[0]] = full
    res = []
    for c in calls:
        x = c.func
        while isinstance(x, ast.Attribute):
            x = x.value
        full = names.get(x.id, "") if isinstance(x, ast.Name) else ""
        for p in (full, full.rpartition(".")[0]):                  # Modul oder Funktion daraus
            f = ROOT.joinpath(*p.split(".")).with_suffix(".py") if p.startswith("elucida.") else None
            if f and f.is_file():
                res.append((f.name, section_lines(f)))
                break
    return [(f, v) for f, v in res if v]


def section_lines(path):
    return sorted(n.lineno for n in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))) if _is_section(n))


def missing(units):
    """Abschnitte im Quelltext, die zu keiner Einheit gehören -> Meldungen."""
    have = {k for u in units for k in u.rows}
    res = []
    for f in sorted((ROOT / "elucida").glob("selftest*.py")):
        gap = [k for k in section_lines(f) if (f.name, k) not in have]
        if gap and f.name != "selftest_smoke.py":
            res.append(f"{f.name}: section(s) at line {', '.join(map(str, gap[:8]))}{' ...' if len(gap) > 8 else ''} belong to no group")
    return res


def _key(group, text):
    """Name eines Abschnitts, der Verschieben übersteht: Gruppe + erster Kommentar, sonst erste Meldung."""
    head = "\n".join(text.split("\n")[:3])
    m = re.search(r"#\s*(.+)", head) or re.search(r"report\.append\(\s*f?[\"'](.+?)[\"']", text)
    return f"{group}: " + re.sub(r"\s+", " ", m.group(1) if m else (text.split("\n") + [""])[1] or text).strip()[:90].strip()


def _shown(nodes, shown):
    """Sichtbarkeit des Hauptfensters nach diesen Zeilen: `w.show()`/`w.hide()`; Zweige für ein anderes System laufen
    nicht, ein `hide` unter einer anderen Bedingung stellt nur wieder her, was vorher war."""
    before = shown

    def walk(n, cond):
        nonlocal shown
        if isinstance(n, ast.If):
            test = ast.unparse(n.test)
            if test in ("sys.platform != 'win32'", "sys.platform == 'win32'"):
                on = (os.name == "nt") == (test == "sys.platform == 'win32'")
                for x in n.body if on else n.orelse:
                    walk(x, cond)
                return
            cond = True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                and n.func.value.id == "w" and n.func.attr in ("show", "hide"):
            shown = n.func.attr == "show" or cond and before
        for x in ast.iter_child_nodes(n):
            walk(x, cond)
    for n in nodes:
        walk(n, False)
    return shown


def analyse(source=SOURCE, table=TABLE, trust=False):
    """-> (Einheiten in Laufreihenfolge, GROUP_NEEDS, Syntaxbaum). trust: Abschnitte ohne Eintrag gelten als allein
    lauffähig (zum Messen mit --learn), statt am vorigen zu hängen."""
    text = Path(source).read_text(encoding="utf-8")
    rows, tree = text.split("\n"), ast.parse(text)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    order, needs = [], {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            if n.targets[0].id == "_GROUP_FUNCS":
                order = [e.id for e in n.value.elts]
            elif n.targets[0].id == "GROUP_NEEDS":
                needs = ast.literal_eval(n.value)
    known = set(dir(builtins)) | _names([n for n in tree.body if not isinstance(n, ast.FunctionDef)])[1] | set(funcs)
    found = {name: [x.lineno for x in ast.walk(f) if _is_section(x)] for name, f in funcs.items()
             if name in order or not name.startswith("_g_")}
    units, last, used, files = [], {}, {}, {}

    def add(group, nodes, own_names=frozenset(), whole=False):
        a, b = nodes[0].lineno, max(n.end_lineno for n in nodes)
        lines = sorted(k for v in found.values() for k in v if a <= k <= b)
        body = "\n".join(rows[a - 1:b])
        k = _key(group, "\n".join(rows[lines[0] - 1:b]) if lines else body)
        used[k] = used.get(k, 0) + 1
        u = Unit(group, a, b, lines, k if used[k] == 1 else f"{k} #{used[k]}")
        calls = [] if len(nodes) == 1 and _is_section(nodes[0]) else [c for n in nodes for c in ast.walk(n) if _handed(c)]
        if calls and not lines:
            u.lines = [nodes[0].lineno]
            u.ext = _files(calls, funcs["_g_" + group])
        need, written = _names(nodes)
        u.need = {x: last[x] for x in need - known - own_names if x in last}
        u.soft = _soft(nodes[0], known, last) if len(nodes) == 1 and not whole and _is_section(nodes[0]) else {}
        u.own, u.window, u.loop = bool(_OWN.search(body)), whole or "w" in need, whole or len(lines) > 1
        u.bare = not (u.own or u.window)                         # ohne Fenster: Rechenkern, Leser, Schreiber
        u.opens, u.nodes = bool(_OPEN.search(body)), nodes
        units.append(u)
        for x in written if not whole else ():                   # Einheit aus einer Funktion: Namen bleiben darin
            last[x] = len(units) - 1
        # Datei/Ordner, den ein früherer Abschnitt anlegt
        u.files = {files.setdefault(x, len(units) - 1) for x in set(_FILE.findall(body)) - {"input"}}

    for name in order:
        f, group = funcs[name], name[3:]
        tries = [n for n in f.body if isinstance(n, ast.Try)]
        head = [n for n in f.body if not isinstance(n, (ast.If, ast.Try))]
        body = tries[0].body if tries else f.body
        # ohne „if name in ctx“ am Anfang (panels): Hilfen über den Abschnitten, Vorbereitung dazwischen -> eine Einheit
        plain = any(isinstance(n, ast.FunctionDef) for n in head)
        called = [g for g, v in found.items() if v and g not in order
                  and any(isinstance(x, ast.Name) and x.id == g for x in ast.walk(f))]
        if not called and not any(a <= k <= b for k in found.get(name, ()) for a, b in [(f.lineno, f.end_lineno)]):
            add(group, f.body, _names(f.body)[1], whole=True)      # Gruppe ohne eigene Abschnitte: als Ganzes
            u = units[-1]
            u.whole, u.lines, u.window = True, [f.lineno], "w" in _names(f.body)[0] or not u.ext
            u.bare = not (u.own or u.window)
            u.key = f"{group}: whole group" + (f" ({', '.join(x for x, _ in u.ext)})" if u.ext else "")
        elif plain:
            add(group, body, _names(head)[1], whole=True)
        else:
            for n in body:
                add(group, [n], _names(head)[1])
        for g in called:
            add(group, [n for n in funcs[g].body if not isinstance(n, ast.Expr)], _names(funcs[g].body)[1], whole=True)
    first = next(i for i, u in enumerate(units) if u.lines)            # „start“: Fenster, Projekt, Beispieldateien
    shown = False                                                      # Hauptfenster im vollen Lauf hier sichtbar?
    for u in units:
        u.shown = shown
        shown = _shown(u.nodes, shown)
    for u in units:
        u.names = _resolve(u, units)
    tab = json.loads(Path(table).read_text(encoding="utf-8")) if Path(table).exists() else {}
    index = {u.key: i for i, u in enumerate(units)}
    first_open = next((i for i, u in enumerate(units) if i > first and u.opens and _OWN.search("\n".join(rows[u.line - 1:u.end]))),
                      len(units))
    prev = {}
    for i, u in enumerate(units):
        e = tab.get(u.key)
        u.after = u.names - {i}
        if u.window and i > first:
            u.after.add(first)
        if e:
            u.known, u.seconds, u.mb = "after" in e, e.get("s", u.seconds), e.get("mb", 0)
            u.sure = u.known and "s" in e                                # Stufe gemessen und bestanden
            u.solo = bool(e.get("solo"))                                 # nur in einem eigenen Prozess
            u.state = e.get("state", "") if u.window else ""
            if u.state:
                u.shown = u.state[0] == "1"
        if u.known or trust:
            for k in e["after"] if u.known else ():
                if k in ("window", "demo"):                     # braucht das Hauptfenster nur als Umgebung (Stil, Schrift)
                    u.after.add(first)
                    u.demo |= k == "demo"                       # irgendein offenes Projekt: S3 des Beispiels (Arbeitsprozess)
                elif k == "prev":
                    u.after |= {prev[u.group]} if u.group in prev else set()
                elif k == "group":
                    u.after |= _chain(units, needs, i, prev)
                elif k in index and index[k] < i:
                    u.after.add(index[k])
        elif u.group != units[first].group and u.window and not u.own and u.lines:
            u.after |= _chain(units, needs, i, prev)
        if u.window and u.lines and not u.opens and (
                u.state.endswith((" S2", " S3")) if u.state else i > first_open and not (u.after - {first})):
            u.demo = True
        if u.whole:                                            # viele Abschnitte, ein roter lässt die nächsten Gruppen kippen
            u.solo = True
        if u.lines:
            prev[u.group] = i
    return units, needs, tree


def _chain(units, needs, i, prev):
    """Alles, was im vollen Lauf für die Gruppe vorher da ist (GROUP_NEEDS), dazu der vorige Abschnitt der Gruppe."""
    g = units[i].group
    if g in prev:
        return {prev[g]}
    return {k for k in range(i) if units[k].group in needs.get(g, ())}


def closure(units, i, seen=None):
    """Alle Einheiten, die vor i laufen müssen (ohne i)."""
    seen = set() if seen is None else seen
    for k in units[i].after:
        if k not in seen:
            seen.add(k)
            closure(units, k, seen)
    return seen


# ---------------------------------------------------------------------------- Umschreiben
class _Wrap(ast.NodeTransformer):
    """`with section:` -> `if _want(ZEILE): with _pick(ZEILE, section):` mit den Zeilennummern des Originals."""

    inside = False                                               # in einer Gruppe mit eigenen Abschnitten

    def visit_FunctionDef(self, n):
        keep = self.inside
        if n.name.startswith("_g_"):
            self.inside = any(_is_section(x) for x in ast.walk(n))
        self.generic_visit(n)
        self.inside = keep
        return n

    def visit_Expr(self, n):
        """`X.run(section, …)` neben Abschnitten -> `if _want(ZEILE): X.run(_pick(ZEILE, section), …)`."""
        self.generic_visit(n)
        if not self.inside or not _handed(n.value):
            return n
        load, line = ast.Load(), ast.Constant(n.lineno)
        n.value.args = [ast.Call(ast.Name("_pick", load), [line, a], []) if ast.unparse(a) in ("section", "ctx['section']") else a
                        for a in n.value.args]
        new = ast.If(ast.Call(ast.Name("_want", load), [line], []), [n], [])
        for x in ast.walk(new):
            if not hasattr(x, "lineno"):
                x.lineno = x.end_lineno = n.lineno
                x.col_offset = x.end_col_offset = n.col_offset
        return new

    def visit_With(self, n):
        if _is_section(n):
            keep, self.inside = self.inside, False
            self.generic_visit(n)
            self.inside = keep
        else:
            self.generic_visit(n)
            return n
        load = ast.Load()
        line = ast.Constant(n.lineno)
        n.items[0].context_expr = ast.Call(ast.Name("_pick", load), [line, ast.Name("section", load)], [])
        # nicht gewählt: Importe und Hilfsfunktionen trotzdem bereitstellen (spätere Abschnitte benutzen sie)
        rest = [ast.Try([x], [ast.ExceptHandler(ast.Name("ImportError", load), None, [ast.Pass()])], [], [])
                if not isinstance(x, ast.FunctionDef) else x for x in n.body if _light(x)]
        new = ast.If(ast.Call(ast.Name("_want", load), [line], []), [n], rest)
        at = n.items[0]
        extra = [y for t in rest if isinstance(t, ast.Try) for y in (t, t.handlers[0], t.handlers[0].type, t.handlers[0].body[0])]
        for x in [new, *extra, *ast.walk(new.test), *ast.walk(at.context_expr)]:
            if not hasattr(x, "lineno"):
                x.lineno = x.end_lineno = n.lineno
                x.col_offset = x.end_col_offset = n.col_offset
        return new


def compiled(tree, source=SOURCE):
    return marshal.dumps(compile(ast.fix_missing_locations(_Wrap().visit(tree)), str(source), "exec"))


# ---------------------------------------------------------------------------- Arbeitsprozess
def work(spec_file):
    """Ein Prozess: gewählte Zeilen laufen und zählen, Vorbereitungen laufen still. Ergebnis worker.json (fehlt sie, ist
    der Prozess abgestürzt); now.txt = Abschnitt, der gerade läuft."""
    t_start = time.perf_counter()
    spec = json.loads(Path(spec_file).read_text(encoding="utf-8"))
    out = Path(spec["out"])
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["ELUCIDA_SELFTEST_DEMO"] = spec["demo"]
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    import types
    run, prep = set(spec["run"]), set(spec["prep"])
    mod = types.ModuleType("elucida.selftest")
    mod.__file__, mod.__package__ = str(SOURCE), "elucida"
    sys.modules["elucida.selftest"] = mod
    exec(marshal.loads(Path(spec["code"]).read_bytes()), mod.__dict__)
    import elucida
    elucida.selftest = mod
    from elucida import selftest_smoke as SMOKE
    from elucida.core import images as IMG

    # eigener Datenordner: Beispielprojekt, Vorlage, Symbole und crash.log teilen sich sonst alle Prozesse
    real_dir, own = IMG.app_data_dir, out / "appdata"
    IMG.app_data_dir = lambda base=None: real_dir(own if base is None else base)
    own.mkdir(parents=True, exist_ok=True)
    real_model = IMG.model_path
    IMG.model_path = lambda existing_only=False: _user_model(IMG, real_dir) or real_model(existing_only)

    prep_rows, held = [], []

    class Quiet(mod._Section):
        """Vorbereitung: Meldungen der Abschnitte nie als OK in den Bericht."""

        def __enter__(self):
            self.main = mod._current
            self.keep = len(self.main.report)
            super().__enter__()
            self.line = self.now
            return self

        def __exit__(self, *a):
            res = super().__exit__(*a)
            del self.main.report[self.keep:]
            return res

        def _title(self):
            return ""

    quiet = Quiet([], echo=False)
    quiet.rows = prep_rows
    done_lines = []

    def want(line):
        return line in run or line in prep

    shown, opened, states = set(spec["shown"]), set(spec["open"]), {int(k): v for k, v in spec["states"].items()}
    first_p = []

    def pick(line, section):
        (out / "now.txt").write_text(str(line), encoding="utf-8")
        faulthandler.dump_traceback_later(840, file=sys.__stderr__)                 # hängt der Abschnitt, steht die Stelle im Log (STALL_S)
        w = sys._getframe(1).f_locals.get("w")                 # Hauptfenster sichtbar oder verborgen wie im vollen Lauf
        if isinstance(w, mod.MainWindow) and w.isVisible() != (line in shown):
            w.setVisible(line in shown)
            mod.QApplication.processEvents()
        if isinstance(w, mod.MainWindow):                      # offenes Projekt wie im vollen Lauf: keins oder das erste
            want_p = states[line].split(None, 3)[3] if line in states else None
            now_p = os.path.basename(w.project_dir) if w.project_dir else "-"
            if now_p != "-" and not first_p:
                first_p.append(w.project_dir)                  # Projekt des ersten Abschnitts („projekt_test“)
            if want_p != now_p and (want_p == "-" or first_p and want_p == os.path.basename(first_p[0])):
                w.close_project() if want_p == "-" else w.open_project(first_p[0], ask=False, recent=False)
                mod.QApplication.processEvents()
        if line in opened and not (w.project_dir and os.path.basename(w.project_dir) == "S3"):   # im vollen Lauf offen
            folder = out / f"open_{line}"
            sys._getframe(1).f_locals["ctx"]["demo_pub"](w, folder)
            w.open_project(folder / "S3")
            mod.QApplication.processEvents()
        if line in states and isinstance(w, mod.MainWindow):
            size, tab = states[line].split()[1:3]
            size = [int(x) for x in size.split("x")]
            if [w.width(), w.height()] != size:
                w.resize(*size)
            if w.project_dir and tab in w._tab_keys and w._tab_key != tab:
                w.show_tab(tab)
            mod.QApplication.processEvents()
        if line in run or section.out is None:                 # ohne out: Abschnitt im Abschnitt (gibt es oben nicht)
            section.min_rows = min(20, len(section.rows))      # Selbstprüfung des Selbsttests: so viele Zeilen sind da
            done_lines.append(line)
            return section
        mod._current, quiet.now = section, line
        return quiet

    def whole(f, line):
        """Gruppe als Ganzes: Abschnitte stehen in einer eigenen Datei."""
        def run_group(ctx):
            w = ctx.get("w")                                   # noqa: F841 - pick liest Fenster und ctx aus diesem Rahmen
            if want(line):
                new = dict(ctx, section=pick(line, ctx["section"]))
                f(new)
                ctx.update((k, v) for k, v in new.items() if k != "section")
        return run_group

    mod._want, mod._pick = want, pick
    record = mod._Section._record

    def on_record(sec, *a):
        record(sec, *a)
        if sec.out is not None and Path(sec.out) == out:       # nicht die Probe-Abschnitte, die _Section prüfen
            r = sec.rows[-1]                                   # wie sections.tsv, mit Datei (Zeilen sind je Datei gezählt)
            with open(out / "rows.tsv", "a", encoding="utf-8") as fh:
                fh.write(f"{r[5]}\t{r[0]}\t{r[1]}\t{r[2]:.1f}\t{r[3]}\n")
    mod._Section._record = on_record
    if not spec["smoke"]:
        SMOKE.run = lambda *a, **k: None
    names = [g for g in mod.GROUPS[1:] if g in spec["groups"]]
    lost = set(spec["groups"]) - set(names) - {"smoke"}
    assert not lost, f"groups unknown to the selftest: {sorted(lost)}"
    mod._GROUP_FUNCS = tuple(whole(f, spec["whole"][g]) if g in spec["whole"] else f
                             for g in names for f in [mod._GROUP_FUNCS[mod.GROUPS.index(g) - 1]])
    mod.GROUPS = ("smoke", *names)
    prof = None
    if spec.get("profile"):
        sys.path.insert(0, str(Path(__file__).parent))
        import selftest_profile
        prof = selftest_profile.install(mod, out)

    release = mod.MW.release_widgets
    t_import = time.perf_counter() - t_start
    code = mod.selftest(str(out), spec["isnet"])
    faulthandler.cancel_dump_traceback_later()
    # Jeder Prozess prüft am Ende, was der volle Lauf einmal am Ende prüft (Abschnitte „layout items“ und „Quit“)
    from PySide6.QtWidgets import QApplication, QWidget
    import shiboken6
    end = ""
    try:
        held = mod._held_qt_items("worker end")
        if set(held) == {"QPainter"}:                          # liegt bei Qt auf dem Stapel (nie Adresse eines neuen Objekts):
            gc.collect()                                       # nur melden, was nach dem Aufräumen bleibt (abgefangene Fehler
            held = mod._held_qt_items("after gc")              # beim Zeichnen halten die Aufrufkette bis dahin fest)
        last = getattr(sys, "last_exc", None)                  # Fehler in einem Slot oder beim Zeichnen hält seine Frames fest
        assert not held, f"held Qt-owned wrappers: {held[:10]}" + (
            "; last error in a slot: " + "".join(traceback.format_exception(last)[-6:]) if last else "")
        release(QApplication.instance())
        left = [type(o).__name__ for o in shiboken6.getAllValidWrappers() if isinstance(o, QWidget)]
        assert not QApplication.topLevelWidgets() and not left, f"widgets left: {left[:10]}"
    except Exception as ex:                                    # noqa: BLE001 - gehört ins Ergebnis, nicht nur ins Log
        end = f"{type(ex).__name__}: {ex}"
    if prof:
        prof.close()
    bad = [f"line {r[0]}: {r[4]}" for r in prep_rows if r[3] == "FAILED"]
    (out / "worker.json").write_text(json.dumps(dict(
        code=code, end=end, prep_failed=bad, prep_s=sum(r[2] for r in prep_rows), import_s=t_import,
        ran=done_lines, wall_s=time.perf_counter() - t_start)), encoding="utf-8")
    sys.stdout.flush()
    return code or (3 if end or bad else 0)


def _user_model(IMG, real_dir):
    """ISNet-Modell des Nutzers (179 MB) nicht je Prozess laden: nur lesen, wo es liegt."""
    p = real_dir() / "models" / IMG.MODEL_NAME
    return p if p.exists() and p.stat().st_size > 1e6 else None


if __name__ == "__main__":
    sys.exit(work(sys.argv[1]))
