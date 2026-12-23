// Elucida's side of the drawing editor. ReShiki draws; loading, saving, the publication cut, figures, prediction and the
// chemical clipboard go through its open native format (JSON) and the converter without a user interface. The Qt host
// (elucida/app/drawing_editor.py) owns files and the clipboard; this page never sees a path.
import { mount } from "./editor/src/editor.js";
import * as convert from "./headless/src/index.js";
import { toolbars } from "./tools.js";

const query = new URLSearchParams(location.search);
for (const [name, value] of Object.entries({ page: `#${query.get("page")}`, line: `#${query.get("line")}`, radius: `${Number(query.get("radius"))}px`,
  canvas: query.get("canvas") === "dark" ? "#000" : "#fff" })) document.documentElement.style.setProperty(`--${name}`, value);
const UNIT = 42 / 14.4;                  // native units per point (ACS bond: 42 units, 14.4 pt)
const EMPTY = { version: 30, atom_labels: { carbons: "skeletal", hydrogens: true, stereo: false },
  atoms: [], bonds: [], annotations: [], arrows: [], graphics: [], groups: [] };
const EMPTY_SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>';

let editor = null;                       // null: no WebGL; files still load, save and convert, nothing can be drawn
let held = structuredClone(EMPTY);       // the drawing while there is no editor
let saved = "", sent = null, dark = query.get("canvas") === "dark", loading = false, revision = 0;
let figures = new Map();                 // picture hash -> {key, kind, svg}: figures Elucida made from data
let loads = 0, placed = "";              // for the view: drawing and page size it was set for
let snapshotText = null, capture = null, pasted = null;
let bars = null;                         // our tool bars over the editor's own (tools.js)

const bytes64 = (u) => { let s = ""; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode(...u.subarray(i, i + 32768)); return btoa(s); };
const from64 = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
const hash = async (text) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)))].map((b) => b.toString(16).padStart(2, "0")).join("");
const isEmpty = (doc) => !["atoms", "annotations", "arrows", "graphics"].some((k) => doc[k]?.length);

// -- the drawing ------------------------------------------------------------------------------------------------------
async function read() {                  // without the canvas colour: that is a matter of the screen, never of the file
  const doc = editor ? JSON.parse(await editor.save("rsk")) : structuredClone(held);
  delete doc.canvas_theme;
  return doc;
}
async function write(doc) {
  held = structuredClone(doc);
  if (editor) { await editor.load(JSON.stringify(dark ? { ...doc, canvas_theme: "dark" } : doc), "rsk"); pointerDrawing(); }
}
function tell(dirty) {
  if (dirty !== sent) { sent = dirty; window.elucidaHost?.state(dirty); }
}
let timer = 0;
function changed() {
  if (loading) return;
  revision++;
  clearTimeout(timer);
  timer = setTimeout(async () => { if (!loading) { const now = JSON.stringify(await read()); if (!loading) tell(now !== saved); bars?.refresh(); } }, 120);
}

async function pictures(doc) {
  return Promise.all((doc.graphics ?? []).filter((g) => g.kind === "picture" && g.picture)
    .map(async (g) => ({ graphic: g, sha: await hash(g.picture) })));
}
async function assets(doc) {
  const out = [];
  for (const { graphic, sha } of await pictures(doc)) {
    const known = figures.get(sha);
    if (known) out.push({ shapeId: graphic.id, key: known.key, kind: known.kind, sha, ...(known.svg ? { svg: known.svg } : {}) });
  }
  return out;
}

// RDKit writes BondLength="" into the root element; the converter refuses an empty number.
const filled = (text) => text.replace(/<CDXML\b[^>]*>/, (tag) => tag.replace(/\s[\w:]+\s*=\s*""/g, ""));

