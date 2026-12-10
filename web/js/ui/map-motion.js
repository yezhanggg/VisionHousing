/**
 * Map motion: the state in focus, its light-up, and the class wave with its pulses.
 *
 * The state in focus (ui/map.js draws the layers; this file builds their data and moves them)
 *   - The state's outline is the outer edge of the county outlines the map already has (no new
 *     export): every county edge that only one county has is on the state's edge, so the edges
 *     seen once are joined into rings. Rings inside another ring (slivers between two counties)
 *     are dropped; islands stay.
 *   - A veil covers everything outside the state: one polygon, the world with the state's
 *     rings cut out as holes. It sits over the basemap's labels too, so the places around the
 *     state stay faintly legible. With no basemap it covers the plain background the same way.
 *     Two veils take turns, so a new state's veil fades in while the old one fades out.
 *   - A new state: the old state's counties stay as a still copy that fades out while the
 *     camera flies (MapLibre's own fly curve, padded for the panels) to the new state.
 *
 * The light-up (once per state, when it arrives): the outline draws on as a glowing stroke
 * (`line-progress` along each ring), then the counties fill in as a wave from the state's
 * middle outwards, each with a short flash of light, and settle to the normal look, ~1.25 s.
 *
 * The class wave (whenever the classes on the map change: a reform switched on or off, a year
 * of the Projection layer): each county that changes moves from the colour it showed to its new
 * class's colour, west to east. The counties that moved the most class steps pulse: a ring
 * grows and fades on their edge, stronger the more steps they moved. The steps are the
 * classes' own order (`CLASS_RANK`); a move into or out of a class with no figure (no reform
 * on, no data) is the map appearing, not a change, so it never pulses. The colours are the
 * engine's classes from the first frame on.
 *
 * Nothing here makes a number: the motion only moves the drawing. With reduced motion there is
 * no flight (the view jumps), no light-up, no wave and no pulse; the veil and the outline are
 * drawn at once.
 */
import { reducedMotion } from "./motion.js";

/* ------------------------------------------------------------------ geometry */

const ptKey = (p) => `${p[0]},${p[1]}`;

/** Twice the signed area of a ring (lon/lat as plane numbers; for sign and size only). */
function area2(ring) {
  let a = 0;
  for (let i = 0; i + 1 < ring.length; i += 1) a += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1];
  return a;
}

/** Whether point `p` is inside `ring` (even-odd rule). */
function inside(p, ring) {
  let yes = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi || 1e-12) + xi) yes = !yes;
  }
  return yes;
}

/**
 * A point inside a ring (a sliver, an island or a county): the middle of the first stretch
 * of a horizontal line through the ring's middle height that lies inside it.
 */
export function middleOf(ring) {
  let y0 = 90;
  let y1 = -90;
  for (const p of ring) {
    if (p[1] < y0) y0 = p[1];
    if (p[1] > y1) y1 = p[1];
  }
  const y = (y0 + y1) / 2 + (y1 - y0) * 1e-7;
  const xs = [];
  for (let i = 0; i + 1 < ring.length; i += 1) {
    const [ax, ay] = ring[i];
    const [bx, by] = ring[i + 1];
    if (ay > y !== by > y) xs.push(ax + ((y - ay) * (bx - ax)) / (by - ay));
  }
  xs.sort((a, b) => a - b);
  return xs.length >= 2 ? [(xs[0] + xs[1]) / 2, y] : ring[0];
}

/** Where segments ab and cd cross (strictly inside both), or null. */
function crossing(a, b, c, d) {
  const d1x = b[0] - a[0];
  const d1y = b[1] - a[1];
  const d2x = d[0] - c[0];
  const d2y = d[1] - c[1];
  const den = d1x * d2y - d1y * d2x;
  if (den === 0) return null;
  const t = ((c[0] - a[0]) * d2y - (c[1] - a[1]) * d2x) / den;
  const u = ((c[0] - a[0]) * d1y - (c[1] - a[1]) * d1x) / den;
  return t > 1e-12 && t < 1 - 1e-12 && u > 1e-12 && u < 1 - 1e-12 ? [a[0] + t * d1x, a[1] + t * d1y] : null;
}

/**
 * A ring with its small loops cut off. Where two county outlines do not quite meet on the
 * state's edge, the joined edge crosses itself in a tiny bow; a polygon hole that crosses itself
 * can be filled wrongly, so at each crossing the larger side is kept and the sliver dropped.
 */
