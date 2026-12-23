// Runs the tools and commands of the editor for our own bars (tools.js). The editor has no interface for them, but nearly
// every one is reachable without a pixel position: by a key, or by its exact name in the command search (Ctrl+K). What a
// key does depends on the atom under the pointer or a selected one, so a tool picked by key needs an empty selection.
// Which tool is active the editor tells nowhere. It still draws its own tool column under ours: the one button with
// another background there is the active tool (`look`). Every choice is checked against it, so a new package version, window
// size or scale cannot switch the wrong tool without a word.
export const HEAD = 54, COLUMN = 104, OPTIONS = 46, STATUS = 44;    // its header, tool column, option row, status row
const STEP = 1, LEFT = [18, 54], WIDTH = 32, FIRST = 17, CELLS = 26; // its tool buttons: gap, left edges, width, first row
const mac = /mac/i.test(navigator.userAgentData?.platform || navigator.platform || "");
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const frame = () => Promise.race([new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0))), wait(120)]);   // a hidden page draws no frames

export function driver({ surface, click, wheel, ready, revision, busy }) {
  const status = () => document.getElementById("reshiki-editor-status")?.textContent ?? "";
  // The editor's text field, while one of its texts, fields or the command search wants keys
  const typing = () => (document.activeElement?.hasAttribute("data-reshiki-keys") ? document.activeElement : null);
  const send = (type, key, code, held) => (typing() ?? surface())?.dispatchEvent(new KeyboardEvent(type, { key, code, bubbles: true, cancelable: true, ...held }));

  // combo: "C-S-a" (C: Ctrl, on a Mac Command), "A-ArrowUp", "S-5", "j", "J"
  const MODS = { C: mac ? ["Meta", "MetaLeft", "metaKey"] : ["Control", "ControlLeft", "ctrlKey"],
    S: ["Shift", "ShiftLeft", "shiftKey"], A: ["Alt", "AltLeft", "altKey"] };
  const code = (k) => (/^[a-z]$/i.test(k) ? "Key" + k.toUpperCase() : /^\d$/.test(k) ? "Digit" + k
    : { "/": "Slash", "=": "Equal", "-": "Minus", ";": "Semicolon" }[k] ?? k);
  function key(combo) {
    const parts = combo.split(/-(?=.)/), name = parts.pop(), held = {};
    if (/^[A-Z]$/.test(name) && !parts.includes("S")) parts.push("S");
    for (const m of parts) { held[MODS[m][2]] = true; send("keydown", MODS[m][0], MODS[m][1], held); }
    send("keydown", name, code(name), held); send("keyup", name, code(name), held);
    for (const m of parts.reverse()) { delete held[MODS[m][2]]; send("keyup", MODS[m][0], MODS[m][1], held); }
  }

  // -- what the editor shows --------------------------------------------------------------------------------------------
  const strip = document.createElement("canvas"), ink = strip.getContext("2d", { willReadFrequently: true });
  const rows = document.createElement("canvas"), lines = rows.getContext("2d", { willReadFrequently: true });
  const rowHeight = () => (surface().clientHeight < 760 ? 25 : 28);
  // Its atom buttons follow below the tools (rows of 32); in a low window the column scrolls and they are out of sight
  const ATOMS = { H: [22, 0], C: [52, 0], N: [82, 0], O: [22, 1], S: [52, 1], P: [82, 1], F: [22, 2], Cl: [52, 2], Br: [82, 2], "*": [30, 3], R: [74, 3] };
  const end = () => innerHeight - 119, atomsTop = () => FIRST + CELLS / 2 * (rowHeight() + STEP) + 39;
  const hidden = () => Math.max(0, atomsTop() + 127 - end());
  // Width of the side panel at the right, 0 when it is shut: its left margin is a band in the colour of the bars. The user
  // can make it wider, a narrow window makes it narrower and lays it over the paper.
  function panelWidth(source, k, plain) {
    const w = Math.min(source.clientWidth - COLUMN, 700), top = HEAD + OPTIONS + 56, h = innerHeight - OPTIONS - 56 - STATUS, at = [0.02, 0.2, 0.4, 0.6, 0.8, 0.97];   // below its tabs
    rows.width = w; rows.height = at.length;
    lines.imageSmoothingEnabled = false;
    at.forEach((f, i) => lines.drawImage(source, (source.clientWidth - w) * k, Math.round((top + f * h) * k), w * k, 1, 0, i, w, 1));
    const px = lines.getImageData(0, 0, w, at.length).data;
    const same = (x) => at.every((_, i) => [0, 1, 2].every((c) => Math.abs(px[4 * (i * w + x) + c] - plain[c]) < 3));
    for (let x = 0, run = 0; x < w - 200; x++) { run = same(x) ? run + 1 : 0; if (run === 8) return w - x + 7; }
    return 0;
  }
  // cell: active tool button, -1 for a tool without one. atom: active atom button. panel: width of the side panel. plain:
  // colour of its bars
  function look() {
    const source = surface();
    if (!source?.width || !source.clientWidth) return null;
    const k = source.width / source.clientWidth, h = rowHeight(), tall = Math.round(atomsTop() + 115);
    strip.width = COLUMN; strip.height = tall;
    ink.imageSmoothingEnabled = false;
    ink.drawImage(source, 0, HEAD * k, COLUMN * k, tall * k, 0, 0, COLUMN, tall);
    const px = ink.getImageData(0, 0, COLUMN, tall).data;
    const at = (x, y) => { const i = 4 * (Math.round(y) * COLUMN + Math.round(x)); return [px[i], px[i + 1], px[i + 2]]; };
    const far = (a, b) => Math.max(...a.map((v, i) => Math.abs(v - b[i])));
    const plain = at(8, 8), lit = [];
    for (let i = 0; i < CELLS; i++) {
      const x = LEFT[i % 2], y = FIRST + Math.floor(i / 2) * (h + STEP);
      if (y + h < end() && [[3, h / 2], [WIDTH - 4, h / 2 - 4], [WIDTH / 2, 3]].filter(([dx, dy]) => far(at(x + dx, y + dy), plain) > 5).length > 1) lit.push(i);
    }
    const atom = hidden() ? undefined : Object.keys(ATOMS).find((s) => [[-9, 9], [9, 9], [-9, -9]].every(([dx, dy]) => far(at(ATOMS[s][0] + dx, atomsTop() + 32 * ATOMS[s][1] + dy), plain) > 5));
    return { cell: lit.length === 1 ? lit[0] : -1, atom, lit, plain, panel: panelWidth(source, k, plain) };
  }
  // The editor's zoom figure (nothing else tells it), redrawn in the text colour of our bar. False: nothing there
  function percent(target) {
    const source = surface();
    if (!source?.width || !source.clientWidth) return false;
    const k = source.width / source.clientWidth, w = Math.round(38 * k), h = Math.round(18 * k), pen = target.getContext("2d", { willReadFrequently: true });
    target.width = w; target.height = h; target.style.width = w / k + "px"; target.style.height = h / k + "px";
    pen.drawImage(source, (innerWidth - 125) * k, (HEAD + innerHeight - 31) * k, w, h, 0, 0, w, h);
    const image = pen.getImageData(0, 0, w, h), px = image.data, [r, g, b] = getComputedStyle(target).color.match(/[\d.]+/g).map(Number);
    const back = [px[0], px[1], px[2]], dark = back[0] < 128;
    let ink = 0;
    for (let i = 0; i < px.length; i += 4) {
      const strength = Math.min(1, Math.abs(px[i] - back[0]) / (dark ? 235 - back[0] : back[0] - 35) * 1.15);
      ink = Math.max(ink, strength);
      px[i] = r; px[i + 1] = g; px[i + 2] = b; px[i + 3] = Math.round(255 * strength);
    }
    pen.putImageData(image, 0, 0);
    return ink > 0.4;
  }
  function press(cell) {                                     // a click on one of its tool buttons (host.js clicks the status row after it)
    const h = rowHeight();
    click(LEFT[cell % 2] + WIDTH / 2, FIRST + Math.floor(cell / 2) * (h + STEP) + h / 2);
    return wait(90);
  }
  const inView = (cell) => FIRST + (Math.floor(cell / 2) + 1) * (rowHeight() + STEP) < end();
  async function pressAtom(symbol) {
    const gone = hidden(), [x, row] = ATOMS[symbol];
    if (gone) { wheel(52, 150, 3000); await wait(150); }
    click(x, atomsTop() + 32 * row - gone);
    await wait(90);
    if (gone) { wheel(52, 150, -3000); await wait(150); }
  }

  // -- one thing after the other ----------------------------------------------------------------------------------------
  let queue = Promise.resolve(), running = 0;
  function run(job) {
    if (!running++) busy(true);
    const done = queue.then(ready).then(job).finally(() => { if (!--running) busy(false); });
    queue = done.catch(() => {});
    return done;
  }
  const until = async (test, ms = 2500) => {
    for (const end = performance.now() + ms; !test(); await wait(4)) if (performance.now() > end) return false;
    return true;
  };

  // A text being written is kept, as with a click beside it. A field of the side panel lets go by a click on the status row.
  async function release() {
    if (!typing()) return;
    key("C-Enter");
    if (await until(() => !typing(), 250)) return;
    click(300, innerHeight - 6); await wait(90);
    if (!await until(() => !typing(), 500)) { key("Escape"); await until(() => !typing(), 300); }
  }
  // The search takes the whole name at once and lists an exact name first. It must never stay open: it also offers to open
  // and close drawings, and the next key would go into its field.
  // opens: it opens a window of the editor that takes the keys itself.
  async function command(name, opens = false) {
    await release();
    surface().focus({ preventScroll: true });
    key("C-k");
    if (!await until(typing)) { key("Escape"); return false; }
    typing().dispatchEvent(new InputEvent("beforeinput", { data: name, inputType: "insertText", bubbles: true, cancelable: true }));
    key("Enter");
    if (opens) return wait(200).then(() => true);
    if (!await until(() => !typing(), 700)) { key("Escape"); await until(() => !typing(), 500); return false; }
    await frame();
    return true;
  }
  const nothing = () => /(^|· )No selection$/.test(status());
  async function deselect() {                                // everything, then its opposite: changes no drawing
    if (nothing()) return true;
    key("C-a"); await frame(); key("C-S-a");
    return until(nothing, 1500);
  }

  return { mac, key, command, look, percent, press, pressAtom, inView, run, until, frame, wait, status, typing, nothing, deselect, release, revision,
    get running() { return running > 0; } };
}