// A file the converter refuses leaves an empty canvas; the host then finds everything missing and protects the file.
// refs: figures of the saved file. New files name the picture by its hash, older ones only list them in drawing order.
async function load(text, refs = []) {
  loading = true;
  try {
    let doc, warnings = [];
    try {
      const got = await convert.read(filled(text), "cdxml");
      doc = JSON.parse(got.drawing); warnings = [...got.warnings];
      delete doc.canvas_theme;
    } catch (e) {
      const xml = new DOMParser().parseFromString(text, "text/xml");
      if (xml.querySelector("parsererror")) throw e;
      if (xml.querySelector("n,b,t,arrow,graphic,embeddedobject,curve,table")) warnings = [String(e?.message ?? e)];
      doc = structuredClone(EMPTY);
    }
    await write(doc);
    doc = await read();
    figures = new Map();
    const all = await pictures(doc), plain = refs.filter((r) => !r.sha);
    for (const r of refs) if (r.sha) figures.set(r.sha, r);
    if (plain.length && plain.length === all.length) all.forEach((p, i) => figures.set(p.sha, plain[i]));
    saved = JSON.stringify(doc); sent = null; tell(false); loads++; bars?.refresh();
    return { warnings, cdxml: isEmpty(doc) ? null : await convert.convert(saved, "rsk", "cdxml") };
  } finally { loading = false; }
}

// -- what a save writes -------------------------------------------------------------------------------------------------
// Only the uppermost reaction is a publication figure: the arrows of the top row with everything nearest to that row.
export function upperReaction(doc) {
  const arrows = (doc.arrows ?? []).filter((a) => a.kind !== "resonance");
  if (!arrows.length || !doc.atoms?.length) return null;
  const mid = (a) => (a.start.y + a.end.y) / 2, atom = new Map(doc.atoms.map((a) => [a.id, a])), near = new Map();
  const parent = new Map(doc.atoms.map((a) => [a.id, a.id]));
  const root = (i) => { while (parent.get(i) !== i) i = parent.get(i); return i; };
  for (const b of doc.bonds ?? []) if (parent.has(b.a) && parent.has(b.b)) parent.set(root(b.a), root(b.b));
  for (const id of atom.keys()) { const r = root(id); near.set(r, [...(near.get(r) ?? []), atom.get(id).position.y]); }
  const row = (y) => arrows.reduce((best, a) => (Math.abs(mid(a) - y) < Math.abs(mid(best) - y) ? a : best));
  const centre = (ys) => (Math.min(...ys) + Math.max(...ys)) / 2;
  const part = new Map([...near].map(([r, ys]) => [r, row(centre(ys))]));
  const used = new Set([...part.values()].map(mid));                      // stray arrows without structures are skipped
  const top = Math.min(...used), inRow = (a) => Math.abs(mid(a) - top) < 42;
  const atoms = doc.atoms.filter((a) => inRow(part.get(root(a.id)))), keep = new Set(atoms.map((a) => a.id));
  const rest = (list, y) => (list ?? []).filter((x) => inRow(row(y(x))));
  return { ...doc, atoms, bonds: (doc.bonds ?? []).filter((b) => keep.has(b.a) && keep.has(b.b)),
    annotations: rest(doc.annotations, (t) => t.position.y), arrows: (doc.arrows ?? []).filter((a) => inRow(a)),
    graphics: [], groups: [], reactions: (doc.reactions ?? []).filter((r) => arrows.some((a) => a.id === r.arrow && inRow(a))) };
}

// Split at list separators only outside brackets; decimal commas stay part of a number.
export function reagentLabels(text) {
  const parts = []; let depth = 0, start = 0;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === "(" || c === "[") depth++; else if (c === ")" || c === "]") depth = Math.max(0, depth - 1);
    if (!depth && (c === ";" || c === "\n" || (c === "," && !(/\d/.test(text[i - 1] ?? "") && /\d/.test(text[i + 1] ?? ""))))) { parts.push(text.slice(start, i)); start = i + 1; }
  }
  return [...parts, text.slice(start)].map((p) => p.trim()).filter(Boolean).flatMap((label) => {
    const m = /\s*\(\s*(\d+(?:[.,]\d+)?)\s*(eq\.?|equiv\.?|Äq\.?|mol\s*%)\s*\)\s*$/i.exec(label);
    return m ? [{ text: label, substance: label.slice(0, m.index).trim(), equiv: Number(m[1].replace(",", ".")) * (/mol/i.test(m[2]) ? 0.01 : 1) }] : [];
  });
}