function untangle(ring) {
  let r = ring;
  // Pairs before `from` were already checked: cutting a loop off only shortens two segments.
  let from = 0;
  for (let guard = 0; guard < 400; guard += 1) {
    const n = r.length - 1;
    let hit = null;
    for (let i = from; i < n - 2 && !hit; i += 1) {
      const a = r[i];
      const b = r[i + 1];
      const x0 = Math.min(a[0], b[0]);
      const x1 = Math.max(a[0], b[0]);
      const y0 = Math.min(a[1], b[1]);
      const y1 = Math.max(a[1], b[1]);
      for (let j = i + 2; j < n; j += 1) {
        if (i === 0 && j === n - 1) continue;
        const c = r[j];
        const d = r[j + 1];
        if ((c[0] < x0 && d[0] < x0) || (c[0] > x1 && d[0] > x1) || (c[1] < y0 && d[1] < y0) || (c[1] > y1 && d[1] > y1)) continue;
        const p = crossing(a, b, c, d);
        if (p) {
          hit = { i, j, p };
          break;
        }
      }
    }
    if (!hit) return r;
    const loop = [hit.p, ...r.slice(hit.i + 1, hit.j + 1), hit.p];
    const rest = [...r.slice(0, hit.i + 1), hit.p, ...r.slice(hit.j + 1)];
    const big = Math.abs(area2(loop)) > Math.abs(area2(rest));
    r = big ? loop : rest;
    from = big ? 0 : hit.i;
  }
  return r;
}

/** How close (degrees, about 150 m) the two ends of a thin spike are. */
const SPIKE_DEG = 0.0015;

/**
 * A ring with its thin spikes cut off: where two counties' outlines part a little before they
 * reach the state's edge, the joined edge runs up between them and back down, a needle into the
 * state. A stretch whose two ends are within `SPIKE_DEG` and that encloses almost no area for its
 * length is such a needle (or an inlet or spit too narrow to see at the state's scale): the ring
 * goes straight across it.
 */
function despike(ring, tol = SPIKE_DEG) {
  const n = ring.length - 1;
  if (n < 8) return ring;
  const out = [];
  for (let i = 0; i < n; ) {
    out.push(ring[i]);
    let to = 0;
    let per = 0;
    for (let j = i + 1; j < Math.min(n, i + 48); j += 1) {
      per += Math.hypot(ring[j][0] - ring[j - 1][0], ring[j][1] - ring[j - 1][1]);
      if (j < i + 2 || per < 4 * tol) continue;
      if (Math.hypot(ring[j][0] - ring[i][0], ring[j][1] - ring[i][1]) >= tol) continue;
      const a = Math.abs(area2([...ring.slice(i, j + 1), ring[i]])) / 2;
      if (a < per * tol * 0.25) to = j;
    }
    i = to || i + 1;
  }
  out.push(out[0]);
  return out.length >= 4 ? out : ring;
}

/** A ring's box [w, s, e, n]. */
const ringBox = (q) => q.reduce((b, [x, y]) => [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)], [180, 90, -180, -90]);

/** Whether a segment of ring `r` (small, box `a`) crosses a segment of ring `o`. */
function touches(r, a, o) {
  for (let j = 0; j + 1 < o.length; j += 1) {
    const c = o[j];
    const d = o[j + 1];
    if ((c[0] < a[0] && d[0] < a[0]) || (c[0] > a[2] && d[0] > a[2]) || (c[1] < a[1] && d[1] < a[1]) || (c[1] > a[3] && d[1] > a[3])) continue;
    for (let i = 0; i + 1 < r.length; i += 1) if (crossing(r[i], r[i + 1], c, d)) return true;
  }
  return false;
}

/** Each county polygon's outer ring and holes, as [outer, ...holes] lists. */
function polygonsOf(fc) {
  const out = [];
  for (const f of fc?.features || []) {
    const g = f.geometry;
    if (g?.type === "Polygon") out.push(g.coordinates);
    else if (g?.type === "MultiPolygon") out.push(...g.coordinates);
  }
  return out;
}

/** The area the county polygons cover (plane degrees, for comparing with the rings). */
function coverOf(polys) {
  let a = 0;
  for (const p of polys) a += Math.abs(area2(p[0])) - p.slice(1).reduce((t, h) => t + Math.abs(area2(h)), 0);
  return a / 2;
}

/**
 * The state's outer rings from its county outlines. When the outlines meet edge to edge (they
 * share their border points), the edges only one county has are the state's edge: they are
 * joined end to end (`edgeRings`). When some borders do not meet (the rings then miss part of
 * the counties' area), the outline is traced from a drawing of the counties instead
 * (`tracedRings`, within half a drawing pixel). Returns the rings, largest first.
 */
