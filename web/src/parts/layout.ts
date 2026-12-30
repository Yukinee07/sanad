import type { TreeData } from "../api";

export type Placed = { id: string; x: number; y: number };
export type Line = { key: string; from: string; to: string; d: string };
export type Layout = { width: number; height: number; at: Map<string, Placed>; lines: Line[] };

type Box = { id: string; layer: number; real: boolean; up: Box[]; down: Box[]; x: number };

/**
 * Draws a set of chains as one graph: a row for every step away from the
 * source, names ordered so that lines cross as little as possible, and each
 * name pulled towards the people it is connected to.
 */
export function layout(tree: TreeData, w: number, h: number, gapX: number, gapY: number): Layout {
  const boxes = new Map<string, Box>();
  const layers: Box[][] = [];
  const put = (id: string, layer: number, real: boolean) => {
    const b: Box = { id, layer, real, up: [], down: [], x: 0 };
    boxes.set(id, b);
    (layers[layer] ??= []).push(b);
    return b;
  };
  for (const n of tree.nodes) put(String(n.id), n.depth, true);
  for (let i = 0; i < layers.length; i++) layers[i] ??= [];

  const routes: { key: string; from: string; to: string; via: Box[] }[] = [];
  for (const e of tree.edges) {
    const a = boxes.get(String(e.from))!;
    const b = boxes.get(String(e.to))!;
    const via = [a];
    // a line that skips rows gets a place of its own in each row it passes
    for (let l = a.layer + 1; l < b.layer; l++) via.push(put(`${a.id}>${b.id}#${l}`, l, false));
    via.push(b);
    for (let i = 1; i < via.length; i++) {
      via[i - 1].down.push(via[i]);
      via[i].up.push(via[i - 1]);
    }
    routes.push({ key: `${a.id}>${b.id}`, from: a.id, to: b.id, via });
  }

  const rank = new Map<Box, number>();
  const note = () => layers.forEach((row) => row.forEach((b, i) => rank.set(b, i)));
  const mean = (bs: Box[], f: (b: Box) => number) => bs.reduce((s, b) => s + f(b), 0) / bs.length;
  note();
  for (let sweep = 0; sweep < 10; sweep++) {
    const down = sweep % 2 === 0;
    const order = down ? layers : [...layers].reverse();
    for (const row of order) {
      const score = new Map(row.map((b, i) => [b, (down ? b.up : b.down).length ? mean(down ? b.up : b.down, (o) => rank.get(o)!) : i]));
      row.sort((p, q) => score.get(p)! - score.get(q)!);
      row.forEach((b, i) => rank.set(b, i));
    }
  }

  const room = (a: Box, b: Box) => ((a.real ? w : 14) + (b.real ? w : 14)) / 2 + gapX;
  for (const row of layers) {
    let x = 0;
    row.forEach((b, i) => {
      if (i) x += room(row[i - 1], b);
      b.x = x;
    });
    const mid = x / 2;
    row.forEach((b) => (b.x -= mid));
  }
  const settle = (row: Box[], want: Map<Box, number>) => {
    // push right, push left, then take the middle: no overlaps and little drift
    const right: number[] = [];
    const left: number[] = [];
    row.forEach((b, i) => (right[i] = i ? Math.max(want.get(b)!, right[i - 1] + room(row[i - 1], b)) : want.get(b)!));
    for (let i = row.length - 1; i >= 0; i--)
      left[i] = i < row.length - 1 ? Math.min(want.get(row[i])!, left[i + 1] - room(row[i], row[i + 1])) : want.get(row[i])!;
    row.forEach((b, i) => (b.x = (right[i] + left[i]) / 2));
  };
  for (let pass = 0; pass < 24; pass++) {
    const down = pass % 2 === 0;
    for (const row of down ? layers : [...layers].reverse()) {
      settle(row, new Map(row.map((b) => [b, (down ? b.up : b.down).length ? mean(down ? b.up : b.down, (o) => o.x) : b.x])));
    }
  }

  const real = [...boxes.values()].filter((b) => b.real);
  const lo = Math.min(...[...boxes.values()].map((b) => b.x - (b.real ? w / 2 : 7)));
  const hi = Math.max(...[...boxes.values()].map((b) => b.x + (b.real ? w / 2 : 7)));
  const top = (b: Box) => b.layer * (h + gapY);
  const at = new Map(real.map((b) => [b.id, { id: b.id, x: b.x - lo - w / 2, y: top(b) }]));
  const lines = routes.map(({ key, from, to, via }) => {
    let d = "";
    for (let i = 1; i < via.length; i++) {
      const x1 = via[i - 1].x - lo;
      const y1 = top(via[i - 1]) + (via[i - 1].real ? h : h / 2);
      const x2 = via[i].x - lo;
      const y2 = top(via[i]) + (via[i].real ? 0 : h / 2);
      const m = (y2 - y1) * 0.5;
      d += `${i === 1 ? `M${x1.toFixed(1)} ${y1}` : ""}C${x1.toFixed(1)} ${(y1 + m).toFixed(1)} ${x2.toFixed(1)} ${(y2 - m).toFixed(1)} ${x2.toFixed(1)} ${y2}`;
    }
    return { key, from, to, d };
  });
  return { width: Math.ceil(hi - lo), height: layers.length * (h + gapY) - gapY, at, lines };
}

/** Everyone on a route that passes through one person. */
export function through(tree: TreeData, id: string): Set<string> {
  const up = new Map<string, string[]>();
  const down = new Map<string, string[]>();
  for (const e of tree.edges) {
    const [a, b] = [String(e.from), String(e.to)];
    (down.get(a) ?? down.set(a, []).get(a)!).push(b);
    (up.get(b) ?? up.set(b, []).get(b)!).push(a);
  }
  const seen = new Set([id]);
  for (const map of [up, down]) {
    const todo = [id];
    while (todo.length) for (const n of map.get(todo.pop()!) ?? []) if (!seen.has(n)) (seen.add(n), todo.push(n));
  }
  return seen;
}
