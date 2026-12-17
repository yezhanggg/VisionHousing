/**
 * One county's census tract outlines, as saved by scripts/gen_tract_outlines.py
 * (`web/public/data/tract-outlines/<ST>/<county>.json`, format "tract-outlines/1"), turned
 * back into GeoJSON for the map (ui/tract-layer.js).
 *
 * The file keeps each shared border once, as an "arc": `arcs.n[i]` is the number of points in
 * arc i and `arcs.xy` their x, y pairs, each the change from the point before it (the first
 * from 0, 0), in 1 / `scale` degrees. A tract is a list of polygons, a polygon a list of rings
 * (the outer ring first, then its holes), a ring a list of arc numbers: `i` is arc i as saved,
 * `~i` (that is -i - 1) arc i walked backwards. The arcs of a ring join end to start, so the
 * first point of every arc after the first is dropped. `tracts.homes` (when there) gives each
 * tract's homes today, homes per square km and class, as the script worked them out; they go on
 * each feature as `units`, `per_km2` and `hcls`. `decode` in the script is the twin of
 * this function, and a test checks the two agree. Nothing here makes a number the screens show.
 *
 * Pure: no imports and no browser globals, so Node can run it in the tests.
 */

/** A "tract-outlines/1" county file as a GeoJSON FeatureCollection ({geoid, name} on each tract). */
export function decodeOutlines(doc) {
  if (!doc || doc.format !== "tract-outlines/1") throw new Error("not a tract outline file");
  const scale = doc.scale;
  const xy = doc.arcs.xy;
  const arcs = [];
  let x = 0;
  let y = 0;
  let k = 0;
  for (const n of doc.arcs.n) {
    const pts = new Array(n);
    for (let i = 0; i < n; i += 1) {
      x += xy[k];
      y += xy[k + 1];
      k += 2;
      pts[i] = [x / scale, y / scale];
    }
    arcs.push(pts);
  }
  const ring = (refs) => {
    const out = [];
    refs.forEach((r, j) => {
      const arc = r >= 0 ? arcs[r] : arcs[~r].slice().reverse();
      for (let i = j ? 1 : 0; i < arc.length; i += 1) out.push(arc[i]);
    });
    const [a, b] = [out[0], out[out.length - 1]];
    if (a && (a[0] !== b[0] || a[1] !== b[1])) out.push(a);
    return out;
  };
  const t = doc.tracts;
  return {
    type: "FeatureCollection",
    homes: doc.homes || null,
    features: t.geoid.map((geoid, i) => ({
      type: "Feature",
      properties: {
        geoid: String(geoid),
        name: t.name[i] || "",
        // Homes today (the script's own values; null where the survey has none).
        units: t.homes?.units?.[i] ?? null,
        per_km2: t.homes?.per_km2?.[i] ?? null,
        hcls: t.homes?.class?.[i] ?? null,
      },
      geometry: { type: "MultiPolygon", coordinates: t.shape[i].map((poly) => poly.map(ring)) },
    })),
  };
}