export function outerRings(fc) {
  const polys = polygonsOf(fc);
  const rings = edgeRings(fc);
  const cover = coverOf(polys);
  const got = rings.reduce((t, r) => t + Math.abs(area2(r)), 0) / 2;
  if (!cover || Math.abs(got - cover) / cover < 0.003) return rings;
  return tracedRings(polys) || rings;
}

/**
 * Points closer than this (degrees, about 10 m) are one point: two counties' corners on the
 * state's edge often differ by a few metres, and would otherwise leave a spike into the state.
 */
const SNAP_DEG = 1e-4;

/** A function that returns, for each point, the first point seen within `tol` of it (or itself). */
function snapper(tol) {
  const cells = new Map();
  return (p) => {
    const cx = Math.floor(p[0] / tol);
    const cy = Math.floor(p[1] / tol);
    for (let dx = -1; dx <= 1; dx += 1) {
      for (let dy = -1; dy <= 1; dy += 1) {
        for (const q of cells.get(`${cx + dx},${cy + dy}`) || []) {
          if (Math.abs(q[0] - p[0]) <= tol && Math.abs(q[1] - p[1]) <= tol) return q;
        }
      }
    }
    const k = `${cx},${cy}`;
    if (!cells.has(k)) cells.set(k, []);
    cells.get(k).push(p);
    return p;
  };
}

/**
 * A ring split where it passes through the same point twice: where two county outlines do not
 * quite meet, the joined edge runs out along one and back along the other, a thin loop hanging
 * off the ring. Each such loop becomes its own ring (and is dropped as a sliver if it lies
 * inside the state).
 */
function splitAtPinches(ring) {
  const out = [];
  const stack = [];
  const at = new Map();
  for (let i = 0; i < ring.length - 1; i += 1) {
    const k = ptKey(ring[i]);
    if (at.has(k)) {
      const from = at.get(k);
      const loop = stack.splice(from);
      for (const q of loop) at.delete(ptKey(q));
      if (loop.length >= 3) out.push([...loop, loop[0]]);
    }
    at.set(k, stack.length);
    stack.push(ring[i]);
  }
  if (stack.length >= 3) out.push([...stack, stack[0]]);
  return out;
}

/**
 * Where an edge meets more than one way on, the one that turns most to the right: walking the
 * state's edge with the state on the left, that keeps to the outside (a needle between two
 * counties is then walked up and back, and cut off by `despike`, instead of splitting the state
 * in two).
 */
function rightmost(edge, outs) {
  const dx = edge[1][0] - edge[0][0];
  const dy = edge[1][1] - edge[0][1];
  let best = outs[0][0];
  let low = Infinity;
  for (const [j, e] of outs) {
    const ex = e[1][0] - e[0][0];
    const ey = e[1][1] - e[0][1];
    const turn = Math.atan2(dx * ey - dy * ex, dx * ex + dy * ey);
    if (turn < low) {
      low = turn;
      best = j;
    }
  }
  return best;
}

/**
 * The edges only one county has, joined end to end (a ring closes where it started), split
 * where they touch themselves and with their small loops cut off; largest first, without
 * slivers inside or across another ring.
 */
function edgeRings(fc) {
  const seen = new Map();
  const edges = [];
  const snap = snapper(SNAP_DEG);
  for (const f of fc?.features || []) {
    const g = f.geometry;
    if (!g) continue;
    const polys = g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
    for (const poly of polys) {
      for (const raw of poly) {
        const ring = raw.map(snap);
        for (let i = 0; i + 1 < ring.length; i += 1) {
          const a = ring[i];
          const b = ring[i + 1];
          const ka = ptKey(a);
          const kb = ptKey(b);
          if (ka === kb) continue;
          const k = ka < kb ? `${ka}|${kb}` : `${kb}|${ka}`;
          seen.set(k, (seen.get(k) || 0) + 1);
          edges.push([a, b, ka, kb, k]);
        }
      }
    }
  }
  const keep = edges.filter((e) => seen.get(e[4]) === 1);
  const from = new Map();
  keep.forEach((e, i) => {
    if (!from.has(e[2])) from.set(e[2], []);
    from.get(e[2]).push(i);
  });
  const used = new Uint8Array(keep.length);
  const rings = [];
  for (let s = 0; s < keep.length; s += 1) {
    if (used[s]) continue;
    const ring = [keep[s][0]];
    const start = keep[s][2];
    let i = s;
    while (!used[i]) {
      used[i] = 1;
      ring.push(keep[i][1]);
      if (keep[i][3] === start) break;
      const outs = (from.get(keep[i][3]) || []).filter((j) => !used[j]);
      if (!outs.length) break;
      i = outs.length > 1 ? rightmost(keep[i], outs.map((j) => [j, keep[j]])) : outs[0];
    }
    if (ring.length >= 4 && ptKey(ring[0]) === ptKey(ring[ring.length - 1])) rings.push(ring);
  }
  // Largest first; a ring whose middle is inside a kept ring is a sliver between counties.
  // Needles first (their tip may be a point the ring passes twice), then the loops hanging off
  // a point passed twice.
  const sized = rings.map((r) => despike(r)).flatMap(splitAtPinches).map((r) => ({ r, a: Math.abs(area2(r)) })).filter((x) => x.a > 4e-6).sort((x, y) => y.a - x.a);
  const out = [];
  const boxes = [];
  for (const { r } of sized) {
    const m = middleOf(r);
    if (out.some((o, k) => m[0] >= boxes[k][0] && m[0] <= boxes[k][2] && m[1] >= boxes[k][1] && m[1] <= boxes[k][3] && inside(m, o))) continue;
    const clean = despike(untangle(r));
    const box = ringBox(clean);
    // A small ring across a kept ring's line is a sliver on the edge, not an island.
    if (out.some((o, k) => box[0] <= boxes[k][2] && boxes[k][0] <= box[2] && box[1] <= boxes[k][3] && boxes[k][1] <= box[3] && touches(clean, box, o))) continue;
    out.push(clean);
    boxes.push(box);
  }
  return out;
}

