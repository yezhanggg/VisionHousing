/**
 * Runs the map motion's pure parts (web/js/ui/map-motion.js) in Node, for tests/test_map_motion.py.
 *
 * Input (stdin, JSON): a list of jobs, each {"op", ...}:
 *   {"op": "rings", "fc": a county FeatureCollection} -> the state's outline rings with, for
 *     each, its point count, its area (plane degrees), whether it is closed and how many times
 *     it crosses itself; and the area the counties cover. (Node has no canvas, so this is the
 *     edge-joined outline the browser uses whenever the counties meet edge to edge.)
 *   {"op": "steps", "pairs": [[a, b], ...]} -> stepsMoved(a, b) for each pair.
 *   {"op": "changes", "before", "next", "boxes"} -> changesOf(before, next, boxes).
 *   {"op": "drawn", "ps": [...]} -> for each p, whether drawnTo(p)'s stops rise strictly.
 *   {"op": "pulled", "cam", "box", "padding", "dz"} -> pulledBack(...).
 *   {"op": "lit", "from"} -> on a stand-in map (motion on), each county's fill level `k` after
 *     unlit(ids, edge, from), on the light-up's first frame, and when it has ended; `from` null
 *     uses the default. Also SIL_FILL.
 * Output (stdout, JSON): one result per job.
 */
import { changesOf, drawnTo, LIGHT, motionFor, outerRings, pulledBack, SIL_FILL, stepsMoved } from "../../web/js/ui/map-motion.js";

/** The light-up on a stand-in map: frames are run by hand at the times given. */
function lit(from) {
  globalThis.window = { matchMedia: () => ({ matches: false }) };
  let frame = null;
  globalThis.requestAnimationFrame = (f) => {
    frame = f;
    return 1;
  };
  globalThis.cancelAnimationFrame = () => {};
  const k = {};
  const map = {
    setFeatureState: ({ id }, s) => {
      if ("k" in s) k[id] = s.k;
    },
    getLayer: () => true,
    setPaintProperty: () => {},
  };
  const edge = { layers: ["edge"], glow: "edge", colours: { edge: "rgba(1, 2, 3, 1)" }, head: "rgba(4, 5, 6, 1)" };
  const m = motionFor(map);
  const f = from ?? undefined;
  m.unlit(["a", "b"], edge, f);
  const unlit = { ...k };
  const t0 = performance.now();
  m.lightUp({ a: 0, b: 1 }, edge, f);
  frame(t0 + 1);
  const first = { ...k };
  frame(t0 + 10 * (LIGHT.first + LIGHT.spread + LIGHT.each + LIGHT.edge + LIGHT.glowOut));
  return { unlit, first, end: { ...k }, sil: SIL_FILL };
}

const area2 = (r) => {
  let a = 0;
  for (let i = 0; i + 1 < r.length; i += 1) a += r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1];
  return a;
};

function crosses(r) {
  const side = (p, q, s) => Math.sign((q[0] - p[0]) * (s[1] - p[1]) - (q[1] - p[1]) * (s[0] - p[0]));
  const hit = (a, b, c, d) => side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
  let n = 0;
  for (let i = 0; i + 1 < r.length; i += 1) {
    for (let j = i + 2; j + 1 < r.length; j += 1) {
      if (i === 0 && j + 2 === r.length) continue;
      if (hit(r[i], r[i + 1], r[j], r[j + 1])) n += 1;
    }
  }
  return n;
}

function cover(fc) {
  let a = 0;
  for (const f of fc.features || []) {
    const g = f.geometry;
    const polys = g?.type === "Polygon" ? [g.coordinates] : g?.type === "MultiPolygon" ? g.coordinates : [];
    for (const p of polys) a += Math.abs(area2(p[0])) - p.slice(1).reduce((t, h) => t + Math.abs(area2(h)), 0);
  }
  return a / 2;
}

const run = {
  rings: ({ fc }) => ({
    cover: cover(fc),
    rings: outerRings(fc).map((r) => ({
      points: r.length,
      area: Math.abs(area2(r)) / 2,
      closed: r[0][0] === r[r.length - 1][0] && r[0][1] === r[r.length - 1][1],
      crossings: crosses(r),
      coords: r,
    })),
  }),
  steps: ({ pairs }) => pairs.map(([a, b]) => stepsMoved(a, b)),
  changes: ({ before, next, boxes }) => changesOf(before, next, boxes),
  drawn: ({ ps }) => ps.map((p) => {
    const e = drawnTo(p, "rgba(1, 2, 3, 1)", "rgba(4, 5, 6, 1)");
    const stops = e.slice(3).filter((_, i) => i % 2 === 0);
    return stops.every((s, i) => i === 0 || s > stops[i - 1]) && stops[0] === 0 && stops[stops.length - 1] === 1;
  }),
  pulled: ({ cam, box, padding, dz }) => pulledBack(cam, box, padding, dz),
  lit: ({ from }) => lit(from),
};

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const jobs = JSON.parse(Buffer.concat(chunks).toString("utf8"));
process.stdout.write(JSON.stringify(jobs.map((j) => run[j.op](j))));
