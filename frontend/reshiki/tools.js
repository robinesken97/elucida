// Our bars over the drawing editor: tools at the left, what goes with the tool or the selection at the top, style, view and
// zoom at the bottom. They lie exactly over the editor's own bars, which stay alive underneath (drive.js reads the active
// tool there). Texts and colours come from the Qt host (elucida/app/drawing_tools.py).
import { icon } from "./icons.js";
import { driver } from "./drive.js";

// Tool: cell = the editor's own button that lights up (-1: none). It is chosen by `key` (needs an empty selection, `bare`
// even then a tool has no other way), by `cmd` (name in the command search; every word must occur in the name, a lone sign
// such as "/" matches nothing) or, for four shapes, R and *, by a click on the editor's own button. panel: opens the side
// panel with its properties; choice: the panel holds what is drawn.
const TOOLS = {
  select: { cell: 0, key: "v", cmd: "Select tool" }, lasso: { cell: 1, key: "l", cmd: "Lasso tool" }, erase: { cell: 2, cmd: "Eraser" }, tilt: { cell: 3, cmd: "Tilt tool" },
  b1: { cell: 4, key: "1", bare: true }, b2: { cell: 5, key: "2", bare: true }, b3: { cell: 6, key: "3", bare: true },
  b4: { cell: 7, key: "4", bare: true }, wedge: { cell: 7, cmd: "Solid wedge bond", bare: true }, hash: { cell: 7, cmd: "Hashed wedge bond", bare: true },
  hollow: { cell: 7, cmd: "Hollow wedge bond", bare: true }, wavy: { cell: 7, cmd: "Wavy bond", bare: true }, bold: { cell: 7, cmd: "Bold bond", bare: true },
  hashed: { cell: 7, cmd: "Hashed bond", bare: true }, dashed: { cell: 7, cmd: "Coordination (dashed) bond", bare: true }, dative: { cell: 7, cmd: "Dative bond", bare: true },
  hbond: { cell: 7, cmd: "Hydrogen bond", bare: true }, partial1: { cell: 7, cmd: "Partial solid dashed bond", bare: true },
  partial2: { cell: 7, cmd: "Partial (double dashed) bond", bare: true }, bold2: { cell: 7, cmd: "Bold double bond", bare: true }, cross: { cell: 7, cmd: "Crossed double bond", bare: true },
  benzene: { cell: 9, key: "j", cmd: "Benzene tool", panel: true }, ringo: { cell: 9, keys: ["S-6", "R"], bare: true }, cp: { cell: 9, key: "J", cmd: "Cyclopentadiene tool", panel: true },
  ...Object.fromEntries([3, 4, 5, 6, 7, 8].map((n) => ["ring" + n, { cell: 9, keys: ["S-" + n] }])),
  chairA: { cell: 9, cmd: "Chair A tool", panel: true }, chairB: { cell: 9, cmd: "Chair B tool", panel: true }, haw5: { cell: 9, cmd: "Haworth 5 tool", panel: true }, haw6: { cell: 9, cmd: "Haworth 6 tool", panel: true },
  chain: { cell: 10, key: "X", cmd: "Straight chain tool" }, snake: { cell: 11, cmd: "Snaking chain tool" },
  ...Object.fromEntries(Object.entries({ forward: "Forward", equilibrium: "Equilibrium", unequal: "Unequal equilibrium", resonance: "Resonance", retro: "Retrosynthesis", nogo: "No reaction",
    bent: "Bent elbow", abold: "Bold", adashed: "Dashed", ahollow: "Hollow", angled: "Angled", block: "Block", hblock: "Hollow block", chevron: "Chevron", gradient: "Gradient",
    curved: "Curved electron pair", fishhook: "Single electron", half: "Half", arc: "Arc", dipole: "Dipole" }).map(([id, name]) => [id, { cell: 12, cmd: name + " arrow", panel: true }])),
  text: { cell: 13, key: "t", cmd: "Text tool" },
  line: { cell: 14, press: true, panel: true }, garc: { cell: 15, press: true, panel: true }, bezier: { cell: 16, press: true, panel: true }, pen: { cell: 17, press: true, panel: true }, points: { cell: -1, cmd: "Edit points", panel: true },
  ...Object.fromEntries(Object.entries({ rect: "Outline rectangle", rectd: "Dashed rectangle", rectf: "Filled rectangle", rrect: "Outline rounded rectangle", rrectd: "Dashed rounded rectangle",
    rrectf: "Filled rounded rectangle", square: "Square" }).map(([id, cmd]) => [id, { cell: 18, cmd, panel: true }])),
  ...Object.fromEntries(Object.entries({ oval: "Outline ellipse", ovald: "Dashed ellipse", ovalf: "Filled ellipse", circle: "Circle" }).map(([id, cmd]) => [id, { cell: 19, cmd, panel: true }])),
  ...Object.fromEntries(Object.entries({ sq: "Brackets", par: "Parentheses", cur: "Braces" }).flatMap(([id, name]) => [["", "Both sides"], ["l", "Left only"], ["r", "Right only"]]
    .map(([s, side]) => [id + s, { cell: 20, cmd: `${name} ${side}`, panel: true }]))), ts: { cell: 20, cmd: "Transition state ]‡", panel: true },
  ...Object.fromEntries(Object.entries({ cplus: "Circled plus", cminus: "Circled minus", plus: "Plus", minus: "Minus", dplus: "Partial positive", dminus: "Partial negative",
    radical: "Radical symbol graphic", diradical: "Diradical", radcat: "Radical cation", radan: "Radical anion", pair: "Lone pair", bar: "Lone pair bar", hdot: "H-dot", hdash: "H-dash",
    dagger: "Dagger", ddagger: "Double dagger", attach: "Wavy attachment", diamond: "Attachment diamond", star: "Attachment star", bead: "Polymer bead" }).map(([id, cmd]) => [id, { cell: 22, cmd, panel: true }])),
  ...Object.fromEntries(Object.entries({ os: "s orbital", op: "p orbital", olobe: "Single lobe", osp3: "sp³ hybrid", osigma: "σ orbital", odxy: "dxy orbital", odz2: "dz² orbital" })
    .map(([id, cmd]) => [id, { cell: 23, cmd, panel: true }])),
  table: { cell: 21, cmd: "Table", choice: true }, tlc: { cell: -1, cmd: "TLC plate tool", choice: true }, equipment: { cell: 24, cmd: "Insert equipment…", choice: true }, icons: { cell: 25, cmd: "Icons…", choice: true },
};
// Periodic table: symbols in order of the atomic number; row and column follow from it
const PSE = ("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe "
  + "Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og").split(" ");
