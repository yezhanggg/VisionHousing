/**
 * A picked county's census tracts on the 2D map: real outlines inside the county, filled by
 * the tract classes of the scenario in view, with a small key in the legend column.
 *
 * What is drawn
 *   - The outlines are the county's file from scripts/gen_tract_outlines.py
 *     (`data/tract-outlines/<ST>/<county>.json`, lib/tract-outlines.js), read through
 *     lib/api.js `tractOutlines` from the saved files in both builds, only when the county is
 *     picked: nothing is loaded for tracts on the first view.
 *   - Each tract is filled by its class in the scenario's statewide tract file (lib/api.js
 *     `api.stateTracts`, the same reply and the same classes as the 3D tract columns,
 *     ui/columns.js): "no added homes", then four fixed classes of homes added (the Assumption
 *     Ledger's breaks). The colours are the map's own palette (`TRACT_COLOURS`, from
 *     `MAP_COLOURS` in ui/map.js), the same tokens the 3D tract columns use.
 *   - No reform on: the baseline is projected by county only (`baseline.tract_split` false),
 *     so each tract is shaded by the homes it has today per square km, a background fact from
 *     the Census survey that the outline file carries (scripts/gen_tract_outlines.py: its
 *     values and five fixed classes; no class where the survey has none, grey). The key reads
 *     "Homes today (Census survey)". It never enters an estimate.
 *   - A reform that works by county alone (fees, parking) has no tract values: its tracts are
 *     outlined over the county with no fill, and the key says so (`county_only`).
 *   - The layers sit under the picked county's own outline, so it still frames them. Closing
 *     the county, another state, the 3D view, the district layer, a dial level, a funnel stage
 *     or "What this law changes" (`off`) and the sunny-yard layer take the tracts away.
 *
 * Pointing at a tract shows it in the map's one hover card (ui/hover-ring.js reads
 * `tractHover`): its name, its middle value and its likely range. A tract has no panel of its
 * own: a press on it lands on its county, which stays open.
 *
 * No number is made here: classes, values and words come from the API reply (values written
 * with `plain`); the outlines only draw.
 */
import { signal } from "@preact/signals";
import { useEffect, useMemo, useRef } from "preact/hooks";
import { api, tractOutlines } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { plain } from "../lib/format.js";
import { decodeOutlines } from "../lib/tract-outlines.js";
import { html } from "../lib/html.js";
import { LIGHT_FILLS, token, TRACT_COLOURS } from "./map.js";
import { contextLayer, dialView, districtView, mainMap, view3d } from "./map-state.js";
import "../../css/tract-layer.css";

/** The tract classes with homes added, low to high (the hover card's ring). */
const STEPS = ["few", "some", "many", "most"];
const SRC = "tract-outlines";
const EMPTY = { type: "FeatureCollection", features: [] };

/** The tract under the pointer, {id, face}, for the map's hover card; null when none. */
export const tractHover = signal(null);
/** What the tract key shows while a county's tracts are drawn; null when none are. */
export const tractKey = signal(null);

/** The key `useJson` gives a scenario's tract reply (the shell's 3D columns use the same). */
export const tractsKey = (sc) => `tracts:${sc.state}:${JSON.stringify(sc.reforms)}:${JSON.stringify(sc.overrides || {})}`;

/** A short label per class from the reply's breaks ("0", "<1", "1–5", "5–25", "25+"). */
function shortLabels(classes, breaks) {
  const ids = classes.map((c) => c.id);
  if (breaks.length !== 3 || ids.join() !== ["none", ...STEPS].join()) return Object.fromEntries(classes.map((c) => [c.id, c.label]));
  const [a, b, c] = breaks.map((v) => plain(v));
  return { none: "0", few: `<${a}`, some: `${a}–${b}`, many: `${b}–${c}`, most: `${c}+` };
}

/**
 * What one county's tracts show in the scenario's reply: {split, by, rows, note, title}.
 * `by` maps a tract to {cls, p10, p50, p90} (the reply's own values); `split` is false when
 * the reply has no tract values.
 */
export function tractView(reply, county, failed = false, shapes = null) {
  const only = Object.values(reply?.county_only || {}).map((r) => r.title).filter(Boolean);
  const added = reply?.added;
  // No reform on: the baseline has no tract values, so the tracts show the homes they have
  // today per square km (the outline file's own values and classes).
  if (reply && !failed && !added && !reply.reforms?.length && shapes?.homes?.breaks) return homesView(shapes);
  if (!reply || failed || !added || !Array.isArray(reply.geoids)) {
    const said = failed || !reply
      ? "no tract values here"
      : reply.reforms?.length
        ? `${only.join(", ") || "these reforms"}: by county`
        : "current law is by county";
    return { split: false, by: new Map(), rows: [{ id: "outline", short: said, label: reply?.baseline?.note || said }], note: "", title: said };
  }
  const classes = reply.classes || [];
  const ids = classes.map((c) => c.id);
  const short = shortLabels(classes, reply.breaks || []);
  const by = new Map();
  reply.geoids.forEach((g, i) => {
    if (!String(g).startsWith(county)) return;
    const p50 = added.p50?.[i];
    by.set(String(g), Number.isFinite(p50) ? { cls: ids[reply.class?.[i]] || "nodata", p10: added.p10?.[i], p50, p90: added.p90?.[i] } : { cls: "nodata" });
  });
  const rows = classes.filter((c) => TRACT_COLOURS[c.id]).map((c) => ({ id: c.id, short: short[c.id] || c.label, label: c.label }));
  return { split: true, by, rows, note: only.length ? `${only.join(", ")}: by county, not in these colours` : "", title: reply.measure || "" };
}

