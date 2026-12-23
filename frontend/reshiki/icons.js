// Symbols of our drawing bars: one grid (24 x 24), one line width, round ends, drawn in the text colour.
const r = (n) => Math.round(n * 100) / 100;
const line = (x1, y1, x2, y2, extra = "") => `<path d="M${r(x1)} ${r(y1)}L${r(x2)} ${r(y2)}" ${extra}/>`;
const path = (d, extra = "") => `<path d="${d}" ${extra}/>`;
const solid = 'fill="currentColor" stroke="none"', dashed = 'stroke-dasharray="3 3.2" stroke-linecap="butt"';

// A bond from lower left to upper right; `at` runs along it, `off` across
const A = [4, 17.5], U = [0.832, -0.555], N = [0.555, 0.832], LONG = 19.2;
const at = (along, off = 0) => [A[0] + U[0] * along + N[0] * off, A[1] + U[1] * along + N[1] * off];
const bond = (off, extra = "", from = 0, to = LONG) => line(...at(from, off), ...at(to, off), extra);
const poly = (points, extra = "") => path("M" + points.map((p) => p.map(r).join(" ")).join("L") + "Z", extra);
const hashes = (width) => Array.from({ length: 7 }, (_, i) => { const a = 0.8 + i * (LONG - 1) / 6, w = width(a / LONG); return line(...at(a, -w), ...at(a, w), 'stroke-linecap="butt"'); }).join("");
const wave = (() => { let d = "M" + at(0).map(r).join(" "); for (let i = 0; i < 5; i++) { const s = LONG / 5; d += "Q" + at(s * (i + 0.5), i % 2 ? 4.4 : -4.4).map(r).join(" ") + " " + at(s * (i + 1)).map(r).join(" "); } return path(d); })();

const corners = (n, radius, turn = -90, cx = 12, cy = 12) => Array.from({ length: n }, (_, i) => { const t = (turn + i * 360 / n) * Math.PI / 180; return [cx + radius * Math.cos(t), cy + radius * Math.sin(t)]; });
const START = { 3: -90, 4: -135, 5: -90, 6: -90, 7: -90, 8: -112.5 };
const ring = (n, radius = 9, cy = 12) => poly(corners(n, radius, START[n], 12, cy));
const inner = (n, i, radius = 9, cy = 12, cut = 0.16) => {
  const c = corners(n, radius * 0.68, START[n], 12, cy), a = c[i % n], b = c[(i + 1) % n], f = (p, q, t) => p + (q - p) * t;
  return line(f(a[0], b[0], cut / 2), f(a[1], b[1], cut / 2), f(b[0], a[0], cut / 2), f(b[1], a[1], cut / 2));
};
const CHAIR = [[2.5, 9], [7.5, 15], [15, 12.5], [21.5, 15], [16.5, 9], [9, 11.5]];

const head = (x, y, extra = solid) => poly([[x, y], [x - 6, y - 3], [x - 4.6, y], [x - 6, y + 3]], extra);
const arrow = (shaft, tip = head(21, 12)) => shaft + tip;
const half = (y, dir) => { const x = dir > 0 ? 21 : 3; return line(3, y, 21, y) + line(x, y, x - dir * 5, y - dir * 3.6); };
const curved = path("M4 17C4.500 6 15 4.500 18.500 13");

