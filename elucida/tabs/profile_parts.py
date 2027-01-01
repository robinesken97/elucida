"""Teile des Energieprofils: Strukturen an den Stufen, Pfeile mit gerechneten Barrieren, Konformere, Tabellen und Methodentext.
Zustand in `prof` (jeder Schlüssel nur, wenn benutzt, damit eingefügte Profile alter Pfade gültig bleiben):
`barriers` [{id, a, b, sym, both, color, x, label_dx/dy}], `struct_w` (gemeinsamer Maßstab, % der Plotbreite),
`species[uid]`: `conformers` [{uid, g}], `conf_mode`, `conf_g`; `si` {energies, conformers, methods, coords}."""
import html
from decimal import Decimal

import numpy as np

from elucida.app.i18n import T
from elucida.core import conformers as CONF
from elucida.core import uvvis as core
from elucida.tabs import level_texts as LT

STRUCT_W = 18.0                                             # breiteste Struktur in % der Plotbreite
# Zeichen eines Pfeils: der Nutzer wählt es, das Programm entscheidet nie, was ein Übergangszustand ist
SYMBOLS = {"act": "Δ{k}$^{{‡}}$", "ddact": "ΔΔ{k}$^{{‡}}$", "diff": "Δ{k}", "ddiff": "ΔΔ{k}", "none": ""}


# -- Strukturen ---------------------------------------------------------------------------------------------------------
def graph_key(els, bonds):
    """Kanonische Kennung des Bindungsnetzes der Schweratome samt Zahl ihrer H (ohne Bindungsordnung und Ladung)."""
    from rdkit import Chem
    h, keep = {}, {}
    m = Chem.RWMol()
    for i, el in enumerate(els):
        if el not in ("H", "D"):
            a = Chem.Atom(el)
            a.SetNoImplicit(True)
            keep[i] = m.AddAtom(a)
    for a, b in bonds:
        for x, y in ((a, b), (b, a)):
            if x not in keep and y in keep:
                h[y] = h.get(y, 0) + 1
        if a in keep and b in keep:
            m.AddBond(keep[a], keep[b], Chem.BondType.SINGLE)
    for i, k in keep.items():
        m.GetAtomWithIdx(k).SetIsotope(100 + h.get(i, 0))
    return Chem.MolToSmiles(m)


def structure_match(tab, e, path):
    """Passt eine gezeichnete Struktur zur Rechnung? „same“: gleiche Atome und Bindungen, „formula“: nur gleiche Summenformel (ein
    Übergangszustand hat die Formel seines Edukts), sonst None."""
    from elucida.core import chem as CHEM
    g = tab.geometry(e)
    if g is None:
        return None
    try:
        d = CHEM.drawn_molecule(path)
    except Exception:                                       # nicht sicher lesbar: nichts behaupten
        return None
    els, bonds = list(g[1]), g[3]
    drawn = [a["symbol"] for a in d["atoms"]] + ["H"] * sum(a["h"] for a in d["atoms"])
    if sorted("H" if x == "D" else x for x in drawn) != sorted("H" if x == "D" else x for x in els):
        return None
    n = len(d["atoms"])
    db = [(b["a"], b["b"]) for b in d["bonds"]]
    for i, a in enumerate(d["atoms"]):
        db += [(i, n + k) for k in range(a["h"])]
        n += a["h"]
    try:
        return "same" if graph_key(drawn, db) == graph_key(els, bonds) else "formula"
    except Exception:
        return "formula"


def structure_widths(pages, structures, cfg):
    """Breiten (Anteil der Plotbreite) in gemeinsamem Zeichenmaßstab: die breiteste bekommt `struct_w`, höchstens so breit wie
    der Abstand der Stufen zulässt. Ohne CDXML kein Maßstab: volle Breite."""
    from elucida.core import images as IMG
    top_w = pages.prof["struct_w"] / 100
    units = [IMG.structure_units(r["structure"]) for r, _a in structures]
    top = max((u for u in units if u), default=None)
    return [top_w * (u / top if u and top else 1) for u in units]