// Figures made from data stay vectors: the picture in the exported SVG is replaced by the figure's own SVG.
async function vectors(svg, doc) {
  const all = await pictures(doc);
  if (!all.some((p) => figures.get(p.sha)?.svg)) return svg;
  const page = new DOMParser().parseFromString(svg, "image/svg+xml"), images = [...page.querySelectorAll("image")];
  if (images.length !== all.length) return svg;                           // unsure which is which: keep the pictures
  const order = [...all].sort((a, b) => (a.graphic.layer ?? 0) - (b.graphic.layer ?? 0));
  images.forEach((image, i) => {
    const source = figures.get(order[i].sha)?.svg;
    if (!source || /<!ENTITY|<script|<foreignObject|\son\w+=/i.test(source)) return;
    const prefix = `f${i}_`, figure = new DOMParser().parseFromString(source, "image/svg+xml").documentElement;
    if (figure.localName !== "svg" || !figure.getAttribute("viewBox")) return;
    for (const el of [figure, ...figure.querySelectorAll("*")]) for (const attr of [...el.attributes]) {
      if (attr.name === "id") attr.value = prefix + attr.value;
      else if (attr.localName === "href" && attr.value.startsWith("#")) attr.value = "#" + prefix + attr.value.slice(1);
      else if (attr.localName === "href" && !attr.value.startsWith("data:image/png;base64,")) el.removeAttributeNode(attr);
      else if (attr.value.includes("url(#")) attr.value = attr.value.replaceAll("url(#", "url(#" + prefix);
    }
    for (const el of figure.querySelectorAll("metadata")) el.remove();
    for (const name of ["x", "y", "width", "height", "transform"]) {
      if (image.hasAttribute(name)) figure.setAttribute(name, image.getAttribute(name));
      else figure.removeAttribute(name);
    }
    figure.setAttribute("preserveAspectRatio", "none");
    image.replaceWith(page.importNode(figure, true));
  });
  return new XMLSerializer().serializeToString(page);
}

async function files(doc) {
  if (isEmpty(doc)) {
    const text = JSON.stringify(EMPTY);
    return { cdxml: await convert.convert(text, "rsk", "cdxml"), cdx: bytes64(await convert.convert(text, "rsk", "cdx")), svg: EMPTY_SVG };
  }
  const text = JSON.stringify(doc);
  return { cdxml: await convert.convert(text, "rsk", "cdxml"), cdx: bytes64(await convert.convert(text, "rsk", "cdx")),
    svg: await vectors(await convert.renderSvg(text, "rsk", { theme: "light", idPrefix: "e" }), doc) };
}
async function snapshot() {
  const doc = await read(), text = JSON.stringify(doc), si = upperReaction(doc);
  const bundle = { ...(await files(doc)), si: si ? await files(si) : null, assets: await assets(doc), tables: [],
    reagents: (doc.annotations ?? []).flatMap((a) => reagentLabels(a.text ?? "").map((r) => ({ id: a.id, ...r }))) };
  snapshotText = text;
  return bundle;
}
async function markSaved() {             // edits made while the files were written stay unsaved
  saved = snapshotText ?? JSON.stringify(await read());
  sent = null; tell(JSON.stringify(await read()) !== saved);
}

