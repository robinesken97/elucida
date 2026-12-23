import { describe, expect, it } from 'vitest';
import { Busy, placeLabels, type Box } from './crosslabels';

const area: Box = [0, 0, 400, 300];
const overlap = (a: Box, b: Box) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];

describe('placeLabels', () => {
  it('writes above left of a lone peak', () => {
    const [box] = placeLabels([[200, 150]], [60], 12, new Busy(400, 300), area);
    expect(box).toEqual([132, 130, 192, 142]);
  });

  it('keeps labels apart, off the signals and inside', () => {
    const points: [number, number][] = [
      [200, 150],
      [206, 150],
      [212, 152],
      [3, 3],
      [396, 296],
    ];
    const busy = new Busy(400, 300);
    for (let x = 190; x < 225; x += 2) for (let y = 142; y < 160; y += 2) busy.add(x, y);
    const got = placeLabels(
      points,
      points.map(() => 60),
      12,
      busy,
      area,
    );
    const boxes = got.filter((b): b is Box => !!b);
    expect(boxes).toHaveLength(5);
    boxes.forEach((a, i) => {
      expect(busy.under(a)).toBe(false);
      expect(a[0] >= 0 && a[1] >= 0 && a[2] <= 400 && a[3] <= 300).toBe(true);
      boxes.slice(i + 1).forEach((b) => expect(overlap(a, b)).toBe(false));
    });
  });

  it('writes nothing where there is no room', () => {
    const busy = new Busy(400, 300);
    for (let x = 0; x < 400; x += 2) for (let y = 0; y < 300; y += 2) busy.add(x, y);
    expect(placeLabels([[200, 150]], [60], 12, busy, area)).toEqual([undefined]);
  });
});