/** The "homes today" view of a county's tracts (no reform on), from its outline file. */
export function homesView(shapes) {
  const br = shapes.homes.breaks.map((v) => plain(v));
  const words = [`<${br[0]}`, `${br[0]}–${br[1]}`, `${br[1]}–${br[2]}`, `${br[2]}–${br[3]}`, `${br[3]}+`];
  const by = new Map();
  for (const f of shapes.features) {
    const p = f.properties;
    by.set(p.geoid, Number.isInteger(p.hcls) ? { cls: `h${p.hcls}`, per_km2: p.per_km2, units: p.units } : { cls: "nodata" });
  }
  const rows = words.map((w, i) => ({ id: `h${i}`, short: w, label: `${w} homes per square km` }));
  if ([...by.values()].some((v) => v.cls === "nodata")) rows.push({ id: "nodata", short: "no value", label: "no survey value" });
  return { split: true, homes: true, by, rows, note: "", title: "Homes today (Census survey): homes per square km, 2020–2024", name: "Homes per km² today (Census survey)" };
}

/** The hover card's face for one tract (see ui/hover-ring.js `RingCard`). */
export function tractFace(f, view, countyName) {
  const name = f.name || `Tract ${f.geoid}`;
  if (!view.split) {
    return { name, sub: countyName, big: "—", line: view.title, lineId: "tract-hover-line", ring: { kind: "empty", zones: [{ t0: 0, t1: 1, colour: "--no-data" }] }, said: "" };
  }
  const v = view.by.get(f.geoid);
  if (view.homes) {
    const ok = v && v.cls !== "nodata";
    const at = ok ? Number(v.cls.slice(1)) : -1;
    const ring = at < 0
      ? { kind: "empty", zones: [{ t0: 0, t1: 1, colour: "--no-data" }] }
      : { kind: "steps", zones: [0, 1, 2, 3, 4].map((i) => ({ t0: i / 5, t1: (i + 1) / 5, colour: TRACT_COLOURS[`h${i}`], fill: i <= at ? 1 : 0 })) };
    const line = ok ? `homes per square km (${Number(v.units).toLocaleString("en-US")} homes today)` : "no survey value";
    return { name, sub: countyName, big: ok ? plain(v.per_km2) : "—", line, lineId: "tract-hover-line", ring, said: "" };
  }
  const at = STEPS.indexOf(v?.cls);
  const ring = at < 0
    ? { kind: "empty", zones: [{ t0: 0, t1: 1, colour: TRACT_COLOURS[v?.cls] || "--no-data" }] }
    : { kind: "steps", zones: STEPS.map((id, i) => ({ t0: i / STEPS.length, t1: (i + 1) / STEPS.length, colour: TRACT_COLOURS[id], fill: i <= at ? 1 : 0 })) };
  const ok = v && Number.isFinite(v.p50);
  const line = !ok ? "no value for this tract" : v.p50 > 0 ? `homes added, likely ${plain(v.p10)}–${plain(v.p90)}` : "no added homes";
  return { name, sub: countyName, big: ok ? plain(v.p50) : "—", line, lineId: "tract-hover-line", ring, said: "" };
}

/** The tract fill: a class colour, or none where the scenario has no tract values. */
function fillColour() {
  const pairs = Object.entries(TRACT_COLOURS).flatMap(([id, t]) => [id, token(t)]);
  return ["match", ["get", "cls"], ...pairs, "rgba(0,0,0,0)"];
}

/**
 * The tracts of the picked county on the main map (mounted once by ui/shell.js). `sc` is the
 * map's scenario, `picked` the county ("" for none), `map` the map reply (the county's name),
 * `off` true while another layer has the map (a funnel stage, "What this law changes").
 */