/** Web Mercator x, y (0-1) of a lon/lat, and back. */
const mercX = (lng) => (lng + 180) / 360;
const mercY = (lat) => (1 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / Math.PI) / 2;
const lngOf = (x) => x * 360 - 180;
const latOf = (y) => (360 / Math.PI) * Math.atan(Math.exp(Math.PI * (1 - 2 * y))) - 90;

/** The longest side of the drawing the outline is traced from, in pixels. */
const TRACE_PX = 1600;

/**
 * The outline traced from a drawing of the counties: every county is filled into a canvas (Web
 * Mercator, `TRACE_PX` on the long side), and the edge of the filled area is followed cell by
 * cell (marching squares) into closed rings, then thinned to the drawing's pixel. Rings inside
 * another ring (gaps between counties) are dropped. Null when the browser has no canvas.
 */
function tracedRings(polys) {
  let x0 = 1;
  let y0 = 1;
  let x1 = 0;
  let y1 = 0;
  for (const p of polys) {
    for (const [lng, lat] of p[0]) {
      const x = mercX(lng);
      const y = mercY(lat);
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
    }
  }
  if (!(x1 > x0 && y1 > y0) || typeof document === "undefined") return null;
  const k = TRACE_PX / Math.max(x1 - x0, y1 - y0);
  const W = Math.ceil((x1 - x0) * k) + 4;
  const H = Math.ceil((y1 - y0) * k) + 4;
  let g;
  try {
    const c = document.createElement("canvas");
    c.width = W;
    c.height = H;
    g = c.getContext("2d", { willReadFrequently: true });
  } catch {
    return null;
  }
  if (!g) return null;
  g.fillStyle = "#000";
  for (const p of polys) {
    g.beginPath();
    for (const ring of p) {
      ring.forEach(([lng, lat], i) => {
        const px = (mercX(lng) - x0) * k + 2;
        const py = (mercY(lat) - y0) * k + 2;
        if (i) g.lineTo(px, py);
        else g.moveTo(px, py);
      });
      g.closePath();
    }
    g.fill("evenodd");
  }
  const alpha = g.getImageData(0, 0, W, H).data;
  const on = (x, y) => x >= 0 && y >= 0 && x < W && y < H && alpha[(y * W + x) * 4 + 3] > 127;
  // Marching squares: each cell between four pixel centres adds the edge pieces that separate
  // inside from outside, from one edge middle to another; the pieces are then joined into rings.
  // Points are keyed on a doubled grid (edge middles fall on half pixels).
  const next = new Map();
  const add = (ax, ay, bx, by) => next.set(ay * (2 * W + 4) + ax, [bx, by]);
  for (let y = -1; y < H; y += 1) {
    for (let x = -1; x < W; x += 1) {
      const tl = on(x, y);
      const tr = on(x + 1, y);
      const br = on(x + 1, y + 1);
      const bl = on(x, y + 1);
      const code = (tl ? 8 : 0) | (tr ? 4 : 0) | (br ? 2 : 0) | (bl ? 1 : 0);
      if (code === 0 || code === 15) continue;
      // Edge middles on the doubled grid (+2 keeps them positive).
      const T = [2 * x + 3, 2 * y + 2];
      const R = [2 * x + 4, 2 * y + 3];
      const B = [2 * x + 3, 2 * y + 4];
      const L = [2 * x + 2, 2 * y + 3];
      // Inside kept on the left of each piece (screen y points down).
      const seg = {
        1: [[L, B]], 2: [[B, R]], 3: [[L, R]], 4: [[R, T]], 5: [[L, T], [R, B]], 6: [[B, T]], 7: [[L, T]],
        8: [[T, L]], 9: [[T, B]], 10: [[T, R], [B, L]], 11: [[T, R]], 12: [[R, L]], 13: [[R, B]], 14: [[B, L]],
      }[code];
      for (const [a, b] of seg) add(a[0], a[1], b[0], b[1]);
    }
  }
  const rings = [];
  const keyOf = (q) => q[1] * (2 * W + 4) + q[0];
  for (const startKey of next.keys()) {
    if (!next.has(startKey)) continue;
    const pts = [];
    let key = startKey;
    let q = [startKey % (2 * W + 4), Math.floor(startKey / (2 * W + 4))];
    while (next.has(key)) {
      pts.push(q);
      const to = next.get(key);
      next.delete(key);
      q = to;
      key = keyOf(q);
    }
    if (pts.length < 4) continue;
    pts.push(pts[0]);
    const ring = thin(pts, 1.2).map(([u, v]) => [lngOf((u / 2 - 2.5) / k + x0), latOf((v / 2 - 2.5) / k + y0)]);
    if (ring.length >= 4) rings.push(ring);
  }
  const sized = rings.map((r) => ({ r, a: Math.abs(area2(r)) })).sort((a, b) => b.a - a.a);
  const out = [];
  for (const { r } of sized) if (!out.some((o) => inside(middleOf(r), o))) out.push(despike(r));
  return out.length ? out : null;
}