const spot = (z) => {
  if (z > 57 && z < 72) return [9, z - 54]; if (z > 89 && z < 104) return [10, z - 86];
  for (const [first, row, gap] of [[87, 7, 14], [55, 6, 14], [37, 5, 0], [19, 4, 0], [11, 3, 10], [3, 2, 10], [1, 1, 16]]) if (z >= first) {
    const n = z - first; return [row, gap === 14 ? (n < 3 ? n + 1 : n - 13) : gap && n >= (row === 1 ? 1 : 2) ? n + gap + 1 : n + 1];
  }
};
const ATOM_KEYS = { H: "h", C: "c", N: "n", O: "o", S: "s", P: "p", F: "f", Cl: "C", I: "i", B: "B", Li: "L", Si: "S" };
for (const s of PSE) TOOLS["@" + s] = { cell: 8, bare: true, ...(ATOM_KEYS[s] ? { key: ATOM_KEYS[s] } : {}), cmd: "element " + s };
for (const s of ["R", "*"]) TOOLS["@" + s] = { cell: 8, bare: true, atom: s };

// Flyouts of the buttons that hold several tools: [heading, tools], and how many stand in a row
const WIDE = { bonds: 7, rings: 7, arrows: 8, flow: 5, symbols: 6, orbitals: 7, brackets: 4, shapes: 5, insert: 6 };
const FLY = {
  bonds: [["", ["wedge", "hash", "hollow", "wavy", "bold", "hashed", "dative", "dashed", "hbond", "b4", "bold2", "cross", "partial1", "partial2"]]],
  rings: [["", ["ring3", "ring4", "ring5", "ring6", "ring7", "ring8"]], ["", ["benzene", "ringo", "cp", "chairA", "chairB", "haw5", "haw6"]]],
  arrows: [["", ["forward", "equilibrium", "unequal", "resonance", "retro", "nogo", "bent"]], ["looks", ["abold", "adashed", "ahollow", "angled", "block", "hblock", "chevron", "gradient"]]],
  flow: [["", ["curved", "fishhook", "half", "arc", "dipole"]]],
  symbols: [["charges", ["cplus", "cminus", "plus", "minus", "dplus", "dminus"]], ["electrons", ["pair", "bar", "radical", "diradical", "radcat", "radan"]],
    ["marks", ["attach", "diamond", "star", "bead", "dagger", "ddagger", "hdot", "hdash"]]],
  orbitals: [["", ["op", "os", "olobe", "osp3", "osigma", "odxy", "odz2"]]],
  brackets: [["", ["sq", "sql", "sqr", "ts"]], ["", ["par", "parl", "parr"]], ["", ["cur", "curl", "curr"]]],
  shapes: [["", ["line", "garc", "bezier", "pen", "points"]], ["", ["rect", "rectd", "rectf", "square"]], ["", ["rrect", "rrectd", "rrectf"]], ["", ["oval", "ovald", "ovalf", "circle"]]],
  insert: [["", ["table", "tlc", "equipment", "icons"]]],
};
const BAR = [["select", "lasso", "erase"], ["b1", "b2", "b3", "wedge", "hash", "+bonds"], ["benzene", "ring6", "ring5", "chain", "snake", "+rings"],
  ["@H", "@C", "@N", "@O", "@S", "@P", "@F", "@Cl", "@Br", "@R", "@*", "+elements"], ["text", "+arrows", "+flow"], ["+symbols", "+orbitals", "+brackets", "+shapes", "+insert", "tilt"]];
const FIRST_OF = { bonds: "wavy", rings: "cp", arrows: "forward", flow: "curved", symbols: "cplus", orbitals: "op", brackets: "sq", shapes: "line", insert: "table" };
const CELL_FIRST = { 7: "wedge", 8: "@C", 9: "ring6", 12: "forward", 18: "rect", 19: "oval", 20: "sq", 22: "cplus", 23: "op" };
// Keys that pick a tool on an empty spot; the rest of the decision comes from the lit button
const KEYS = { v: "select", " ": "select", l: "lasso", x: "b1", b: "b1", 1: "b1", 2: "b2", 3: "b3", 4: "b4", X: "chain", j: "benzene", J: "cp", t: "text", T: "sq", E: "cplus", G: "op",
  ...Object.fromEntries(Object.entries(ATOM_KEYS).map(([s, k]) => [k, "@" + s])) };