export function TractLayer({ sc, picked, map: reply = null, off = false }) {
  const map = mainMap.value;
  const hidden = off || view3d.value || districtView.value.on || Boolean(dialView.value) || contextLayer.value.on;
  const want = Boolean(map && picked && !hidden);
  const outlines = useJson(want ? `tract-outlines:${sc.state}:${picked}` : "", async () => {
    const doc = await tractOutlines(sc.state, picked);
    return doc ? decodeOutlines(doc) : null;
  });
  const shapes = want ? outlines.data : null;
  // No reform on: the outline file's homes today are the colours, so no tract reply is needed.
  const anyReform = (sc.reforms?.length || 0) > 0;
  const values = useJson(shapes && anyReform ? tractsKey(sc) : "", () => api.stateTracts(sc.state, sc.reforms, sc.overrides));
  const view = useMemo(
    () => (!shapes ? null : !anyReform && shapes.homes?.breaks ? homesView(shapes) : tractView(values.data, picked, Boolean(values.error), shapes)),
    [shapes, values.data, values.error, picked, anyReform],
  );
  const countyName = (reply?.counties || []).find((c) => c.fips === picked)?.name || "";
  const now = useRef({});
  now.current = { view, countyName };

  // The source and layers, once per map, under the picked county's outline; the pointer.
  useEffect(() => {
    if (!map) return undefined;
    try {
      if (!map.getSource(SRC)) map.addSource(SRC, { type: "geojson", data: EMPTY, promoteId: "geoid" });
      const before = map.getLayer("picked-glow") ? "picked-glow" : undefined;
      const split = ["boolean", ["get", "split"], false];
      if (!map.getLayer("tract-fill")) {
        map.addLayer({ id: "tract-fill", type: "fill", source: SRC, paint: { "fill-color": fillColour(), "fill-opacity": 0.92 } }, before);
      }
      if (!map.getLayer("tract-line")) {
        map.addLayer({
          id: "tract-line",
          type: "line",
          source: SRC,
          paint: {
            "line-color": ["case", split, token("--surface"), token("--text-muted")],
            "line-width": ["case", split, 0.6, 0.8],
            "line-opacity": ["case", split, 0.95, 0.6],
          },
        }, before);
      }
      if (!map.getLayer("tract-hover")) {
        map.addLayer({
          id: "tract-hover",
          type: "line",
          source: SRC,
          paint: { "line-color": token("--accent"), "line-width": 2.5, "line-opacity": ["case", ["boolean", ["feature-state", "hover"], false], 1, 0] },
        }, before);
      }
    } catch {
      return undefined; // The map is going away.
    }
    let hot = "";
    const mark = (id, on) => {
      try {
        if (id) map.setFeatureState({ source: SRC, id }, { hover: on });
      } catch {
        // Gone.
      }
    };
    const move = (e) => {
      const f = e.features?.[0]?.properties;
      const { view: v, countyName: name } = now.current;
      if (!f || !v) return;
      const id = String(f.geoid);
      if (id !== hot) {
        mark(hot, false);
        mark(id, true);
        hot = id;
      }
      if (tractHover.peek()?.id !== id) tractHover.value = { id, face: tractFace({ geoid: id, name: f.name }, v, name) };
    };
    const out = () => {
      mark(hot, false);
      hot = "";
      tractHover.value = null;
    };
    map.on("mousemove", "tract-fill", move);
    map.on("mouseleave", "tract-fill", out);
    return () => {
      try {
        map.off("mousemove", "tract-fill", move);
        map.off("mouseleave", "tract-fill", out);
      } catch {
        // Gone.
      }
    };
  }, [map]);

  // The county's tracts with their classes (set once per county and scenario), and the key.
  useEffect(() => {
    if (!map) return;
    const show = want && shapes && view;
    const features = show
      ? shapes.features.map((f) => {
          const cls = view.split ? view.by.get(f.properties.geoid)?.cls || "nodata" : "outline";
          return { ...f, properties: { ...f.properties, cls, split: view.split } };
        })
      : [];
    try {
      map.getSource(SRC)?.setData(features.length ? { type: "FeatureCollection", features } : EMPTY);
    } catch {
      // Gone.
    }
    tractHover.value = null;
    if (!features.length) {
      tractKey.value = null;
      return;
    }
    const counts = {};
    for (const f of features) counts[f.properties.cls] = (counts[f.properties.cls] || 0) + 1;
    tractKey.value = { county: picked, count: features.length, counts, ...view, by: undefined };
  }, [map, want, shapes, view]);

  useEffect(() => () => {
    tractKey.value = null;
    tractHover.value = null;
    try {
      mainMap.peek()?.getSource(SRC)?.setData(EMPTY);
    } catch {
      // Gone.
    }
  }, []);
  return null;
}

/** The tract key, at the top of the legend column while a county's tracts are drawn. */
export function TractKey() {
  const k = tractKey.value;
  if (!k) return null;
  return html`<div class="tract-key" data-testid="tract-key" data-county=${k.county} data-tracts=${k.count}
      data-classes=${JSON.stringify(k.counts)} data-split=${k.split ? "yes" : "no"} title=${k.title}>
    <span class="tk-name">${k.name || "Tracts"}</span>
    <span class="tk-rows">
      ${k.rows.map((r) => {
        const colour = TRACT_COLOURS[r.id];
        const light = LIGHT_FILLS.has(colour);
        return html`<span class="tk-item" key=${r.id} data-class=${r.id} title=${r.label}>
          <i class=${`tk-swatch ${colour ? "" : "is-outline"} ${light ? "is-light" : ""}`} style=${colour ? `background: var(${colour})` : ""} aria-hidden="true"></i>
          <span class="tk-word" aria-hidden="true">${r.short}</span><span class="visually-hidden">${r.label}</span>
        </span>`;
      })}
    </span>
    ${k.note && html`<span class="tk-note">${k.note}</span>`}
  </div>`;
}