def place_structures(F, items, more=()):
    """Strukturen ohne eigene Lage: mittig über der Stufe (über Wert und Name), sonst darunter; die erste Stelle, an der sie weder
    Text noch Linie noch ein anderes Bild berühren. items: [(Schlüssel, Stufe)], more: Linien, die keine `Line2D` sind."""
    if not items:
        return
    fig, ax = F.fig, F.ax
    canvas = fig.canvas
    rend = canvas.get_renderer() if hasattr(canvas, "get_renderer") else fig._get_renderer()
    pad, frame, to_px = 4 * fig.dpi / 72, ax.get_window_extent(rend), ax.transData.transform
    free = {k for k, _r in items}
    boxes = [t.get_window_extent(rend).padded(pad) for t in [*ax.texts, *fig.texts] if t.get_text() and t.get_visible()]
    boxes += [a.get_window_extent(rend).padded(pad) for k, a in F.axes_items.items() if k not in free]
    dots = []
    paths = [line.get_transform().transform(np.column_stack([np.asarray(line.get_xdata(), float), np.asarray(line.get_ydata(), float)]))
             for line in ax.lines] + [to_px(np.column_stack([c["x"], c["y"]])) for c in more]
    for p in paths:
        for a, b in zip(p, p[1:]):
            n = max(2, int(np.hypot(*(b - a)) / 3))
            dots.append(np.linspace(a, b, n))
    dots = np.vstack(dots) if dots else np.zeros((0, 2))

    def clear(x, y, w, h):
        if x < frame.x0 + 2 or x + w > frame.x1 - 2 or y < frame.y0 + 2 or y + h > frame.y1 - 2:
            return False
        if len(dots) and np.any((dots[:, 0] > x - pad) & (dots[:, 0] < x + w + pad) & (dots[:, 1] > y - pad) & (dots[:, 1] < y + h + pad)):
            return False
        return not any(b.x0 < x + w and b.x1 > x and b.y0 < y + h and b.y1 > y for b in boxes)
    W, H = fig.bbox.width, fig.bbox.height
    for key, r in sorted(items, key=lambda it: it[1]["x"]):
        a = F.axes_items.get(key)
        if a is None:
            continue
        p = a.get_position()
        w, h = p.width * W, p.height * H
        cx, cy = to_px((r["x"], r["plot_y"]))
        own = [F.ann_items[k].get_window_extent(rend) for k in (f"energy_{r['uid']}", f"label_{r['uid']}") if k in F.ann_items]
        up = max([b.y1 for b in own if b.y0 >= cy - 2] + [cy]) + pad
        down = min([b.y0 for b in own if b.y1 <= cy + 2] + [cy]) - pad - h
        step, best = 6 * fig.dpi / 72, None
        for k in range(24):                                  # von der Stufe weg, oben und unten abwechselnd, leicht seitlich
            for y in (up + k * step, down - k * step):
                for dx in (0, -.12 * w, .12 * w, -.25 * w, .25 * w):
                    if best is None and clear(cx - w / 2 + dx, y, w, h):
                        best = (cx - w / 2 + dx, y)
            if best is not None:
                break
        if best is None:                                     # kein Platz: über der Stufe, der Nutzer verschiebt oder verkleinert
            best = (min(max(cx - w / 2, frame.x0), frame.x1 - w), min(up, frame.y1 - h))
        a.set_position([best[0] / W, best[1] / H, p.width, p.height])
        boxes.append(a.get_window_extent(rend).padded(pad))


# -- Barrieren und Differenzen als Pfeile -------------------------------------------------------------------------------------
def barrier_rows(pages, rows):
    """-> ([dict(b, a, z, value [kcal/mol], text)], [Pfeile ohne Stufe]). Wert aus den ungerundeten Stufen, einmal gerundet."""
    from elucida.core import composite as COMP
    from elucida.tabs.dft_pages import KINDS, energy_text
    by, out, gone = {r["uid"]: r for r in rows}, [], []
    kind = KINDS[pages.prof["y"]][0].lstrip("Δ")
    for b in pages.prof.get("barriers") or []:
        a, z = by.get(b["a"]), by.get(b["b"])
        if a is None or z is None:
            gone.append(b)
            continue
        v = float(COMP.convert(z["dec"] - a["dec"], "Eh", "kcal")) if "dec" in a and "dec" in z else z["value"] - a["value"]
        sym = SYMBOLS[b.get("sym", "act")].format(k=kind)
        num = energy_text(v, pages.unit()) + (a.get("mark") or z.get("mark") or "")
        out.append(dict(b=b, a=a, z=z, value=v, num=num, sym=sym))
    return out, gone