/** A closed ring of grid points with the points that stay within `tol` of the line dropped. */
function thin(pts, tol) {
  const keep = new Uint8Array(pts.length);
  keep[0] = 1;
  keep[pts.length - 1] = 1;
  const stack = [[0, pts.length - 1]];
  // A closed ring: split it at its farthest point from the start first.
  let far = 0;
  let best = -1;
  for (let i = 1; i < pts.length - 1; i += 1) {
    const d = (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2;
    if (d > best) {
      best = d;
      far = i;
    }
  }
  if (far) {
    keep[far] = 1;
    stack.length = 0;
    stack.push([0, far], [far, pts.length - 1]);
  }
  while (stack.length) {
    const [a, b] = stack.pop();
    const [ax, ay] = pts[a];
    const [bx, by] = pts[b];
    const len = Math.hypot(bx - ax, by - ay) || 1;
    let at = -1;
    let most = tol;
    for (let i = a + 1; i < b; i += 1) {
      const d = Math.abs((bx - ax) * (ay - pts[i][1]) - (ax - pts[i][0]) * (by - ay)) / len;
      if (d > most) {
        most = d;
        at = i;
      }
    }
    if (at >= 0) {
      keep[at] = 1;
      stack.push([a, at], [at, b]);
    }
  }
  return pts.filter((_, i) => keep[i]);
}

/** The bounding box of rings, [[w, s], [e, n]]. */
function boxOf(rings) {
  let w = 180;
  let s = 90;
  let e = -180;
  let n = -90;
  for (const r of rings) {
    for (const [x, y] of r) {
      if (x < w) w = x;
      if (x > e) e = x;
      if (y < s) s = y;
      if (y > n) n = y;
    }
  }
  return w <= e ? [[w, s], [e, n]] : null;
}

const WORLD = [[-180, -85], [-180, 85], [180, 85], [180, -85], [-180, -85]];
const shapes = new WeakMap();
export const EMPTY_FC = { type: "FeatureCollection", features: [] };

/**
 * The state in focus, from its county outlines (kept per outlines object): `key` (the state),
 * `lines` (its rings as lines, for the drawn-on edge), `mask` (the world with the state cut
 * out, for the veil), `centre` and `box`. `mask` is null when no ring could be made (the map
 * then shows no veil rather than a wrong one).
 */
export function stateShape(outlines) {
  if (!outlines?.features?.length) return null;
  if (shapes.has(outlines)) return shapes.get(outlines);
  const rings = outerRings(outlines);
  const box = boxOf(rings);
  const holes = rings.map((r) => (area2(r) < 0 ? [...r].reverse() : r));
  const first = outlines.features.find((f) => f.properties?.geoid)?.properties?.geoid;
  const shape = {
    key: outlines.state || String(first || "").slice(0, 2),
    lines: {
      type: "FeatureCollection",
      features: rings.map((r, i) => ({ type: "Feature", id: i + 1, properties: { kind: "edge" }, geometry: { type: "LineString", coordinates: r } })),
    },
    mask: holes.length
      ? { type: "FeatureCollection", features: [{ type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [WORLD, ...holes] } }] }
      : null,
    box,
    centre: box ? [(box[0][0] + box[1][0]) / 2, (box[0][1] + box[1][1]) / 2] : null,
  };
  shapes.set(outlines, shape);
  return shape;
}