// -- figures made from data ----------------------------------------------------------------------------------------------
function bounds(doc) {
  const at = [...(doc.atoms ?? []).map((a) => a.position), ...(doc.annotations ?? []).map((a) => a.position),
    ...(doc.arrows ?? []).flatMap((a) => [a.start, a.end]),
    ...(doc.graphics ?? []).flatMap((g) => (g.origin && g.axis_x && g.axis_y ? [g.origin, { x: g.origin.x + g.axis_x.x + g.axis_y.x, y: g.origin.y + g.axis_x.y + g.axis_y.y }] : []))]
    .filter((p) => Number.isFinite(p?.x) && Number.isFinite(p?.y));
  return at.length ? { x: (Math.min(...at.map((p) => p.x)) + Math.max(...at.map((p) => p.x))) / 2, bottom: Math.max(...at.map((p) => p.y)) } : null;
}
async function putAsset(input, target) {
  const png = Uint8Array.from(input.png.match(/../g), (h) => parseInt(h, 16)), doc = await read();
  if (!/^[\w-]{1,80}$/.test(input.key) || !["profile", "orbital"].includes(input.kind) || png[1] !== 0x50
      || ![input.width, input.height].every((x) => x > 0 && x <= 10000)) throw new Error("Invalid figure");
  let graphic = target === undefined ? undefined : doc.graphics.find((g) => g.id === target && g.picture);
  if (target !== undefined && !graphic) throw new Error("The selected figure no longer exists");
  if (graphic) graphic.picture = bytes64(png);                            // an update keeps place, size and rotation
  else {
    const w = input.width * UNIT, h = input.height * UNIT, b = bounds(doc);
    const id = 1 + Math.max(0, ...["atoms", "annotations", "arrows", "graphics", "groups"].flatMap((k) => (doc[k] ?? []).map((x) => x.id ?? 0)));
    graphic = { picture: bytes64(png), id, kind: "picture", origin: { x: (b?.x ?? 0) - w / 2, y: b ? b.bottom + 42 : -h / 2 },
      axis_x: { x: w, y: 0 }, axis_y: { x: 0, y: h }, style: { stroke: [0, 0, 0], fill: null, width_pt: 0.6, pattern: "solid" },
      sides: "both", phase: "solid", phase_flipped: false, layer: -1 };
    doc.graphics = [...(doc.graphics ?? []), graphic];
  }
  loading = true;
  try { await write(doc); } finally { loading = false; }
  const now = (await read()).graphics.find((g) => g.id === graphic.id);   // the editor may have rewritten the PNG
  figures.set(await hash(now.picture), { key: input.key, kind: input.kind, svg: input.svg });
  changed();
  return graphic.id;
}

// -- prediction (view only; the host keeps it out of every output) ---------------------------------------------------------
async function predict(token, nucleus, mhz) {
  let value, error;
  try {
    const doc = await read(), parent = new Map(doc.atoms.map((a) => [a.id, a.id])), parts = new Map();
    const root = (i) => { while (parent.get(i) !== i) i = parent.get(i); return i; };
    for (const b of doc.bonds) parent.set(root(b.a), root(b.b));
    for (const a of doc.atoms) parts.set(root(a.id), [...(parts.get(root(a.id)) ?? []), a.id]);
    const largest = [...parts.values()].sort((a, b) => b.length - a.length)[0];
    if (!largest) value = { fragments: 0, graph: null, prediction: null };
    else {
      const keep = new Set(largest);
      const mol = { ...structuredClone(EMPTY), version: doc.version, atoms: doc.atoms.filter((a) => keep.has(a.id)), bonds: doc.bonds.filter((b) => keep.has(b.a)) };
      const p = await convert.predictNmr(JSON.stringify(mol), "rsk", nucleus), at = new Map();
      for (const r of p.rows) if (r.ppm !== null) at.set(r.ppm.toFixed(3), (at.get(r.ppm.toFixed(3)) ?? 0) + (nucleus === "1H" ? r.hydrogen_count ?? 0 : 1));
      const signals = [...at].filter(([, n]) => n).map(([ppm, n]) => ({ shift: Number(ppm), nuclei: n }));
      value = { fragments: parts.size, graph: await convert.smiles(JSON.stringify(mol), "rsk"), prediction: signals.length ? {
        signals, credit: p.credit, conditions: p.conditions,
        lines: signals.map((s) => ({ ppm: s.shift, h: s.nuclei, w: (nucleus === "1H" ? 1.2 : 40) / mhz })) } : null };
    }
  } catch (e) { error = String(e?.message ?? e); }
  window.elucidaHost.call("prediction", JSON.stringify({ token, value, error }), () => {});
}

