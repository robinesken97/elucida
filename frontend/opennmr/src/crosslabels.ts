/** Where the shifts of cross peaks are written: beside their peak, clear of every
 *  signal, every other label and every pointer. The same rule as Elucida's SI
 *  figure (`core/nmr_place.cross_labels`), so both read alike. */

export type Box = [x0: number, y0: number, x1: number, y1: number];
type Point = [number, number];

const hits = (a: Box, b: Box) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];

/** The point of `box` nearest `p`: where the pointer leaves the label. */
export const anchorOf = (box: Box, p: Point): Point => [
  Math.min(Math.max(p[0], box[0]), box[2]),
  Math.min(Math.max(p[1], box[1]), box[3]),
];

/** Whether the line `a`-`b` crosses `box`, looked at in twelve places. */
function cuts(a: Point, b: Point, box: Box) {
  for (let k = 0; k < 12; k++) {
    const t = 0.04 + (0.92 * k) / 11;
    const [x, y] = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    if (x > box[0] && x < box[2] && y > box[1] && y < box[3]) return true;
  }
  return false;
}

/** The signals as cells of a coarse grid, from their contour lines in pixels. */
export class Busy {
  private readonly cells: Uint8Array;
  private readonly columns: number;
  private readonly rows: number;

  constructor(
    width: number,
    height: number,
    readonly size = 4,
  ) {
    this.columns = Math.max(1, Math.ceil(width / size));
    this.rows = Math.max(1, Math.ceil(height / size));
    this.cells = new Uint8Array(this.columns * this.rows);
  }

  add(x: number, y: number) {
    const [c, r] = [Math.floor(x / this.size), Math.floor(y / this.size)];
    if (c >= 0 && r >= 0 && c < this.columns && r < this.rows) this.cells[r * this.columns + c] = 1;
  }

  under(box: Box) {
    const [c0, r0] = [box[0], box[1]].map((v) => Math.max(0, Math.floor(v / this.size)));
    const c1 = Math.min(this.columns - 1, Math.floor(box[2] / this.size));
    const r1 = Math.min(this.rows - 1, Math.floor(box[3] / this.size));
    for (let r = r0; r <= r1; r++)
      for (let c = c0; c <= c1; c++) if (this.cells[r * this.columns + c]) return true;
    return false;
  }
}

/** Above left first, as MNova writes them (y runs down). */
const SIDES: Point[] = [
  [-1, -1],
  [1, -1],
  [-1, 1],
  [1, 1],
  [-1, 0],
  [1, 0],
  [0, -1],
  [0, 1],
];

/** A box for each of `points`, or none where there is no room: crowded ones first,
 *  each in the nearest free place around its peak. */
export function placeLabels(
  points: Point[],
  widths: number[],
  height: number,
  busy: Busy,
  area: Box,
  gap = 8,
  far = 9,
): (Box | undefined)[] {
  const crowd = points.map(
    (p, i) =>
      points.filter(
        (q) => Math.abs(p[0] - q[0]) < 2 * widths[i] && Math.abs(p[1] - q[1]) < 4 * height,
      ).length,
  );
  const order = points
    .map((_, i) => i)
    .sort((a, b) => crowd[b] - crowd[a] || points[a][0] - points[b][0]);
  const out: (Box | undefined)[] = points.map(() => undefined);
  const placed: Box[] = [];
  const lines: [Point, Point][] = [];
  for (const i of order) {
    const p = points[i];
    const w = widths[i];
    search: for (let ring = 1; ring <= far; ring++) {
      const d = gap * ring;
      for (const [sx, sy] of SIDES) {
        const beside = sx < 0 ? p[0] - d - w : p[0] + d;
        const x = sx === 0 ? Math.min(Math.max(p[0] - w / 2, area[0]), area[2] - w) : beside;
        const y = sy === 0 ? p[1] - height / 2 : sy > 0 ? p[1] + d : p[1] - d - height;
        const box: Box = [x, y, x + w, y + height];
        if (box[0] < area[0] || box[1] < area[1] || box[2] > area[2] || box[3] > area[3]) continue;
        const grown: Box = [box[0] - 2, box[1] - 2, box[2] + 2, box[3] + 2];
        if (placed.some((q) => hits(grown, q)) || busy.under(box)) continue;
        const tip = anchorOf(box, p);
        if (placed.some((q) => cuts(tip, p, q)) || lines.some(([a, b]) => cuts(a, b, box))) continue;
        out[i] = box;
        placed.push(box);
        lines.push([tip, p]);
        break search;
      }
    }
  }
  return out;
}