def barrier_lines(items, layout_rows, pad):
    """Lage der Pfeile: [(Eintrag, x, y0, y1, Hilfslinien [(xa, xb, y)], Seite)]. Ohne eigene Lage steht der Pfeil am Rand der
    Zielstufe, der dem Anfang zugewandt ist, neben Wert und Name; mehrere an derselben Stufe nebeneinander."""
    out, used = [], {}
    by = {r["uid"]: r for r in layout_rows}
    for it in items:
        a, z = by[it["a"]["uid"]], by[it["z"]["uid"]]
        s = -1 if a["x"] <= z["x"] else 1                      # Seite der Zielstufe, auf der der Anfang liegt
        slot = used.get((z["uid"], s), 0)
        used[z["uid"], s] = slot + 1
        x = it["b"].get("x")
        if x is None:
            x = z["x"] + s * (max(.38 * z["width"], z.get("text_half", 0) + pad) + slot * 2.2 * pad)
        help_ = []
        for r in (a, z):
            lo, hi = r["x"] - r["width"] / 2, r["x"] + r["width"] / 2
            if x < lo:
                help_.append((x - .5 * pad, lo, r["plot_y"]))
            elif x > hi:
                help_.append((hi, x + .5 * pad, r["plot_y"]))
        out.append((it, x, a["plot_y"], z["plot_y"], help_, s))
    return out


def draw_barriers(F, placed, layout, unit_cfg):
    """Pfeile und Hilfslinien zeichnen. -> (Kurven für die Lage der Texte, Texte für `_edge_labels`)"""
    lines, labels, ax = [], [], F.ax
    lw = max(.5, .8 * layout.get("connector_width", .8))
    pt = F.fig.dpi / 72
    for it, x, y0, y1, help_, s in placed:
        b, col = it["b"], it["b"].get("color") or "black"
        for xa, xb, y in help_:
            ax.plot([xa, xb], [y, y], color=col, lw=.8 * lw, ls=(0, (2, 2)), zorder=2.1)
            lines.append(dict(x=np.array([xa, xb]), y=np.array([y, y]), barrier=b["id"]))
        length = abs(ax.transData.transform((x, y1))[1] - ax.transData.transform((x, y0))[1]) / pt
        ax.annotate("", xy=(x, y1), xytext=(x, y0), xycoords="data", textcoords="data", annotation_clip=False, zorder=2.7,
                    arrowprops=dict(arrowstyle="<|-|>" if b.get("both") else "-|>", color=col, lw=lw, shrinkA=0, shrinkB=0,
                                    mutation_scale=max(3., min(7 + 3 * lw, .45 * length))))
        lines.append(dict(x=np.array([x, x]), y=np.array([y0, y1]), barrier=b["id"]))
        text = (core.fmt_text(it["sym"], unit_cfg) + " = " if it["sym"] else "") + it["num"]
        labels.append((np.array([x, y0]), np.array([x, y1]), dict(b, label=text, _key="barrier_" + b["id"]), col, s, False))
    return lines, labels