// -- header commands, view, clipboard ------------------------------------------------------------------------------------
// A click on the editor's own surface at a point of the page. Its coordinates are multiplied by the screen's scale once
// more for events a page makes itself.
function press(x, y) {
  const canvas = surface(), k = window.realPixelRatio;
  if (!canvas) return false;
  const send = (type, px, py, buttons) => canvas.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true,
    clientX: px * k, clientY: py * k, pointerId: 1, pointerType: "mouse", isPrimary: true, button: 0, buttons }));
  send("pointermove", x, y, 0); send("pointerdown", x, y, 1); send("pointerup", x, y, 0);
  setTimeout(() => {                       // a click on the empty status row: no tooltip and no focus ring stay behind
    for (const [type, buttons] of [["pointermove", 0], ["pointerdown", 1], ["pointerup", 0]]) send(type, 300, innerHeight - 6, buttons);
  }, 60);
  return true;
}
const surface = () => document.querySelector("#editor canvas");     // appears with the first picture, a hidden page has none
function key(type, name, code = name) {
  surface()?.dispatchEvent(new KeyboardEvent(type, { key: name, code, ctrlKey: name === "Control" && type === "keydown", bubbles: true, cancelable: true }));
}
// Elucida has saved before it leaves this page: no question from the editor (a dialog would stop the whole app).
window.addEventListener("beforeunload", (e) => e.stopImmediatePropagation(), true);
// Qt reports a released Ctrl, Shift or Alt as still held. The editor then swallows the next key (Ctrl+A, Delete).
const HELD = { Control: "ctrlKey", Shift: "shiftKey", Alt: "altKey", Meta: "metaKey" };
window.addEventListener("keyup", (e) => {
  const flag = HELD[e.key];
  if (!e.isTrusted || !flag || !e[flag]) return;
  e.stopImmediatePropagation(); e.preventDefault();
  const { ctrlKey, shiftKey, altKey, metaKey } = e;
  const up = new KeyboardEvent("keyup", { key: e.key, code: e.code, location: e.location, bubbles: true, cancelable: true,
    ctrlKey, shiftKey, altKey, metaKey, [flag]: false });
  up.fromUser = true;                                                    // tools.js keeps it in line with the other keys
  e.target.dispatchEvent(up);
}, true);
// "Keyboard drawing" (F8) is on after every load: a second cursor, and a stray key puts an atom there. A key changes the
// atom that was clicked, with and without it.
let switching = false, watched = null;
// Keys go to the canvas from the start, not only after the first click into it.
window.addEventListener("focus", () => { if (document.activeElement === document.body) surface()?.focus({ preventScroll: true }); });
async function pointerDrawing() {
  if (switching) return;
  switching = true;
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  while (!surface()) await wait(100);
  if (watched !== surface()) {             // graphics driver restarted: the canvas stays empty, the host loads the page anew
    watched = surface();
    watched.focus({ preventScroll: true });
    watched.addEventListener("webglcontextlost", () => call("lost").catch(() => {}));
  }
  for (let i = 0; i < 3; i++) {
    await wait(60);
    key("keydown", "F8"); key("keyup", "F8");
    await wait(90);
    if (/drawing off/i.test(document.getElementById("reshiki-editor-status")?.textContent ?? "")) break;
  }
  switching = false;
}