const word = (text, size = 13, extra = "") => `<text x="12" y="${r(12 + size * 0.36)}" text-anchor="middle" font-size="${size}" fill="currentColor" stroke="none" ${extra}>${text}</text>`;
const ringed = (body) => '<circle cx="12" cy="12" r="7.5"/>' + body;
const plus = (x = 12, y = 12, s = 3.4) => line(x - s, y, x + s, y) + line(x, y - s, x, y + s);
const minus = (x = 12, y = 12, s = 3.4) => line(x - s, y, x + s, y);
const dot = (x, y, s = 2) => `<circle cx="${x}" cy="${y}" r="${s}" ${solid}/>`;
const lobe = (up, extra = "") => path(up ? "M12 12C7 7.500 8 2.500 12 2.500S17 7.500 12 12Z" : "M12 12C7 16.500 8 21.500 12 21.500S17 16.500 12 12Z", extra);
const petal = (turn, extra = "") => `<g transform="rotate(${turn} 12 12)">${path("M12 12C8.800 9 9.400 3.200 12 3.200S15.200 9 12 12Z", extra)}</g>`;
const PLATE = "M8 4.500H5v15h3M16 4.500h3v15h-3", ROUND = "M8.500 4.500Q3.500 12 8.500 19.500M15.500 4.500Q20.500 12 15.500 19.500",
  CURLY = "M9 4.500C5.500 4.500 7.500 11 4.500 12C7.500 13 5.500 19.500 9 19.500M15 4.500C18.500 4.500 16.500 11 19.500 12C16.500 13 18.500 19.500 15 19.500";
const side = (d, i) => path(d.split(/(?=M)/)[i]).replace("/>", `transform="translate(${i ? -4.5 : 4.5} 0)"/>`);
const box = (extra = "", rx = 0) => `<rect x="4" y="6" width="16" height="12" rx="${rx}" ${extra}/>`;
const oval = (extra = "") => `<ellipse cx="12" cy="12" rx="8.500" ry="6" ${extra}/>`;