const STYLES = ["JACS / ACS", "ACS Document 1996", "Nature", "RSC", "Angewandte", "SYNLETT / SYNTHESIS"], THEMES = ["Publication", "Presentation", "Pastel", "Jmol", "VESTA"];
const NOISE = /^(Keyboard drawing (on|off)|Drawing (changed|updated|style \w+)|Document opened|New document|History restored|Atom shortcut applied|Recently edited molecules selected|(Text edit|Export|Connect|Arrow source) canceled|Mark cleared|Ungrouped .*|Reaction arrow and .* added|Expanded [1-9].*|.* bond defaults|.* applied|.* colors)( ·.*)?$/;
const MESSAGES = [[/no available valence/, "m_valence"], [/would overlap another atom/, "m_overlap"], [/^Editing text/, "m_text"], [/^Select something first/, "m_select"], [/^Select (exactly one|one|an? (atom|molecule)|atoms) .*(molec|component)/, "m_one"], [/^Expanded 0 /, "m_noabbr"], [/^Wrapped in a panel/, "m_wrapped"], [/^No chemistry errors found/, "m_checked"], [/^No target here/, "m_target"], [/^Arrow start set/, "m_start"], [/^(Hydrogen bonds need|Drag from a bonded )/, "m_hbond"],
  [/^(No compatible attachment|Choose a plain single\/double|Can't (fuse|place the ring)|The ring could not be inserted|Match the chosen source atom|No unambiguous aromatic ring)/, "m_ring"],
  [/^Chain (overlaps|would repeat)/, "m_chain"], [/^Drag away from the starting atom/, "m_away"], [/^This symbol is a drawing annotation/, "m_free"],
  [/^Choose a piece in/, "m_piece"], [/^Choose an icon in/, "m_icon"], [/^Click the drawing to place/, "m_place"], [/^Click again to add another/, "m_again"], [/valence (\d+) is too large for (\w+)/, "m_toomany"]];
// The status line ends with the selection: counts, then possibly the kind of a single object. While the keyboard draws it
// names its marker there instead.
const COUNT = /^\d+ (atom|bond|point|group|other)s?$/, MARKER = /^(No selection|Empty position|\S+ #\d+( marked)?|Bond \d+–\d+)$/;

const el = (tag, cls = "", inner = "") => { const e = document.createElement(tag); if (cls) e.className = cls; e.innerHTML = inner; return e; };

export function toolbars({ root, surface, click, wheel, ready, revision, read }) {
  const ui = window.elucidaUi ?? { text: {}, colors: {}, mode: "light" }, missing = new Set(), t = (key) => ui.text[key] ?? (missing.add(key), key);
  for (const [name, value] of Object.entries(ui.colors)) document.documentElement.style.setProperty(`--${name.replace("_", "-")}`, value);
  if (ui.font) document.documentElement.style.setProperty("--font", ui.font);
  document.documentElement.lang = ui.lang ?? "en";
  document.getElementById("reshiki-editor-status").lang = "en";              // what the editor itself says stays English
  const bar = el("div", "tools"), top = el("div", "options"), foot = el("div", "foot"), cover = el("canvas", "cover"), tip = el("div", "tip"), fly = el("div", "fly");
  bar.tabIndex = fly.tabIndex = -1;                          // Chromium makes a scrolling box a stop of Tab: focus would land on it
  for (const [part, name] of [[bar, "bar_name"], [top, "top_name"], [foot, "foot_name"]]) { part.setAttribute("role", "toolbar"); part.setAttribute("aria-label", t(name)); }
  const tints = ["", " side"].flatMap((where) => ["difference", "plus-lighter"].map((mode) => { const e = el("div", "tint" + where); e.style.mixBlendMode = mode; return e; }));
  root.append(cover, ...tints, bar, top, foot, fly, tip);
  for (const part of [bar, top, foot, fly, cover]) {
    part.addEventListener("mousedown", (e) => { if (e.target.tagName !== "INPUT") e.preventDefault(); });      // the keys stay with the drawing
    part.addEventListener("contextmenu", (e) => e.preventDefault());
  }
  const drive = driver({ surface, click, wheel, ready, revision, busy });

  // -- names --------------------------------------------------------------------------------------------------------------
  const keyName = (combo) => combo.split(/-(?=.)/).map((p, i, all) => (i < all.length - 1 ? (drive.mac ? { C: "⌘", S: "⇧", A: "⌥" }[p] : t({ C: "k_ctrl", S: "k_shift", A: "k_alt" }[p]) + "+")
    : { ArrowLeft: "←", ArrowRight: "→", ArrowUp: "↑", ArrowDown: "↓", "-": "−", "=": "+" }[p] ?? p.toUpperCase())).join("");
  const toolKey = (id) => { const d = TOOLS[id], k = d?.key ?? (d?.keys?.length === 1 ? d.keys[0] : ""); return !k ? "" : /^[A-Z]$/.test(k) ? keyName("S-" + k) : keyName(k); };
  const toolName = (id) => (id[0] === "@" ? (id === "@R" || id === "@*" ? t(id === "@R" ? "restgroup" : "dummy") : `${id.slice(1)} (${PSE.indexOf(id.slice(1)) + 1})`) : t(id));
  const face = (id, size) => icon(id[0] === "@" ? id.slice(1) : id, size);

  // -- state ----------------------------------------------------------------------------------------------------------------
  let active = "select", last = { ...FIRST_OF }, ofCell = { ...CELL_FIRST }, size = 6, circle = false, wanted = null, base = null, native = false, parts = [], message = "", failed = "";
  const buttons = new Map();
  const familyOf = (id) => Object.keys(FLY).find((f) => FLY[f].some(([, ids]) => ids.includes(id)));
  function show(id) {
    active = id;
    if (id) {
      if (TOOLS[id].cell >= 0) ofCell[TOOLS[id].cell] = id;
      const family = familyOf(id);
      if (family && !BAR.flat().includes(id)) last[family] = id;
      if (/^ring\d$/.test(id)) { size = Number(id[4]); circle = false; } else if (id === "ringo") { size = 6; circle = true; }
      if (id[0] === "@" && !BAR.flat().includes(id)) last.elements = id;
    }
    for (const [name, b] of buttons) {
      const family = name[0] === "+" ? name.slice(1) : null, on = family ? last[family] === id && !BAR.flat().includes(id) : name === id;
      if (family && last[family] && b.shown !== last[family]) { b.firstElementChild.innerHTML = face(last[family]); b.shown = last[family]; }
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on);
    }
    options();
  }

  // -- the editor under the bars -------------------------------------------------------------------------------------------------
  function busy(on) {                                        // the command search would flash up: the last picture covers it
    root.classList.toggle("busy", on);
    if (!on) { cover.width = cover.height = 0; replay(); }
  }
  function freeze() {
    const s = surface();
    if (cover.width || !s?.width) return;
    cover.width = s.width; cover.height = s.height;
    cover.getContext("2d").drawImage(s, 0, 0);
  }
  // Keys and clicks that come while a command runs wait until it is done
  let waiting = [], asked = false;                           // asked: the user opened the side panel
  function hold(e) {
    if (!drive.running || !(e.isTrusted || e.fromUser) || (e.type.startsWith("key") ? root.contains(e.target) : e.target !== cover)) return;
    e.stopImmediatePropagation(); e.preventDefault();
    if (waiting.length < 40) waiting.push(e);
  }
  for (const type of ["keydown", "keyup", "pointerdown", "pointerup"]) window.addEventListener(type, hold, true);
  function replay() {
    const list = waiting, k = window.realPixelRatio ?? 1; waiting = [];
    for (const e of list) {
      const init = { bubbles: true, cancelable: true, ctrlKey: e.ctrlKey, shiftKey: e.shiftKey, altKey: e.altKey, metaKey: e.metaKey };
      if (e.type.startsWith("key")) (drive.typing() ?? surface())?.dispatchEvent(new KeyboardEvent(e.type, { ...init, key: e.key, code: e.code, repeat: e.repeat }));
      else {
        const at = { ...init, clientX: e.clientX * k, clientY: e.clientY * k, pointerId: 1, pointerType: "mouse", isPrimary: true };
        surface()?.dispatchEvent(new PointerEvent(e.type, { ...at, button: e.button, buttons: e.buttons }));
      }
    }
  }
  // -- keyboard in our bars -------------------------------------------------------------------------------------------------------
  // Tab belongs to the drawing, so the bars are no stops of it: Alt+F10 leads in, arrows move, Tab goes on to the next bar, Esc
  // back to the drawing. F6 leaves the whole editor (Qt, DrawingEditor.leave).
  const stops = (part) => [...part.querySelectorAll("button, input")].filter((b) => b.checkVisibility({ visibilityProperty: true }));
  const inBars = () => root.contains(document.activeElement);
  const back = () => { if (inBars()) surface()?.focus({ preventScroll: true }); };
  const enter = (part) => { const all = stops(part), b = all.find((x) => x.classList.contains("on")) ?? all[0]; b?.focus(); return Boolean(b); };
  function toward(from, all, key) {                          // the next one in that row or column, else the neighbour in order
    const i = all.indexOf(from), mid = (b) => { const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }, [x, y] = mid(from);
    if (key === "Home") return all[0]; if (key === "End") return all.at(-1);
    if (key === "ArrowLeft" || key === "ArrowRight") return all.at((i + (key === "ArrowRight" ? 1 : -1)) % all.length);
    const sign = key === "ArrowDown" ? 1 : -1, near = (b) => { const [bx, by] = mid(b); return (by - y) * sign < 4 ? Infinity : (by - y) * sign + 4 * Math.abs(bx - x); };
    const best = all.reduce((a, b) => (near(b) < near(a) ? b : a));
    return near(best) < Infinity ? best : from;
  }
  window.addEventListener("keydown", (e) => {
    if (e.key === "F10" && e.altKey) { e.stopImmediatePropagation(); e.preventDefault(); if (inBars()) { close(); back(); } else enter(bar); return; }
    if (!root.contains(e.target)) return;
    const part = [fly, bar, top, foot].find((p) => p.contains(e.target)), field = e.target.tagName === "INPUT";
    if (e.key === "Tab") {
      const parts = [bar, top, foot], from = parts.indexOf(part === fly ? parts.find((p) => p.contains(owner)) : part), step = e.shiftKey ? 2 : 1;
      close();
      for (let i = 1; i < 4 && !enter(parts[(from + i * step) % 3]); i++);
    } else if (e.key === "Escape") { const b = owner; close(); if (b) b.focus(); else back(); }
    else if (/^Arrow(Up|Down)$/.test(e.key) || !field && /^(Arrow|Home$|End$)/.test(e.key)) toward(e.target, stops(part), e.key)?.focus();
    else { if (!field) e.stopImmediatePropagation(); return; }                // Enter and Space press the button
    e.stopImmediatePropagation(); e.preventDefault();
  }, true);
  const welcome = () => { say.textContent = say.title = t("m_leave"); say.classList.remove("warn"); };

  // A window of the editor (help, settings) lays a veil over everything behind it: our bars make room for it. In the light
  // design the veil darkens by a sixth, in the dark one it changes the bars by a single step of colour.
  function covered(seen) {
    if (!base) base = seen.plain;
    const by = Math.max(...seen.plain.map((v, i) => Math.abs(v - base[i])));
    if (by < 1) return false;
    if (by < 4) return true;
    const f = seen.plain.map((v, i) => v / Math.max(1, base[i]));
    if (Math.max(...f) < 0.98 && Math.max(...f) - Math.min(...f) < 0.08) return true;
    base = seen.plain; colour();                             // its own light or dark design was changed
    return false;
  }
  function colour() {                                        // where its bars show through they take our colour
    const want = (ui.colors.alt ?? "#ffffff").match(/\w\w/g).map((h) => parseInt(h, 16));
    const less = want.map((v, i) => Math.max(0, base[i] - v)), more = want.map((v, i) => Math.max(0, v - base[i]));
    tints.forEach((e, i) => { e.style.background = `rgb(${i % 2 ? more : less})`; });
  }
  function see() {
    const seen = drive.look();
    if (!seen) return null;
    const first = !base, over = covered(seen);
    if (first) colour();
    root.classList.toggle("covered", over);
    root.classList.toggle("panel", seen.panel > 0 && !over);
    root.classList.toggle("over", innerWidth < 1180);        // there the editor lays its side panel over the paper
    root.style.setProperty("--panel", seen.panel + "px");
    return { ...seen, covered: over };
  }

  // After a key or a click in the drawing the lit button tells the tool, the key itself which one of its family
  let keyed = null, opened = null, moves = 0, fixed = -1, timers = [];
  function check(soon = [40, 160, 420]) { timers.forEach(clearTimeout); timers = soon.map((ms, i) => setTimeout(sync, ms, i === soon.length - 1)); }
  function sync(settled = true) {
    if (document.hidden) return;
    if (drive.running) { if (settled) timers.push(setTimeout(sync, 100)); return; }
    const seen = see();
    if (!seen) return;
    if (seen.covered) { timers.push(setTimeout(sync, 250)); return; }
    scale();
    // Another tool of the same button lights the same one: whether the key picked it or changed an atom shows a moment later
    const same = seen.cell === TOOLS[active]?.cell;
    if (keyed && !settled && same) return;
    const k = keyed; keyed = null;
    let id = null;
    if (k && k.revision === revision() && (!same || fixed !== moves && (k.status === drive.status() || !/valence|overlap/.test(message)))) {
      id = k.digit ? "ring" + k.digit : k.key === "r" ? (circle && size === 6 ? "ringo" : "ring" + size) : k.key === "R" && TOOLS[active]?.cell === 9 ? (circle ? "ring" + size : size === 6 ? "ringo" : active)
        : k.key === "a" || k.key === "e" ? ofCell[12] : KEYS[k.key];
      if (k.key === "j") { size = 6; circle = true; }
    } else if (k && k.revision !== revision()) fixed = moves;      // it changed the atom under the pointer, and so does the next one
    if (seen.cell === 8 && seen.atom && active !== "@" + seen.atom) show("@" + seen.atom);
    else if (seen.cell < 0) { if (active && drive.inView(TOOLS[active].cell) && TOOLS[active].cell >= 0) show(null); }
    else if (id && TOOLS[id].cell === seen.cell) { if (id !== active) show(id); }
    else if (!same) show(Object.keys(TOOLS).find((n) => TOOLS[n].cell === seen.cell && (ofCell[seen.cell] ?? n) === n));
    // The key's tool opens the side panel, some a moment later: it goes again, as after a click in our bar
    if (k && id && !k.panel) opened = id;
    if (seen.panel && opened && opened === active && !asked && !TOOLS[active].choice) command("Show/hide side panel");
    if (settled || seen.panel) opened = null;
  }
  window.addEventListener("keydown", (e) => {
    if (e.isTrusted && e.key === "Escape" && fly.classList.contains("open")) { close(); e.stopImmediatePropagation(); e.preventDefault(); return; }
    if (drive.running || e.target.tagName === "INPUT") return;
    if (!e.ctrlKey && !e.altKey && !e.metaKey && !drive.typing() && e.key.length === 1) {
      const digit = e.shiftKey && /^Digit[3-8]$/.test(e.code) ? e.code[5] : null;
      keyed = { key: e.key, digit, revision: revision(), status: drive.status(), panel: root.classList.contains("panel") };
    }
    check();
  }, true);
  window.addEventListener("pointermove", (e) => { if (e.isTrusted) moves++; }, true);
  window.addEventListener("pointerup", () => { if (!drive.running) check(); }, true);
  window.addEventListener("pointerdown", (e) => { if (e.isTrusted && fly.classList.contains("open") && !e.target.closest?.(".fly, .opens")) close(); }, true);
  window.addEventListener("resize", () => { close(); check([200, 600]); });

  // Pick a tool; resolves with true once the editor shows it. Never leaves a wrong tool lit in our bar.
  function choose(id) {
    const tool = TOOLS[id];
    back();
    wanted = id; failed = "";
    show(id); close();
    return drive.run(async () => {
      if (wanted !== id) return true;                        // a later click already asks for another one
      if (!surface()) return false;
      const before = see(), writing = drive.typing();
      if (before?.covered) { drive.key("Escape"); await drive.until(() => !see()?.covered, 800); }
      await drive.release();
      const quiet = !tool.bare || await drive.deselect();
      const content = async () => JSON.stringify(await read());
      let drawing = await content();
      if (writing) for (let last = "", i = 0; last !== drawing && i < 20; i++) {       // the text just finished is a change of its own
        last = drawing; await drive.wait(60); drawing = await content();
      }
      const direct = (tool.key || tool.keys) && quiet && (tool.keys && !tool.bare || drive.nothing()) && !/^Keyboard drawing on/.test(keyboard);
      const ways = [];
      if (direct) ways.push(() => { for (const k of tool.keys ?? [tool.key]) drive.key(k); });
      if (tool.cmd) ways.push(() => { freeze(); return drive.command(tool.cmd); });
      if (tool.atom) ways.push(() => drive.pressAtom(tool.atom));
      if (tool.press || FIRST_BUTTON[id]) ways.push(() => drive.press(tool.cell));
      if (tool.panel && !before?.panel) freeze();
      const lit = () => {
        const s = drive.look();
        return s && (tool.cell < 0 || !drive.inView(tool.cell) ? s.lit.length === 0 : s.cell === tool.cell && (tool.cell !== 8 || s.atom === undefined || s.atom === id.slice(1)));
      };
      let ok = false;
      for (const way of ways) {
        await way();
        ok = await drive.until(lit, 1200);
        if (ok) break;
      }
      if (await content() !== drawing) {                     // must not happen: a tool never changes the drawing
        console.error(`Drawing tool ${id} changed the drawing`);
        drive.key("C-z"); ok = false;
      }
      // Many tools open the side panel with their properties: it stays as the user left it
      const panel = async (open) => { if (await drive.until(() => drive.look()?.panel, 400) !== open) await drive.command("Show/hide side panel"); };
      if (!before?.panel) asked = false;
      if (ok && tool.choice) await panel(true);
      else if (ok && !asked && (tool.panel || before?.panel)) await panel(false);
      await drive.frame(); await drive.frame();
      if (!ok) { failed = id; console.error(`Drawing tool ${id} did not start`); active = null; setTimeout(sync, 50); }
      see(); check([80, 500]);
      return ok;
    });
  }
  const FIRST_BUTTON = { select: 1, lasso: 1, erase: 1, tilt: 1, b1: 1, b2: 1, b3: 1, chain: 1, snake: 1, text: 1, table: 1, equipment: 1, icons: 1 };   // one button, one tool: a click there as the last way

  const command = (name, opens = false) => { back(); close(); return drive.run(async () => { if (!opens) freeze(); const ok = await drive.command(name, opens); await drive.frame(); await drive.frame(); check(); return ok; }); };
  const press = (combo) => { back(); close(); return drive.run(async () => { await drive.release(); surface().focus({ preventScroll: true }); drive.key(combo); await drive.frame(); check(); return true; }); };

  const panel = (name) => { asked = true; return command(name); };
  const RUN = { templates: () => panel("Templates panel"), cycle: () => command("Catalytic cycle") };       // commands among the tools of "insert"

  // -- flyouts, menus, tooltips ------------------------------------------------------------------------------------------------------
  let owner = null;
  function close() { fly.classList.remove("open"); owner?.classList.remove("open"); owner?.setAttribute("aria-expanded", "false"); owner = null; hideTip(); }
  function open(from, build, below = false) {
    if (owner === from) return close();
    close();
    fly.replaceChildren(); fly.className = "fly"; build(fly);
    owner = from; from.classList.add("open"); from.setAttribute("aria-expanded", "true"); fly.classList.add("open");
    const a = from.getBoundingClientRect(), w = fly.offsetWidth, h = fly.offsetHeight, pad = 6;
    let x = a.left, y = a.top > innerHeight / 2 ? a.top - h - pad : a.bottom + pad;
    if (!below) { x = bar.getBoundingClientRect().right + pad; y = a.top - 8; }
    fly.style.left = Math.max(pad, Math.min(x, innerWidth - w - pad)) + "px";
    fly.style.top = Math.max(pad, Math.min(y, innerHeight - h - pad)) + "px";
    if (document.activeElement === from) enter(fly);         // opened by key
  }
  let tipTimer = 0;
  function hideTip() { clearTimeout(tipTimer); tip.classList.remove("open"); }
  function hint(button, name, keys = "", below = false) {
    button.setAttribute("aria-label", name + (keys ? ` (${keys})` : ""));
    const show = () => {
      hideTip();
      if (owner === button) return;
      tipTimer = setTimeout(() => {
        tip.innerHTML = ""; tip.append(el("span", "", name)); if (keys) tip.append(el("kbd", "", keys));
        tip.classList.add("open");
        const a = button.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
        const x = below ? a.left + a.width / 2 - w / 2 : bar.getBoundingClientRect().right + 6, y = !below ? a.top + a.height / 2 - h / 2 : a.top > innerHeight / 2 ? a.top - h - 6 : a.bottom + 6;
        tip.style.left = Math.max(4, Math.min(x, innerWidth - w - 4)) + "px"; tip.style.top = Math.max(4, Math.min(y, innerHeight - h - 4)) + "px";
      }, 450);
    };
    button.addEventListener("pointerenter", show); button.addEventListener("focus", show);
    for (const type of ["pointerleave", "pointerdown", "blur"]) button.addEventListener(type, hideTip);
  }
  const push = (cls, inner, run) => { const b = el("button", cls, inner); b.type = "button"; b.tabIndex = -1; b.addEventListener("click", run); return b; };

  function tiles(into, family) {
    const caption = el("div", "caption"), title = () => { caption.replaceChildren(el("span", "", t("f_" + family))); };
    title(); into.append(caption);
    for (const [head, ids] of FLY[family]) {
      if (head) into.append(el("div", "head", t("g_" + head)));
      const grid = el("div", "grid");
      grid.style.gridTemplateColumns = `repeat(${WIDE[family]},40px)`;
      for (const id of [...ids, ...(family === "insert" ? Object.keys(RUN) : [])]) {
        const b = push("tile" + (id === active ? " on" : ""), icon(id, 24), () => (RUN[id] ? RUN[id](id) : choose(id)));
        b.dataset.tool = id; b.setAttribute("aria-label", t(id));
        for (const type of ["pointerenter", "focus"]) b.addEventListener(type, () => { caption.replaceChildren(el("span", "", t(id))); const k = toolKey(id); if (k) caption.append(el("kbd", "", k)); });
        grid.append(b);
      }
      grid.addEventListener("pointerleave", title); into.append(grid);
    }
  }
  function elements(into) {
    into.append(el("div", "caption", `<span>${t("f_elements")}</span>`));
    const grid = el("div", "pse");
    PSE.forEach((s, i) => {
      const [row, column] = spot(i + 1), b = push("cell" + ("@" + s === active ? " on" : ""), s, () => choose("@" + s));
      b.style.gridArea = `${row} / ${column}`; b.dataset.tool = "@" + s; b.setAttribute("aria-label", toolName("@" + s));
      for (const type of ["pointerenter", "focus"]) b.addEventListener(type, () => { into.firstChild.firstChild.textContent = `${s} · ${i + 1}`; });
      grid.append(b);
    });
    into.append(grid);
  }
  // Rows: [text, action, symbol or null, key, ticked] or "-" for a line
  function menu(rows) {
    return (into) => {
      into.classList.add("menu");
      for (const row of rows) {
        if (row === "-") { into.append(el("hr")); continue; }
        if (typeof row === "string") { into.append(el("div", "head", row)); continue; }
        if (row instanceof Element) { into.append(row); continue; }
        const [name, run, symbol, keys, ticked] = row, b = push("row", "", run);
        b.append(el("i", "", ticked ? icon("tick", 16) : symbol ? icon(symbol, 18) : ""), el("span", "", name)); if (keys) b.append(el("kbd", "", keyName(keys)));
        into.append(b);
      }
    };
  }

  // -- tool bar -------------------------------------------------------------------------------------------------------------------
  for (const names of BAR) {
    const group = el("div", "group"); group.setAttribute("role", "group");
    for (const name of names) {
      const family = name[0] === "+" ? name.slice(1) : null;
      const b = push("tool" + (family ? " opens" : ""), `<span>${face(family ? FIRST_OF[family] ?? "periodic" : name)}</span>` + (family ? icon("side", 11) : ""), (e) => {
        if (!family) return void choose(name);
        const was = owner === b;
        if (!was && e.detail && last[family] && family !== "insert" && active !== last[family]) choose(last[family]);
        if (was) close(); else open(b, (into) => (family === "elements" ? elements(into) : tiles(into, family)));
      });
      if (family) b.setAttribute("aria-haspopup", "true");
      b.dataset.name = name; hint(b, family ? t("f_" + family) : toolName(name), family ? "" : toolKey(name));
      buttons.set(name, b); group.append(b);
    }
    bar.append(group);
  }

  // -- top: the tool and how it works, or what can be done with the selection -----------------------------------------------------------
  const round = (symbol, name, run, keys = "") => { const b = push("flat", icon(symbol, 18), run); hint(b, name, keys && keyName(keys), true); return b; };
  const drop = (symbol, name, rows, label = "", tip = name) => {
    const b = push("flat drop opens", icon(symbol, 18) + (label ? `<span>${label}</span>` : "") + icon("down", 12), () => open(b, menu(rows()), true));
    b.setAttribute("aria-haspopup", "true"); hint(b, tip, "", true); return b;
  };
  const kind = (id) => (!id ? "none" : id[0] === "@" ? "atom" : TOOLS[id].cell === 7 || /^b\d$/.test(id) ? (id === "b2" ? "double" : id === "hbond" ? id : "bond") : ["curved", "fishhook"].includes(id) ? "flow" : { 9: "ring", 10: "chain", 11: "chain", 12: "arrow", 18: "shape", 19: "shape", 20: "shape", 22: "symbol", 23: "orbital" }[TOOLS[id].cell] ?? id);
  const counted = () => parts.map((p) => {
    const n = /^(\d+) (\w+?)s?$/.exec(p);
    const mark = Object.keys(TOOLS).find((id) => TOOLS[id].cell > 21 && TOOLS[id].cell < 24 && TOOLS[id].cmd.replace(" symbol graphic", "") === p);
    return n ? `${n[1]} ${t(`n_${n[2]}${n[1] === "1" ? "" : "s"}`)}` : mark ? t(mark) : ui.text["s_" + p.toLowerCase().replace(/\W/g, "")] ?? p;
  }).join(" · ");
  const selecting = () => ["select", "lasso"].includes(active);
  let drawn = "";
  function options() {
    const some = selecting() && parts.length > 0, onlyText = some && parts.join() === "Text", showNative = native || active === "text" || onlyText || (drive.typing() !== null && !drive.running);
    root.classList.toggle("native", showNative);
    const now = JSON.stringify([active, some && parts, showNative]);
    if (now === drawn) return;
    drawn = now; if (owner && top.contains(owner)) close();
    if (top.contains(document.activeElement)) back();
    top.replaceChildren();
    if (!some) {
      if (active) top.append(el("b", "", `${toolName(active)}`), el("span", "muted", t("h_" + kind(active))));
      return;
    }
    const turn = el("label", "row angle", `<i>${icon("cw", 18)}</i><span>${t("a_angle")}</span>`), field = el("input");
    field.type = "text"; field.inputMode = "decimal"; field.placeholder = "30°"; turn.append(field);
    field.addEventListener("keydown", (e) => { e.stopPropagation(); const n = parseFloat(field.value.replace(",", ".")); if (e.key === "Enter" && Number.isFinite(n)) command(`rotate ${n}`); else if (e.key === "Escape") close(); });
    const scale = el("label", "row angle", `<i>${icon("scale", 18)}</i><span>${t("a_scale")}</span>`), percent = el("input");
    percent.type = "text"; percent.inputMode = "decimal"; percent.placeholder = "150 %"; scale.append(percent);
    percent.addEventListener("keydown", (e) => { e.stopPropagation(); const n = parseFloat(percent.value.replace(",", ".")); if (e.key === "Enter" && n > 0) command(`scale ${n}`); else if (e.key === "Escape") close(); });
    const row = (name, how, symbol, keys) => [t(name), how, symbol, keys];
    top.append(el("b", "", counted()), el("span", "gap"),
      round("fliph", t("a_fliph"), () => press("C-S-v"), "C-S-V"), round("flipv", t("a_flipv"), () => press("C-S-h"), "C-S-H"),
      drop("cw", t("a_rotate"), () => [row("a_cw15", () => press("A-ArrowDown"), "cw", "A-ArrowDown"), row("a_ccw15", () => press("A-ArrowUp"), "ccw", "A-ArrowUp"),
        row("a_cw1", () => press("A-ArrowRight"), null, "A-ArrowRight"), row("a_ccw1", () => press("A-ArrowLeft"), null, "A-ArrowLeft"),
        row("a_180", () => command("rotate 180")), row("a_90", () => command("rotate 90")), "-", turn]),
      drop("alignl", t("a_align"), () => [row("a_left", () => press("C-A-S-l"), "alignl", "C-A-S-L"), row("a_center", () => command("Align center"), "alignc", "C-A-S-M"), row("a_right", () => press("C-A-S-r"), "alignr", "C-A-S-R"),
        row("a_top", () => press("C-A-S-t"), "alignt", "C-A-S-T"), row("a_middle", () => command("Align middle"), "alignm", "C-A-S-C"), row("a_bottom", () => press("C-A-S-b"), "alignb", "C-A-S-B"), "-",
        row("a_disth", () => press("C-A-S-h"), "disth", "C-A-S-H"), row("a_distv", () => press("C-A-S-v"), "distv", "C-A-S-V")]),
      drop("space", t("a_space"), () => [row("tilt", () => choose("tilt"), "tilt"), "-", row("a_tiltup", () => press("A-S-ArrowUp"), null, "A-S-ArrowUp"), row("a_tiltdown", () => press("A-S-ArrowDown"), null, "A-S-ArrowDown"),
        row("a_tiltleft", () => press("A-S-ArrowLeft"), null, "A-S-ArrowLeft"), row("a_tiltright", () => press("A-S-ArrowRight"), null, "A-S-ArrowRight"), "-", row("a_opt3d", () => command("3D optimize…", true), "space"), row("a_model", () => command("Show as 3D model"))]),
      round("font", t("a_font"), () => { native = true; options(); }),
      drop("more", t("a_more"), () => [row("a_group", () => press("C-g"), "group", "C-G"), row("a_ungroup", () => press("C-S-g"), null, "C-S-G"), row("a_double", () => command("Duplicate")), "-",
        row("a_front", () => command("Bring to front")), row("a_back", () => command("Send to back")), "-", scale, row("a_join", () => press("C-j"), null, "C-J"),
        row("a_step", () => command("Reaction arrow and copy"), "forward"), row("a_ion", () => command("Bracket ion"), "ts"), row("a_expand", () => command("Expand abbreviations")),
        row("a_panel", () => command("Wrap in panel")), "-", row("a_props", () => panel("Properties panel"))]));
  }

  // -- bottom: what the editor says, style, view, zoom -------------------------------------------------------------------------------------
  const say = el("span", "say"), styleName = el("span");
  const styles = push("flat drop opens", "", async () => {
    const own = await document_style();
    open(styles, menu([t("v_journal"), ...STYLES.map((s) => [s, () => command("Drawing style: " + s.replace("/ ", "")), null, "", own === s]), "-", t("v_colors"), ...THEMES.map((c) => [t("c_" + c), () => command("Color theme: " + c)]), "-",
      [t("v_styles"), () => panel("Drawing style panel")], [t("v_themes"), () => panel("Theme generator panel")]]), true);
  });
  styles.append(styleName, el("em", "", icon("down", 12))); hint(styles, t("v_style"), "", true);
  const document_style = async () => { try { const doc = await read(); return doc.drawing_style?.name ?? STYLES[0]; } catch { return STYLES[0]; } };
  async function text() {
    const name = await document_style();
    if (styleName.textContent !== name) styleName.textContent = name;
  }
  const view = drop("more", t("v_view"), () => [[t("v_grid"), () => command("Toggle grid")], [t("v_rulers"), () => press("C-;"), null, "C-;"], [t("v_cross"), () => command("Toggle crosshair")], [t("v_guides"), () => command("Toggle smart guides")], "-",
    [t("v_length"), () => press("C-l"), null, "C-L"], [t("v_angles"), () => press("C-e"), null, "C-E"], [t("v_reset"), () => command("Reset bond drawing")], "-",
    [t("v_stereo"), stereo], [t("v_page"), () => panel("Page setup…")], [t("v_keys"), () => press("F8"), null, "F8"], [t("v_bars"), () => { close(); enter(bar); }, null, "A-F10"], [t("v_leave"), () => { close(); window.elucidaHost.call("leave", "{}", () => {}); }, null, "F6"], [t("v_help"), () => command("Help shortcuts", true)]], t("v_view"), t("v_tip"));
  view.querySelector("svg").remove();
  async function stereo() { const doc = await read(); return command(doc.atom_labels?.stereo ? "Hide stereodescriptors" : "Show stereodescriptors"); }
  const zoom = drop("more", t("v_zoom"), () => [50, 75, 100, 150, 200, 400].map((n) => [`${n} %`, () => command("zoom " + n)]), t("v_zoom"));
  zoom.querySelector("svg").remove();
  const figure = el("canvas"), named = zoom.querySelector("span");
  zoom.prepend(figure);
  function scale() { const shown = drive.percent(figure); figure.hidden = !shown; named.hidden = shown; }
  window.addEventListener("wheel", () => check([80, 300]), { capture: true, passive: true });
  foot.append(say, styles, view, el("span", "bar"), round("zoomout", t("v_out"), () => press("C--"), "C--"), zoom, round("zoomin", t("v_in"), () => press("C-="), "C-="));

  // -- selection and messages: the editor's status line ------------------------------------------------------------------------------------------
  let keyboard = "";
  function listen() {
    const all = drive.status().split(" · ");
    let n = all.length;
    if (n) n--;
    while (n > 0 && COUNT.test(all[n]) && COUNT.test(all[n - 1])) n--;
    const found = all.slice(n);
    if (found.join() !== parts.join()) native = false;       // another selection: back to our own bar
    parts = MARKER.test(found[0]) ? [] : found.filter(Boolean);
    message = all.slice(0, n).join(" · ");
    if (/^Keyboard drawing (on|off)/.test(message)) keyboard = message;
    const known = MESSAGES.find(([test]) => test.test(message));
    say.textContent = NOISE.test(message) ? (/^Keyboard drawing on/.test(keyboard) ? t("m_keyboard") : "") : known ? known[0].exec(message).reduce((s, part, i) => s.replace(`{${i}}`, part), t(known[1])) : message;
    say.classList.toggle("warn", /valence|overlap|too large|No compatible|Can't /.test(message));
    say.title = say.textContent;
    options();
    if (!drive.running) check([60]);
  }
  new MutationObserver(listen).observe(document.getElementById("reshiki-editor-status"), { childList: true, characterData: true, subtree: true });
  document.addEventListener("focusin", options); document.addEventListener("focusout", () => setTimeout(options, 0));
  show("select"); listen(); text(); check([300, 1000]);

  return { ids: Object.keys(TOOLS), cellOf: (id) => TOOLS[id].cell, choose, command, press, look: drive.look, get active() { return active; }, get failed() { return failed; }, get missing() { return [...missing]; }, get parts() { return parts; },
    idle: () => drive.run(async () => { await drive.frame(); return true; }), panel: () => { asked = !see()?.panel; return command("Show/hide side panel"); }, refresh: text, welcome };
}