// Whole drawing in view, once the page has the size of the Qt view (false: ask again). A reaction scheme then moves
// to the middle of the visible area (the upper third cut off a tall one). The editor has no call for the view: its key (again: a new size) and a wheel event.
const TOP = 43, BOTTOM = 79;             // the editor's option row; status row with the covered hint line above it
const FIT = "C-/";
function place(w, h, top) {
  if (Math.abs(innerWidth - w) > 2 || Math.abs(innerHeight - h) > 2) return false;
  if (!editor) return true;
  if (!surface()) return false;
  const again = placed.startsWith(`${loads} `);
  const fitted = again ? bars.press(FIT) : Promise.resolve();            // the editor itself centres a drawing when it opens
  placed = `${loads} ${w} ${h}`;
  // the middle of what stays visible: above the covered hint line, right of the second tool column (tools.css, low and wide)
  const aside = matchMedia("(max-height:334px) and (min-width:900px)").matches ? -52 : 0, k = window.realPixelRatio;
  if (top) fitted.then(() => setTimeout(() => wheel(innerWidth / 2, innerHeight / 2, (BOTTOM - TOP) / 2 / k, false, aside / k), 120));
  return true;
}
function wheel(x, y, deltaY, ctrlKey, deltaX = 0) {
  const canvas = surface(), k = window.realPixelRatio, at = { bubbles: true, cancelable: true, clientX: x * k, clientY: y * k };
  const pointer = (type) => canvas.dispatchEvent(new PointerEvent(type, { ...at, pointerId: 1, pointerType: "mouse", isPrimary: true }));
  if (!canvas) return;
  pointer("pointermove");
  if (ctrlKey) key("keydown", "Control", "ControlLeft");                 // the editor follows the key, not the event's flag
  canvas.dispatchEvent(new WheelEvent("wheel", { ...at, ctrlKey, deltaX, deltaY }));
  if (ctrlKey) key("keyup", "Control", "ControlLeft");
  if (!ctrlKey) setTimeout(() => pointer("pointerleave"), 60);
}
const zoom = (x, y, deltaY) => editor && wheel(x, y, deltaY, true);
const commands = { panel: () => bars?.panel(), check_structure: () => bars?.command("Check drawing"), zoom_fit: () => bars?.press(FIT) };

// Copy: the editor offers a picture and its own data; the host adds what ChemDraw and Word read.
async function copied(items) {
  for (const item of items) {
    if (!item.types.includes("text/html")) continue;
    const data = /data-reshiki="([^"]+)"/.exec(await (await item.getType("text/html")).text())?.[1];
    if (!data) continue;
    const doc = JSON.parse(new TextDecoder().decode(from64(data)));
    delete doc.canvas_theme;
    if (capture) { const done = capture; capture = null; return done(doc); }
    const text = JSON.stringify(doc), as = (f) => convert.convert(text, "rsk", f).catch(() => null);
    const out = { ...(await files(doc)), own: text, smiles: await as("smiles"), molfile: await as("mol") };
    return void (await call("copy", out));
  }
  if (capture) { const done = capture; capture = null; return done(null); }
  throw new Error("Nothing to copy");
}
if (navigator.clipboard) navigator.clipboard.write = copied;

const call = (method, data) => new Promise((resolve, reject) => window.elucidaHost.call(method, JSON.stringify(data ?? {}), (raw) => {
  const r = JSON.parse(raw); if (r.error) reject(new Error(r.error)); else resolve(r.value);
}));

// Paste: the host reads the clipboard, this turns it into the editor's own form and sends the key again.
async function paste(data) {
  pasted = null;
  const inText = ["TEXTAREA", "INPUT"].includes(document.activeElement?.tagName);       // a label or a field is being edited: plain text
  for (const [key, format] of [["own", "rsk"], ["cdxml", "cdxml"], ["cdx", "cdx"], ["molfile", "mol"], ["smiles", "smiles"], ["text", "smiles"]]) {
    if (!data[key] || inText) continue;
    try {
      const got = await convert.read(key === "cdx" ? from64(data[key]) : key === "cdxml" ? filled(data[key].trim()) : data[key].trim(), format);
      pasted = got.drawing;
      break;
    } catch { /* next format */ }
  }
  const mine = pasted;
  setTimeout(() => { if (pasted === mine) pasted = null; }, 1500);
  return pasted !== null || Boolean(data.text);
}
// The editor asks twice, by the paste event and by reading the clipboard itself. The real reading would wait for a
// permission nobody can give, so it only ever gets what the host prepared.
const pastedHtml = () => `<img data-reshiki="${bytes64(new TextEncoder().encode(pasted))}">`;
window.addEventListener("paste", (e) => {
  if (!pasted) return;
  const data = new DataTransfer(); data.setData("text/html", pastedHtml());
  Object.defineProperty(e, "clipboardData", { value: data });
}, true);
if (navigator.clipboard) navigator.clipboard.read = async () => (pasted
  ? [new ClipboardItem({ "text/html": new Blob([pastedHtml()], { type: "text/html" }) })] : []);