export const ICONS = {
  select: path("M6 3.500 18.500 12.500l-5.700.9L16 19.600l-2.700 1.300-3.100-6.200L6 18.500z"),
  lasso: path("M7.600 16.200C4.800 15.200 3.200 13.200 3.200 10.800 3.200 7 7.200 4 12 4s8.800 3 8.800 6.800-4 6.800-8.800 6.800c-1 0-2-.1-2.900-.4") + '<circle cx="7.600" cy="17" r="1.900"/>' + path("M7.300 18.900c.1 1.300-.6 2.200-1.800 2.600"),
  erase: path("M9.500 19.500 4.200 14.200a1.500 1.500 0 0 1 0-2.100l7.900-7.900a1.500 1.500 0 0 1 2.100 0l5.600 5.600a1.500 1.500 0 0 1 0 2.100L12.200 19.500zM8 8.300l7.700 7.700M9.500 19.500H20"),
  tilt: poly(corners(6, 7.6, 0).map(([x, y]) => [x, 15.5 + (y - 12) * 0.62])) + path("M5 7.500C8 3.500 15.500 3 19 6.500M19.300 2.800V6.800H15.300"),
  b1: bond(0), b2: bond(-2) + bond(2), b3: bond(-3.4) + bond(0) + bond(3.4), b4: bond(-4.5) + bond(-1.5) + bond(1.5) + bond(4.5),
  wedge: poly([at(0), at(LONG, -3.2), at(LONG, 3.2)], solid), hash: hashes((t) => 0.6 + 2.9 * t),
  hollow: poly([at(0), at(LONG, -3.2), at(LONG, 3.2)]), wavy: wave, bold: bond(0, 'stroke-width="4.600" stroke-linecap="butt"'),
  hashed: hashes(() => 3), dashed: bond(0, dashed), hbond: bond(0, 'stroke-dasharray="0.1 3.750" stroke-width="2.200"'),
  dative: bond(0, "", 0, 16) + poly([at(LONG + 0.5), at(LONG - 5.5, -3), at(LONG - 4.2), at(LONG - 5.5, 3)], solid),
  partial1: bond(-2) + bond(2, dashed), partial2: bond(-2, dashed) + bond(2, dashed),
  bold2: bond(-2.4, 'stroke-width="3.600" stroke-linecap="butt"') + bond(2.6), cross: line(...at(0, -2.6), ...at(LONG, 2.6)) + line(...at(0, 2.6), ...at(LONG, -2.6)),

  benzene: ring(6) + inner(6, 0) + inner(6, 2) + inner(6, 4), ringo: ring(6) + '<circle cx="12" cy="12" r="4.600"/>',
  ring3: ring(3, 9, 13.5), ring4: ring(4, 10), ring5: ring(5, 9, 12.6), ring6: ring(6), ring7: ring(7), ring8: ring(8),
  cp: ring(5, 9, 12.6) + inner(5, 1, 9, 12.6) + inner(5, 3, 9, 12.6),
  chairA: poly(CHAIR), chairB: poly(CHAIR.map(([x, y]) => [24 - x, y])),
  haw5: path("M8 17.500 3.500 12.200 9.800 8M14.200 8 20.500 12.200 16 17.500") + path("M8 17.500H16", 'stroke-width="3.400" stroke-linecap="butt"') + word("O", 7.5, 'transform="translate(0 -5.200)"'),
  haw6: path("M7.500 17.500 2.800 13 7.500 8H13.300M17.600 9.200 21.200 13 16.500 17.500") + path("M7.500 17.500H16.500", 'stroke-width="3.400" stroke-linecap="butt"') + word("O", 7.5, 'transform="translate(3.700 -4.400)"'),
  chain: path("M2.500 14.500 7.200 9.500 12 14.500 16.800 9.500 21.500 14.500"), snake: path("M3 19.500 4.500 14 9.800 13.200 11 8 16.300 7.500 20.500 3.800"),

  text: path("M5 7V5h14v2M12 5v14M9.500 19h5"),
  forward: arrow(line(3, 12, 17, 12)), equilibrium: half(9.8, 1) + half(14.2, -1),
  unequal: half(9.8, 1) + line(7.5, 14.2, 16.5, 14.2) + line(7.5, 14.2, 11, 17), resonance: arrow(line(7, 12, 17, 12)) + poly([[3, 12], [9, 9], [7.6, 12], [9, 15]], solid),
  retro: path("M3 9.500H17.500M3 14.500H17.500M14.500 6 20.500 12 14.500 18"), nogo: arrow(line(3, 12, 17, 12)) + path("M7.500 8.500 13.500 15.500M13.500 8.500 7.500 15.500"),
  bent: path("M3.500 18H11.500L17 9.600") + poly([[20, 5], [14.6, 9], [17, 9.6], [19.2, 11.6]], solid), dipole: arrow(line(3, 12, 17, 12)) + line(6.5, 8.5, 6.5, 15.5),
  half: line(3, 12, 21, 12) + poly([[21, 12], [14.5, 8], [16, 12]], solid), curved: curved + poly([[19.6, 17.5], [15.2, 13.2], [18.6, 13.8], [21.4, 11.6]], solid),
  fishhook: curved + poly([[19.6, 17.5], [15.2, 13.2], [18.6, 13.8]], solid),
  arc: path("M4 16.500A8.500 8.500 0 0 1 19.500 13") + poly([[20.6, 18], [16.6, 13.2], [19.6, 13.9], [22.2, 12.2]], solid),
  abold: line(3, 12, 16, 12, 'stroke-width="3.600" stroke-linecap="butt"') + poly([[21.5, 12], [14.5, 7.5], [14.5, 16.5]], solid),
  adashed: arrow(line(3, 12, 16, 12, dashed)), ahollow: line(3, 12, 14.5, 12) + poly([[21, 12], [14.5, 8.5], [14.5, 15.5]]),
  angled: line(3, 12, 21, 12) + path("M15.500 7.500 21 12l-5.500 4.500"),
  block: poly([[3, 9.5], [13.5, 9.5], [13.5, 6], [21, 12], [13.5, 18], [13.5, 14.5], [3, 14.5]], solid), hblock: poly([[3, 9.5], [13.5, 9.5], [13.5, 6], [21, 12], [13.5, 18], [13.5, 14.5], [3, 14.5]]),
  chevron: poly([[3.5, 7], [15, 7], [20.5, 12], [15, 17], [3.5, 17], [9, 12]]),
  gradient: '<defs><linearGradient id="fade"><stop offset="0" stop-color="currentColor" stop-opacity=".1"/><stop offset="1" stop-color="currentColor"/></linearGradient></defs>' + poly([[3, 9.5], [13.5, 9.5], [13.5, 6], [21, 12], [13.5, 18], [13.5, 14.5], [3, 14.5]], 'fill="url(#fade)" stroke="none"'),

  cplus: ringed(plus()), cminus: ringed(minus()), plus: plus(12, 12, 5), minus: minus(12, 12, 5), radical: dot(12, 12, 2.6), diradical: dot(12, 7.5, 2.3) + dot(12, 16.5, 2.3),
  pair: dot(9, 12, 2.1) + dot(15, 12, 2.1), bar: line(12, 6, 12, 18, 'stroke-width="2.600"'), radcat: dot(7.5, 12, 2.3) + plus(15.5, 12, 3.6), radan: dot(7.5, 12, 2.3) + minus(15.5, 12, 3.6),
  hdot: word("H", 12, 'transform="translate(-2.500 0)"') + dot(18.5, 12, 2.1), hdash: word("H", 12, 'transform="translate(-3 0)"') + path("M15.500 9.500v5M18 9v6M20.500 8.500v7"),
  diamond: poly([[12, 6], [18, 12], [12, 18], [6, 12]], solid), star: word("*", 24, 'transform="translate(0 4)"'), attach: path("M12 3.500Q16.500 6.300 12 9.200T12 14.900T12 20.500"), bead: `<circle cx="12" cy="12" r="6.500" ${solid}/>`,
  dagger: word("†", 18), ddagger: word("‡", 18), dplus: word("δ+", 13), dminus: word("δ−", 13),

  os: '<circle cx="12" cy="12" r="6.500"/>', osigma: `<ellipse cx="12" cy="12" rx="9" ry="4.800"/>`, olobe: lobe(true, solid), op: lobe(true, 'fill="currentColor"') + lobe(false),
  osp3: path("M12 14C6.500 9.500 7.500 2.800 12 2.800S17.500 9.500 12 14Z", 'fill="currentColor"') + path("M12 14C9.500 16.500 10 20.500 12 20.500S14.500 16.500 12 14Z"),
  odxy: petal(45, 'fill="currentColor"') + petal(135) + petal(225, 'fill="currentColor"') + petal(315),
  odz2: lobe(true, 'fill="currentColor"') + lobe(false, 'fill="currentColor"') + '<ellipse cx="12" cy="12" rx="7.500" ry="2.300"/>',

  sq: path(PLATE), sql: side(PLATE, 0), sqr: side(PLATE, 1), par: path(ROUND), parl: side(ROUND, 0), parr: side(ROUND, 1), cur: path(CURLY), curl: side(CURLY, 0), curr: side(CURLY, 1),
  ts: `<g transform="translate(-2 1)">${path(PLATE)}</g>` + word("‡", 10, 'transform="translate(8.500 -6.500)"'),

  rect: box(), rectd: box(dashed), rectf: box(solid), rrect: box("", 3.5), rrectd: box(dashed, 3.5), rrectf: box(solid, 3.5), square: '<rect x="5.500" y="5.500" width="13" height="13"/>',
  oval: oval(), ovald: oval(dashed), ovalf: oval(solid), circle: '<circle cx="12" cy="12" r="7.500"/>', line: line(4.5, 18, 19.5, 6), garc: path("M4 17.500C4 2.500 20 2.500 20 17.500"),
  bezier: path("M4 5.500C16 3.500 8 20.500 20 18.500"), pen: path("M4 15C6 4 11 5 12 12S18 20 20 9") + dot(4, 15) + dot(12, 12) + dot(20, 9), points: path("M4.500 17C6 6 17 4 19.500 7") + '<rect x="2.500" y="15" width="4" height="4"/><rect x="17.500" y="5" width="4" height="4"/>' + path("M12 7.500 16 3.500"),

  table: path("M4 5.500h16v13H4zM4 9.800h16M4 14.200h16M9.300 5.500v13M14.700 5.500v13"), tlc: path("M7 3.500h10v17H7zM7 17h10M9.500 6.500h5") + dot(10, 12.5, 1.4) + dot(14, 10, 1.4),
  equipment: path("M10 3.500v6.200L5 17.800A1.800 1.800 0 0 0 6.500 20.500h11a1.800 1.800 0 0 0 1.500-2.700L14 9.700V3.500M8.500 3.500h7M7.500 15h9"), icons: '<circle cx="7.500" cy="7.500" r="3.500"/><rect x="13.500" y="13.500" width="7" height="7"/>' + path("M13.800 4.200l6.500 6.500M20.300 4.200l-6.500 6.500M7.500 13.500l4 7h-8z"),
  templates: path("M4.500 4.500h6v6h-6zM13.500 4.500h6v6h-6zM4.500 13.500h6v6h-6zM16.500 13.500v6M13.500 16.500h6"), cycle: path("M19.500 10A8 8 0 0 0 5.500 7.500M4.500 14a8 8 0 0 0 14 2.500M5.200 3.500v4.200h4.200M18.800 20.500v-4.200h-4.200"),
  parts: path("M5 6.500h.01M9 6.500h10.500M5 12h.01M9 12h10.500M5 17.500h.01M9 17.500h10.500"), layouts: path("M4 5h16v14H4zM4 12h9M13 5v14"),
  periodic: path("M3.500 5.500h4v13h-4zM16.500 9.500h4v9h-4zM7.500 12h9v6.500h-9M12 12v6.500"),

  fliph: path("M12 3.500v17", 'stroke-dasharray="2.200 2.600"') + path("M9 6.500v11H3.500zM15 6.500v11h5.500z"), flipv: path("M3.500 12h17", 'stroke-dasharray="2.200 2.600"') + path("M6.500 9h11V3.500zM6.500 15h11v5.500z"),
  ccw: path("M4.800 12.500a7.300 7.300 0 1 0 2.300-5.700M4.300 4.300v4.600h4.600"), cw: path("M19.200 12.500a7.300 7.300 0 1 1-2.300-5.700M19.700 4.300v4.600h-4.600"),
  alignl: path("M4.500 4v16M8 7h11M8 13.500h6.500"), alignc: path("M12 4v16M6.500 7.500h11M8.500 14h7"), alignr: path("M19.500 4v16M5 7h11M9.500 13.500H16"),
  alignt: path("M4 4.500h16M7.500 8v11M14 8v6.500"), alignm: path("M4 12h16M8 6.500v11M15 8.500v7"), alignb: path("M4 19.500h16M7.500 5v11M14 9.500V16"),
  disth: path("M4.500 5v14M19.500 5v14M9.500 9h5v6h-5z"), distv: path("M5 4.500h14M5 19.500h14M9 9.500v5h6v-5z"),
  group: path("M4 8V5.500A1.500 1.500 0 0 1 5.500 4H8M16 4h2.500A1.500 1.500 0 0 1 20 5.500V8M20 16v2.500a1.500 1.500 0 0 1-1.500 1.500H16M8 20H5.500A1.500 1.500 0 0 1 4 18.500V16M8.500 8.500h7v7h-7z"),
  scale: path("M4 11V20H13V11zM10 4h10v10M20 4l-6.500 6.500"),
  font: path("M3 18.500 8.200 5.500l5.200 13M4.800 14.200h6.800M20.500 12v6.500M20.500 15.200a2.900 3.300 0 1 1-5.800 0a2.900 3.300 0 1 1 5.800 0"), space: path("M12 3.500 19.500 7.800v8.400L12 20.500l-7.500-4.300V7.800zM4.500 7.800 12 12l7.500-4.200M12 12v8.500"),
  more: path("M6 12h.01M12 12h.01M18 12h.01", 'stroke-width="2.600"'), zoomin: plus(12, 12, 5.5), zoomout: minus(12, 12, 5.5), down: path("m7.500 10 4.500 4.500 4.500-4.500"), side: path("m10 7.500 4.500 4.500-4.500 4.500"), tick: path("M6 12.500l4 4 8-9"),
};
export const icon = (name, size = 20) => `<svg viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true">${ICONS[name] ?? word(name, name.length > 1 ? 14 : 15.5)}</svg>`;