/* ------------------------------------------------------------------ camera */

/** How long the flight from the view now to a box takes: longer for a farther state, 1-1.8 s. */
export function flightMs(map, box) {
  try {
    const c = map.getCenter();
    const to = [(box[0][0] + box[1][0]) / 2, (box[0][1] + box[1][1]) / 2];
    const kx = Math.cos(((c.lat + to[1]) / 2) * (Math.PI / 180));
    const deg = Math.hypot((to[0] - c.lng) * kx, to[1] - c.lat);
    return Math.round(Math.min(1800, Math.max(1000, 950 + deg * 30)));
  } catch {
    return 1200;
  }
}

/**
 * A camera `dz` zoom levels out from `cam` that keeps the box's middle at the same point of the
 * padded area (so pushing in from it ends exactly on the fitted view). Web Mercator, 512 px tiles.
 */
export function pulledBack(cam, box, padding, dz) {
  const merc = ([lng, lat]) => [(lng + 180) / 360, (1 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / Math.PI) / 2];
  const unmerc = ([x, y]) => [x * 360 - 180, (360 / Math.PI) * Math.atan(Math.exp(Math.PI * (1 - 2 * y))) - 90];
  const p = typeof padding === "number" ? { top: padding, bottom: padding, left: padding, right: padding } : padding;
  const zoom = cam.zoom - dz;
  const world = 512 * 2 ** zoom;
  const a = merc(box[0]);
  const b = merc(box[1]);
  const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  // Where the padded area's middle is, from the screen's middle, in pixels.
  const off = [(p.left - p.right) / 2, (p.top - p.bottom) / 2];
  return { center: unmerc([mid[0] - off[0] / world, mid[1] - off[1] / world]), zoom };
}

/* ------------------------------------------------------------------ paint helpers */

/** `rgba()` of a colour token's hex value with alpha `a` (a token that is not hex is used as is). */
export function withAlpha(hex, a) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex).trim());
  if (!m) return hex;
  const n = parseInt(m[1], 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
}

const CLEAR = "rgba(0, 0, 0, 0)";

/**
 * A `line-gradient` that has drawn the ring up to `p` (0-1 of its length) in `colour`, with a
 * short soft end; `head` (optional) brightens the last stretch before the end (the glow's tip).
 */
export function drawnTo(p, colour, head = null) {
  if (p <= 0) return ["interpolate", ["linear"], ["line-progress"], 0, CLEAR, 1, CLEAR];
  if (p >= 1) return ["interpolate", ["linear"], ["line-progress"], 0, colour, 1, colour];
  const end = Math.min(0.9999, p + 0.02);
  const stops = [0, colour];
  if (head && p > 0.1) stops.push(p - 0.08, colour, p - 0.0001, head);
  else if (head) stops.push(p - 0.0001 > 0 ? p - 0.0001 : 0.00005, head);
  stops.push(end, CLEAR, 1, CLEAR);
  // Stops must rise strictly.
  const clean = [];
  let last = -1;
  for (let i = 0; i < stops.length; i += 2) {
    if (stops[i] > last) {
      clean.push(stops[i], stops[i + 1]);
      last = stops[i];
    }
  }
  return ["interpolate", ["linear"], ["line-progress"], ...clean];
}

/* ------------------------------------------------------------------ class order */

/**
 * The order of the map's classes, for the pulse: how many steps a county moved. Classes of one
 * measure share a scale (none or no data = 0); the diverging difference classes run -2 to 2.
 * A display rule only; it makes no number.
 */
export const CLASS_RANK = {
  none: 0,
  nodata: 0,
  not_measured: 0,
  no_base: 1,
  little: 1,
  some: 2,
  a_lot: 3,
  q1: 1,
  q2: 2,
  q3: 3,
  q4: 4,
  cov_thin: 1,
  cov_partial: 2,
  cov_good: 3,
  law_outside: 0,
  law_unresolved: 0,
  law_already_allowed: 1,
  law_changed_condition: 2,
  law_newly_allowed: 3,
  pd_b2: -2,
  pd_b1: -1,
  pd_tie: 0,
  pd_a1: 1,
  pd_a2: 2,
};