# -- Konformere -------------------------------------------------------------------------------------------------------------------
def conf_source(m):
    """Rechnung eines Konformers für `core.conformers`: G = E(SP) + (G − E_el) wie im Profil, mit den gedruckten Ziffern."""
    from elucida.tabs.dft import imaginary
    from elucida.tabs.dft_pages import level_of_theory, mr_results
    c, sp, f = m["opt"], m["sp"], m["frame"]
    out = dict(name=m["name"], G=None, E=None, els=[], xyz=np.zeros((0, 3)), g=m["g"], level="?", T=None, P=None, charge=None, mult=None)
    if c is None or f is None:
        return out
    try:
        out["graph"] = graph_key(list(f["els"]), m.get("bonds") or [])
    except Exception:                                       # Element, das RDKit nicht kennt: keine Aussage
        pass
    th = c.get("thermo") or {}
    e_el = th.get("E_el") or c.get("energy")
    base = sp.get("energy") if sp is not None else e_el
    out.update(els=list(f["els"]), xyz=f["xyz"], charge=c.get("charge"), mult=c.get("mult"), ms=(sp or c).get("ms"), T=th.get("T"), P=th.get("P"),
               level=" // ".join(x for x in (level_of_theory(sp) if sp else "", level_of_theory(c)) if x),
               n_imag=len(imaginary(c)) if c.get("freqs") else None)
    num = lambda s: Decimal(str(s).replace("D", "E").replace("d", "e"))      # noqa: E731
    if base is not None:
        out["E"] = num(base)
        if th.get("G") and e_el is not None and not mr_results(c) and not mr_results(sp):
            out["G"] = num(base) + num(th["G"]) - num(e_el)
    return out


def conf_result(p, kind="G"):
    """Ergebnis der Konformere eines Teils der Stufe (`p["conf"]`), einmal gerechnet je Größe."""
    c = p["conf"]
    done = c.setdefault("_done", {})
    if kind not in done:
        src = c["sources"] if "sources" in c else [conf_source(m) for m in c["members"]]
        done[kind] = CONF.combine(c["mode"], src, kind)
        done[kind]["sources"] = src
    return done[kind]


def conf_issue(i, kind="G"):
    kw = {k: ", ".join(v) if isinstance(v, list) else v for k, v in i.items() if k not in ("code", "level")}
    return T("pf_c_" + i["code"], **kw)


def conf_items(pages):
    """[(Stufe, Teil mit Konformeren, Ergebnis)] der gezeigten Stufen."""
    from elucida.tabs.dft_pages import parts_of
    out = []
    if not any(d.get("conformers") for d in pages.prof["species"].values()):
        return out
    for r in pages.levels_spec()[0]:
        out += [(r, p, conf_result(p, pages.prof["y"])) for p in parts_of(r) if p.get("conf")]
    return out


def conf_table(pages):
    """-> [(Stufe, Konformer, G [Eh], ΔG [kcal/mol], Entartung, Anteil, zählt?)] aller Stufen mit Konformeren, Werte ungerundet."""
    from elucida.core import composite as COMP
    out = []
    for r, p, res in conf_items(pages):
        best = res["best"]
        for k, (m, s) in enumerate(zip(p["conf"]["members"], res["sources"])):
            rel = None if best is None or s["G"] is None else float(COMP.convert(s["G"] - res["sources"][best]["G"], "Eh", "kcal"))
            out.append((r["label"], m["name"], s["G"], rel, m["g"], float(res["weights"][k]) if res["weights"] else None,
                        best is not None and (p["conf"]["mode"] == "boltzmann" or k == best)))
    return out


def conf_sentence(pages):
    """Satz der Unterschrift und des Methodentexts (HTML, englisch): wie G aus den Konformeren entsteht."""
    from elucida.tabs.dft_pages import label_html
    by = {"lowest": [], "boltzmann": []}
    g, Ts = [], []
    for r, p, res in conf_items(pages):
        by[p["conf"]["mode"]].append((label_html(r["label"]), len(p["conf"]["members"])))
        if p["conf"]["mode"] == "boltzmann":
            Ts.append(res["sources"][0]["T"])
            g += [f"{html.escape(m['name'])}: {m['g']}" for m in p["conf"]["members"] if m["g"] != 1]
    out = ""
    say = lambda xs: "; ".join(f"{n}, {k} conformers" for n, k in xs)      # noqa: E731
    if by["lowest"]:
        out += f" The conformer with the lowest <i>G</i> was used ({say(by['lowest'])})."
    if by["boltzmann"]:
        ts = [t for t in dict.fromkeys(Ts) if t]
        out += (f" Free energies of several conformers ({say(by['boltzmann'])}) were combined as <i>G</i> = −<i>RT</i> ln Σ "
                + ("<i>g<sub>i</sub></i> " if g else "") + "exp(−<i>G<sub>i</sub></i>/<i>RT</i>)"
                + (f" at <i>T</i> = {', '.join(ts)} K" if ts else "") + (f" with the degeneracies <i>g<sub>i</sub></i> of {'; '.join(g)}" if g else "") + ".")
    return out