// The next copy goes to the caller instead of the clipboard: which figure is selected.
const captureSelection = () => new Promise((resolve) => { capture = resolve; setTimeout(() => { if (capture === resolve) { capture = null; resolve(null); } }, 1500); });
let selection = null;

// -- start ----------------------------------------------------------------------------------------------------------------
function settings(values) {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open("reshiki", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("files");
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const t = open.result.transaction("files", "readwrite");
      t.objectStore("files").put(new TextEncoder().encode(JSON.stringify(values)), "appearance.json");
      t.oncomplete = () => { open.result.close(); resolve(); }; t.onerror = () => reject(t.error);
    };
  });
}

// While Qt sets up the page, `qt` can be missing and the first message can go unanswered. Wait for an answer before
// asking again: a new QWebChannel takes over the transport, so asking too often loses every reply.
function connect() {
  return new Promise((resolve) => (function ask(attempt) {
    if (window.elucidaHost || attempt > 40) return;
    if (typeof qt === "undefined" || typeof QWebChannel === "undefined") return void setTimeout(() => ask(attempt + 1), 100);
    new QWebChannel(qt.webChannelTransport, (c) => { window.elucidaHost = c.objects.elucidaHost; resolve(); });
    setTimeout(() => ask(attempt + 1), 3000);
  })(0));
}

const api = {
  doc: read, load, snapshot, markSaved, putAsset, predict, paste, place, zoom,
  editable: false, get revision() { return revision; },
  assets: async () => assets(await read()),
  command: (name) => { commands[name]?.(); return name in commands; },
  get tools() { return bars; },
  // For screen readers, which see only an empty canvas: its name, and how the keyboard gets out
  describe: (name, hint) => {
    document.title = name;
    for (const [key, value] of [["role", "application"], ["aria-label", name], ["aria-description", hint]]) surface()?.setAttribute(key, value);
  },
  welcome: () => bars?.welcome(),
  watchSelection: () => { selection = captureSelection(); return true; },
  selectedAsset: async () => { const doc = await selection; return doc ? (await assets(doc)).length === 1 ? (await assets(doc))[0] : null : null; },
  theme: async (on) => {
    if (on === dark) return;
    dark = on;
    if (!editor) return;
    const doc = await read(); loading = true;
    try { await write(doc); } finally { loading = false; }
  },
  // Qt waits for the answer over the bridge: every function above may take a while.
  run: (id, job) => { Promise.resolve().then(job).then((value) => ({ value }), (e) => ({ error: String(e?.message ?? e) }))
    .then((r) => window.elucidaHost.reply(id, JSON.stringify(r))); },
};

try {
  await connect();
  await convert.init();
  if (!query.has("convert") && document.createElement("canvas").getContext("webgl2")) {
    await settings({ mode: query.get("ui") === "dark" ? "dark" : "light", canvas_theme: dark ? "dark" : "light" }).catch(() => {});
    editor = await mount(document.getElementById("editor"), { cjkFont: false, onChange: changed });
    bars = toolbars({ root: document.getElementById("bars"), surface, click: press, wheel: (x, y, by) => wheel(x, y, by, false), read,
      revision: () => revision, ready: async () => { while (switching) await new Promise((r) => setTimeout(r, 20)); } });
    api.editable = true;
  }
  saved = JSON.stringify(await read());
  window.elucida = api;
} catch (e) {
  console.error("Drawing editor: " + (e?.stack ?? e));
  window.elucidaFailed = String(e?.message ?? e);
}