/** Classes that carry no figure: a move into or out of them is the map appearing, not a change. */
const NO_FIGURE = new Set(["none", "nodata", "not_measured", "law_outside", "law_unresolved"]);

/** Which scale a class is on: steps are only counted between classes of one scale. */
function scaleOf(cls) {
  if (/^q\d$/.test(cls)) return "q";
  if (cls.startsWith("cov_")) return "cov";
  if (cls.startsWith("law_")) return "law";
  if (cls.startsWith("pd_")) return "pd";
  return "change";
}

/**
 * How many class steps a county moved between two classes of one scale that both carry a
 * figure (0 when either has none, or when the map changed what it measures).
 */
export function stepsMoved(a, b) {
  if (!a || !b || NO_FIGURE.has(a) || NO_FIGURE.has(b) || scaleOf(a) !== scaleOf(b)) return 0;
  const x = CLASS_RANK[a];
  const y = CLASS_RANK[b];
  return x === undefined || y === undefined ? 0 : Math.abs(y - x);
}

/**
 * The class wave's changes for the counties whose class differs: `{id, from, to, x, steps,
 * pulse}`. The counties that moved the most class steps (one step or more) pulse: "the counties
 * that changed most" in the classes' own order. `x` is each county's 0-1 place west to east.
 */
export function changesOf(before, next, boxes) {
  const ids = Object.keys(next).filter((id) => before[id] !== next[id] && boxes[id]);
  if (!ids.length) return [];
  const xs = ids.map((id) => (boxes[id][0][0] + boxes[id][1][0]) / 2);
  const x0 = Math.min(...xs);
  const span = Math.max(...xs) - x0 || 1;
  const list = ids.map((id, i) => ({ id, from: before[id] || "nodata", to: next[id], x: (xs[i] - x0) / span, steps: stepsMoved(before[id], next[id]) }));
  const most = Math.max(0, ...list.map((c) => c.steps));
  for (const c of list) c.pulse = most >= 1 && c.steps === most;
  return list;
}

/* ------------------------------------------------------------------ the animator */

const outCubic = (u) => 1 - (1 - u) ** 3;
const inOutCubic = (u) => (u < 0.5 ? 4 * u * u * u : 1 - (-2 * u + 2) ** 3 / 2);
const clamp01 = (u) => Math.max(0, Math.min(1, u));

/** The light-up's timing (ms). */
export const LIGHT = { edge: 760, glowOut: 520, spread: 520, each: 520, first: 160, lit: 0.34 };
/** The class wave's timing (ms): a scenario change, and one year step of the Projection layer. */
export const WAVE = { spread: 520, each: 520, pulse: 700 };
export const WAVE_YEAR = { spread: 300, each: 420, pulse: 560 };
const K_FROM = 0.04;
/**
 * How strongly the still drawing shown before the first map (ui/map.js, `MapSilhouette`)
 * fills its counties. The first state's light-up starts from this level, so the map takes over
 * from the drawing without going darker or lighter.
 */
export const SIL_FILL = 0.16;

/**
 * The map's motion controller (one per map). `set(id, state)` writes county feature state;
 * `paint(layer, prop, value)` a paint property. Every job runs on one animation-frame loop and
 * ends at its final state; `stop()` ends them all there.
 */