# -- Methodentext und SI ------------------------------------------------------------------------------------------------------------
def methods_html(pages):
    """Methodenabsatz zum gezeigten Profil (englisch): woraus die Größe entsteht, Bezug, Summen, Konformere, Barrieren."""
    from elucida.tabs import excited as EXC
    from elucida.tabs.dft_pages import KINDS, UNITS, calcs_of, label_html, level_of_theory
    rows, _p, notes = pages.levels_spec()
    if not rows or pages.prof["mode"] != "levels":
        return ""
    y, q = pages.prof["y"], KINDS[pages.prof["y"]][1]
    sym = {"G": "<i>G</i>", "H": "<i>H</i>", "E": "<i>E</i>"}[y]
    comp = pages.tab.composite if pages.prof.get("composite") else None
    if comp:
        sps = [x for x in map(comp.level, dict.fromkeys(m["uid"] for r in rows for m in calcs_of(r))) if x is not None]
        out = comp.methods_html([(None,) + x for x in sps])
        th = LT.thermo_sentence([(sp["files"].get("freq") or {}).get("thermo") for sp, _r in sps]) if y != "E" else ""
        out += " " + LT.html(html.escape(th)) if th else ""
    else:
        lev = lambda xs: ", ".join(dict.fromkeys(html.escape(level_of_theory(c)) for c in xs if c is not None and level_of_theory(c)))  # noqa: E731
        opt, sp = lev(m["opt"] for r in rows for m in calcs_of(r)), lev(m["sp"] for r in rows for m in calcs_of(r))
        if sp and y != "E":
            out = (f"{q[:1].upper() + q[1:]}s were obtained as {sym} = <i>E</i>(single point) + [{sym} − <i>E</i><sub>el</sub>], with single-point "
                   f"energies at the {sp} level and geometries and thermal corrections at the {opt} level of theory.")
        elif sp:
            out = f"Electronic energies are single-point energies at the {sp} level on geometries optimized at the {opt} level of theory."
        else:
            what = "Geometries, energies and thermal corrections" if y != "E" else "Geometries and electronic energies"
            out = f"{what} were calculated at the {opt} level of theory." if opt else ""
        cond = pages.conditions(rows)
        if y != "E" and cond:
            out += " Thermal corrections refer to " + "; ".join(f"<i>T</i> = {t} K and <i>p</i> = {p} atm" for t, p in cond) + "."
        if y != "E":
            th = LT.thermo_sentence([m["opt"].get("thermo") for r in rows for m in calcs_of(r) if m["opt"] is not None])
            out += " " + LT.html(html.escape(th)) if th else ""
    out += f" Relative values are given in {UNITS[pages.unit()][1]} with respect to {label_html(pages.ref_row(rows)['label'])}."
    if pages.particles_change(rows) and y == "G" and not (comp and (comp.eq or {}).get("std")):
        out += f" The number of particles changes along the path; free energies refer to a standard state of {pages.standard_state().replace('mol/L', 'mol L<sup>−1</sup>')}."
    out += (EXC.profile_sentence(rows) if not comp else "") + conf_sentence(pages)
    if barrier_rows(pages, rows)[0]:
        out += " Barriers and differences marked by arrows are differences between the levels shown."
    return out.strip()


SI_KEYS = ("energies", "conformers", "methods", "coords")


def si_on(pages, key):
    """Schalter „In die SI“. Ohne Eintrag bleibt die Ausgabe, wie sie war; Konformere gehören immer dazu, sobald es welche gibt."""
    v = (pages.prof.get("si") or {}).get(key)
    if v is not None:
        return bool(v)
    return key in ("conformers", "methods") and any(d.get("conformers") for d in pages.prof["species"].values())