export function motionFor(map) {
  const jobs = new Set();
  let raf = 0;
  const set = (id, state) => {
    try {
      map.setFeatureState({ source: "counties", id }, state);
    } catch {
      // The map is going away.
    }
  };
  const paint = (layer, prop, value) => {
    try {
      if (map.getLayer(layer)) map.setPaintProperty(layer, prop, value);
    } catch {
      // The map is going away.
    }
  };
  const tick = (now) => {
    raf = 0;
    for (const j of jobs) {
      const t = now - j.t0;
      const done = j.step(t) || t > j.ms;
      if (done) {
        jobs.delete(j);
        j.end();
      }
    }
    if (jobs.size) raf = requestAnimationFrame(tick);
  };
  const run = (job) => {
    job.t0 = performance.now();
    jobs.add(job);
    if (!raf) raf = requestAnimationFrame(tick);
    return job;
  };
  const cancel = (kind) => {
    for (const j of [...jobs]) {
      if (j.kind === kind) {
        jobs.delete(j);
        j.end();
      }
    }
  };
  return {
    set,
    paint,
    cancel,
    busy: (kind) => [...jobs].some((j) => j.kind === kind),
    stop() {
      for (const j of [...jobs]) j.end();
      jobs.clear();
      cancelAnimationFrame(raf);
      raf = 0;
    },

    /**
     * Move one paint value from `from` to `to` over `ms` (eased), after holding `from` for
     * `delay` ms; instant with reduced motion.
     */
    tween(layer, prop, from, to, ms, delay = 0) {
      const kind = `${layer}:${prop}`;
      cancel(kind);
      if (reducedMotion() || ms <= 0) {
        paint(layer, prop, to);
        return;
      }
      paint(layer, prop, from);
      run({ kind, ms: ms + delay, step: (t) => paint(layer, prop, from + (to - from) * outCubic(clamp01((t - delay) / ms))), end: () => paint(layer, prop, to) });
    },

    /**
     * Hold the counties unlit (faint, outline not drawn) until `lightUp` runs. `from` is the
     * fill level they are held at (0-1 of their full fill; the still drawing's level on the
     * first state).
     */
    unlit(ids, edge, from = K_FROM) {
      cancel("light");
      for (const id of ids) set(id, { k: from, lit: 0 });
      for (const l of edge.layers) paint(l, "line-gradient", drawnTo(0, edge.colours[l]));
    },

    /**
     * The light-up: the edge draws on (its glow fades after), then the counties fill in from
     * the middle outwards with a flash each. `dist` is each county's 0-1 distance from the
     * middle, `from` the level they start at (as given to `unlit`). With reduced motion
     * everything is in its final state at once.
     */
    lightUp(dist, edge, from = K_FROM) {
      cancel("light");
      const ids = Object.keys(dist);
      const finish = () => {
        for (const id of ids) set(id, { k: 1, lit: 0 });
        for (const l of edge.layers) paint(l, "line-gradient", drawnTo(1, edge.colours[l]));
        paint(edge.glow, "line-opacity", 0);
      };
      if (reducedMotion()) {
        finish();
        return;
      }
      paint(edge.glow, "line-opacity", 1);
      const ms = LIGHT.first + LIGHT.spread + LIGHT.each + 40;
      const total = Math.max(ms, LIGHT.edge + LIGHT.glowOut);
      let edgeDone = false;
      run({
        kind: "light",
        ms: total,
        step: (t) => {
          if (!edgeDone) {
            const p = inOutCubic(clamp01(t / LIGHT.edge));
            for (const l of edge.layers) paint(l, "line-gradient", drawnTo(p, edge.colours[l], l === edge.glow ? edge.head : null));
            edgeDone = p >= 1;
          } else {
            paint(edge.glow, "line-opacity", 1 - clamp01((t - LIGHT.edge) / LIGHT.glowOut));
          }
          for (const id of ids) {
            const u = clamp01((t - LIGHT.first - dist[id] * LIGHT.spread) / LIGHT.each);
            set(id, { k: from + (1 - from) * outCubic(u), lit: u > 0 && u < 1 ? LIGHT.lit * Math.sin(Math.PI * u) : 0 });
          }
          return false;
        },
        end: finish,
      });
    },

    /**
     * The class wave: each changed county moves from the class it showed (`from`) to its new
     * one, starting later the farther east it lies (`x`, 0-1); the counties marked `pulse` pulse
     * (stronger the more steps they moved). `timing` is WAVE or WAVE_YEAR (`changesOf`).
     */
    wave(changes, timing = WAVE) {
      // A wave still running: each county restarts from the class it was heading to.
      cancel("wave");
      const list = changes.filter((c) => c.from !== c.to);
      const finish = () => {
        for (const c of list) set(c.id, { p: 1, pcls: c.to, pulse: 0, pw: 0, flash: 0 });
      };
      if (!list.length) return;
      if (reducedMotion()) {
        finish();
        return;
      }
      for (const c of list) set(c.id, { p: 0, pcls: c.from, pulse: 0, pw: c.pulse ? Math.min(1, 0.45 + 0.25 * c.steps) : 0, flash: 0 });
      const ms = timing.spread + timing.each + timing.pulse + 40;
      run({
        kind: "wave",
        ms,
        step: (t) => {
          for (const c of list) {
            const t1 = t - c.x * timing.spread;
            const u = clamp01(t1 / timing.each);
            const state = { p: outCubic(u) };
            if (c.pulse) {
              const q = clamp01((t1 - timing.each * 0.45) / timing.pulse);
              state.pulse = q > 0 && q < 1 ? q : 0;
              state.flash = q > 0 && q < 1 ? 0.22 * Math.sin(Math.PI * q) : 0;
            }
            set(c.id, state);
          }
          return false;
        },
        end: finish,
      });
    },
  };
}