def level_table(pages):
    """Energietabelle der Stufen -> (Kopf in Markup, Zeilen in Markup): Summen, absolute Energie [Eh], relativer Wert."""
    from elucida.app.exporting import to_markup
    from elucida.tabs.dft_pages import energy_text, label_html
    from elucida.tabs import xray as XRAY
    rows, _p, _n = pages.levels_spec()
    if not rows:
        return [], []
    gaps = {it["uid"]: it for it in pages.no_thermo()}       # Stufen ohne G bzw. H: Zeile mit leeren Zellen an ihrem Platz
    if gaps:
        by = {r["uid"]: r for r in rows}
        rows = [by.get(it["uid"]) or gaps[it["uid"]] for it in pages.items() if it["uid"] in by or it["uid"] in gaps]
    k = pages.prof["y"]
    unit = {"kcal": "kcal mol^{−1}", "kJ": "kJ mol^{−1}", "eV": "eV"}[pages.unit()]
    sums = any(pages.sum_text(r["uid"]) for r in rows)
    head = ["Level"] + (["Sum of"] if sums else []) + [f"*{k}* / E_{{h}}", f"Δ*{k}* / {unit}"]
    body = []
    for r in rows:
        if r["uid"] in gaps:
            body.append([to_markup(label_html(r["label"]))] + ["–"] * (len(head) - 1))
            continue
        eh = f"{r['dec']:.8f}" if "dec" in r else f"{r['abs']:.8f}"
        body.append([to_markup(label_html(r["label"]))] + ([XRAY.esc_markup(pages.sum_text(r["uid"])) or "–"] if sums else [])
                    + [eh.replace("-", "−") + r.get("mark", ""), energy_text(r["value"], pages.unit()) + r.get("mark", "")])
    return head, body


def si_blocks(pages, name):
    """Word-Blöcke hinter der Abbildung des Pfads, je nach Schaltern (einspaltig)."""
    from elucida.app.exporting import to_markup
    from elucida.tabs import xray as XRAY
    from elucida.tabs.dft_pages import KINDS, energy_text, label_html
    out = []
    levels = pages.prof["mode"] == "levels"
    if levels and si_on(pages, "methods"):
        m = methods_html(pages)
        out += [("text", m)] if m else []
    if levels and si_on(pages, "energies"):
        head, body = level_table(pages)
        if body:
            out += [("tabcap", f"Absolute and relative {KINDS[pages.prof['y']][1].replace('energy', 'energies').replace('enthalpy', 'enthalpies')} "
                               "of the levels of", name), ("params", head, body, {"fit": True})]
            gaps = [to_markup(label_html(it["label"])) for it in pages.no_thermo()]
            if gaps:
                out.append(("note", f"–: no {LT.QUANTITY[pages.prof['y']]} for {LT.joined(gaps)}, because there is no frequency calculation."))
    if levels and si_on(pages, "conformers"):
        t = conf_table(pages)
        if t:
            u = pages.unit()
            unit = {"kcal": "kcal mol^{−1}", "kJ": "kJ mol^{−1}", "eV": "eV"}[u]
            out += [("tabcap", "Conformers of the levels of", name),
                    ("params", ["Level", "Conformer", "*G* / E_{h}", f"Δ*G* / {unit}", "*g*", "Population"],
                     [[to_markup(label_html(a)), XRAY.esc_markup(b), f"{g:.8f}".replace("-", "−") if g is not None else "–",
                       energy_text(rel, u) if rel is not None else "–", str(deg), f"{100 * w:.1f}%" if w is not None else "–"]
                      for a, b, g, rel, deg, w, _on in t], {"fit": True})]
    if si_on(pages, "coords"):
        out += coord_blocks(pages.tab)
    return out


def coord_blocks(tab):
    """Koordinaten aller Rechnungen des Pfads mit Ladung, Multiplizität und Energien wie im DFT-Kapitel, ohne Bilder."""
    out = []
    for e in tab.entries():
        p = tab.si_of(e) if tab.geometry(e) is not None else None
        if p is None:
            continue
        out += [("heading", p["name"]), ("fields", p["fields"][1]), ("mono", p["coords"])]
        if p["energies"]:
            out.append(("energies", p["energies"][0], [p["energies"][2]]))
    return [("columns", 2)] + out + [("columns", 1)] if out else []
