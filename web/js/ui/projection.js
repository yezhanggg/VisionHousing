/**
 * The timeline: the map year by year, from the homes permitted in 2000 to the model's years
 * 2027-2031. Off by default; the "Timeline" switch in the left panel's 3 Map turns it on
 * (ui/map-shows.js), and any other map layer, or the 3D view, turns it off again.
 *
 * While it is on:
 *   - the counties are shaded by the year in view, homes permitted per 1,000 existing homes,
 *     in the map's own four classes (`q1`..`q4`, ui/map.js `MAP_COLOURS`) and with the map's own
 *     legend (`timelineKey`). Past years (2000-2025) are the permit counts; model years are the
 *     middle estimate of the scenario on the map (today's pace with no reform on; the reform,
 *     or the five together, when the export saved that scenario; else today's pace, and the
 *     legend names which). Both use the same fixed breaks, so a change of colour from 2025 to
 *     2027 is real, not a rescale. A county-year with no value is hatched "no data";
 *   - `TimeBar` sits over the bottom of the map's free area: Play / Pause, the year in view,
 *     one slim column per year (the state's homes that year: past years grey, model years
 *     purple with their likely range as a thin line; heights are drawing positions only) and
 *     the slider over the columns (arrow keys, Home, End). Play steps one year at a time and
 *     any key or press stops it; with reduced motion there is no Play and no animation;
 *   - the county card (ui/hover-ring.js) shows the county's homes in the year in view
 *     (`timelineFace`), with the likely range in a model year. 2026 is not a stop: the export
 *     carries it at today's pace and does not count it.
 *
 * Data (saved files only, loaded when the switch goes on, never before): the state's
 * permit-years reply (ui/years.js) for the past years, the projection index
 * (`ST/projection/index.json`: `years`, `models[{key, kind, name, file}]`, `classes`, `views`)
 * and the one model file in view (`series.<baseline|total>.year.{p10,p50,p90,class,shown}`,
 * rows = `counties`, columns = `years`; `series.<...>.state.year` rows). The exporter
 * (src/visionhousing/api/projection.py) writes every number and every shown text; a "lean"
 * file (a state short of room) has no per-cell words, and `fmtCount` below writes the
 * exporter's numbers as words then (formatting only; nothing is computed).
 */
import "../../css/projection.css";
import { BENCHMARK_IDS, reformById } from "../content/reforms.js";
import { api } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html, useEffect, useLayoutEffect, useState } from "../lib/html.js";
import { Icon } from "./icons.js";
import { splitNum } from "./hover-ring.js";
import { lawView } from "./law-changes.js";
import { MAP_COLOURS } from "./map.js";
import { contextLayer, dialView, districtView, mapFunnel, timelineView, view3d } from "./map-state.js";
import { reducedMotion } from "./motion.js";
import { pastCell, pastClasses, pastTotal, usePermitYears } from "./years.js";

/** One year of Play: long enough for the map's class wave (ui/map.js `WAVE`) to land. */
const PLAY_MS = 1100;

const OFF = { status: "off" };

// ---- formatting for lean files (the exporter's numbers written as words; nothing computed)
const NF0 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const NF3 = new Intl.NumberFormat("en-US", { maximumSignificantDigits: 3 });
/** A count of homes as the exporter writes one: 3 figures, whole numbers from 1 up. */
export function fmtCount(v) {
  if (v == null || !Number.isFinite(v)) return "—";
  const a = Math.abs(v);
  return a >= 100 || a < 1 ? NF3.format(v) : NF0.format(v);
}

/** First letter lower case, for words inside a line ("Today's pace" → "today's pace"). */
const lc = (s) => (s ? s[0].toLowerCase() + s.slice(1) : "");

/**
 * The model the export saved for the scenario on the map: the reform alone, the five together
 * ("package") or today's pace with no reform on. A mix the export did not save gets today's
 * pace (the legend names it). Returns an index entry {key, kind, name, file} or null.
 */
export function modelOf(index, reforms = []) {
  const models = index?.models || [];
  const has = (k) => models.some((m) => m.key === k);
  const on = [...new Set(reforms)];
  let key = "baseline";
  if (on.length === 1 && has(on[0])) key = on[0];
  else if (on.length === BENCHMARK_IDS.length && BENCHMARK_IDS.every((k) => on.includes(k)) && has("package")) key = "package";
  return models.find((m) => m.key === key) || null;
}

/**
 * The other map layers yield to the timeline only while it is switched on: when one of them
 * comes on (from the Map section, the Why screen's own buttons, a dial or the 3D view), the
 * timeline goes off, so the map always draws one thing.
 */
function useTimelineYields() {
  const fn = mapFunnel.value;
  const others = [lawView.value.on, districtView.value.on, Boolean(dialView.value), contextLayer.value.on, Boolean(fn.reform) && fn.step >= 0, view3d.value];
  const key = others.join(",");
  useEffect(() => {
    if (timelineView.peek().on && others.some(Boolean)) timelineView.value = { ...timelineView.peek(), on: false };
  }, [key]);
}

/**
 * Everything the timeline draws, for the state and the scenario on the map; nothing is loaded
 * while it is off. Returns {status: "off" | "loading" | "error" | "ok", why, years (every slider
 * stop), past, ahead (the model years), hist (the permit-years reply), index, file (the model
 * file), series (its series in view)}. A part that failed to load leaves its years out; only
 * when no year is left is it an error.
 */
export function useTimeline(state, reforms, on) {
  useTimelineYields();
  const ik = on ? `projection:${state}:index.json` : "";
  const idx = useJson(ik, () => api.projection(state, "index.json"), state);
  const history = usePermitYears(state, on);
  const hk = on ? `permit-years:${state}` : "";
  const index = idx.data;
  const model = on && index ? modelOf(index, reforms) : null;
  const name = model?.file || "";
  const mk = name ? `projection:${state}:${name}` : "";
  const mf = useJson(mk, () => api.projection(state, name), state);
  if (!on) return OFF;
  // A reply counts once it answered this key (`forKey`); a model file of the scenario before
  // stays on the map while the new one loads.
  const done = (r, k) => !k || r.forKey === k;
  if (!done(idx, ik) || !done(history, hk) || (mk && !done(mf, mk) && !mf.data)) return { status: "loading" };
  const hist = history.data;
  const file = mf.data;
  const series = file?.series?.[file.kind === "baseline" ? "baseline" : "total"] || null;
  const past = hist?.years || [];
  const ahead = series ? (index?.years || file.years || []).filter((y) => !past.includes(y)) : [];
  const years = [...past, ...ahead];
  if (!years.length) return { status: "error", why: idx.error || history.error || mf.error || "No years saved for this state." };
  return { status: "ok", years, past, ahead, hist, index, file, series };
}

/** The year the map shows: the reader's, else the latest past year. */
export function yearOf(t) {
  const y = timelineView.value.year;
  if (t.years.includes(y)) return y;
  return t.past.length ? t.past[t.past.length - 1] : t.years[0];
}

/**
 * The model in words, short: "Today's pace", "With ADUs" (the reform's short name, as on the
 * left panel's pills) or "With all five" (the index's view words around it).
 */
function modelWords(t) {
  const v = t.index?.views || {};
  const f = t.file;
  if (!f || f.kind === "baseline") return v.baseline || f?.name || "Today's pace";
  const name = f.kind === "package" ? "all five" : reformById(f.scenario)?.short || f.name;
  return (v.with || "With {name}").replace("{name}", name);
}

/** A model year's state row (the export's {year, p10, p50, p90, shown}), or null. */
const stateRow = (t, y) => (t.series?.state?.year || []).find((r) => r.year === y) || null;

/** Each county's class in the year in view, for the map. */
export function timelineClasses(t) {
  if (t?.status !== "ok") return {};
  const year = yearOf(t);
  if (t.past.includes(year)) return pastClasses(t.hist, year);
  const out = {};
  const h = (t.file?.years || []).indexOf(year);
  const g = t.series?.year;
  (t.file?.counties || []).forEach((fips, i) => {
    out[fips] = (h >= 0 && g?.class?.[i]?.[h]) || "nodata";
  });
  return out;
}

/**
 * The map's legend while the timeline is on: the line of what the map shades (`layer`), the
 * long title behind the legend's "i" and the year's classes (the export's labels).
 */
export function timelineKey(t) {
  const year = yearOf(t);
  const past = t.past.includes(year);
  const unit = t.hist?.unit || t.file?.rate_unit || "per 1,000 homes";
  const classes = past ? t.hist?.classes || [] : t.index?.classes?.per_1000 || t.file?.classes?.per_1000 || [];
  const model = lc(modelWords(t));
  return {
    classes,
    layer: ["Homes permitted", String(year), past ? "" : model, unit, "by county"].filter(Boolean).join(" · "),
    title: past
      ? `${t.hist?.title || "Homes permitted in the year per 1,000 existing homes"}, ${year}`
      : `Homes permitted in ${year} per 1,000 existing homes, ${model} (middle estimate)`,
  };
}

/**
 * The county card's face for the year in view (ui/hover-ring.js): the homes permitted that
 * year (a model year: the middle estimate, with the likely range in the line), the ring the
 * county's class colour, filled to the year's place on the timeline (the tick: the first
 * model year). Returns a function of the map reply's county row, or null.
 */
export function timelineFace(t) {
  if (t?.status !== "ok") return null;
  const year = yearOf(t);
  const yrs = t.years;
  const n = Math.max(1, yrs.length - 1);
  const first = t.ahead[0];
  const tick = first && yrs.indexOf(first) > 0 ? [yrs.indexOf(first) / n] : [];
  const ring = (cls) => ({ kind: "gauge", zones: [{ t0: 0, t1: 1, colour: MAP_COLOURS[cls] || "--no-data" }], t: yrs.indexOf(year) / n, band: null, ticks: tick });
  const said = `Ring: ${year} on the timeline from ${yrs[0]} to ${yrs[yrs.length - 1]}${tick.length ? `; the tick is ${first}, the first model year` : ""}.`;
  const none = (name, big, line) => ({ name, big, word: true, line, lineId: "tl-hover-line", ring: ring("nodata"), said });
  if (t.past.includes(year)) {
    return (row) => {
      const c = pastCell(t.hist, (t.hist?.counties || []).find((x) => x.fips === row.fips), year);
      if (!c.units) return none(row.name, "No record", `of homes permitted in ${year}`);
      return { name: row.name, big: splitNum(c.units).num, line: `homes permitted in ${year}${c.imputed ? " (estimated)" : ""}`, lineId: "tl-hover-line", ring: ring(c.cls), said };
    };
  }
  const f = t.file;
  const g = t.series?.year;
  const h = (f?.years || []).indexOf(year);
  return (row) => {
    const k = (f?.counties || []).indexOf(row.fips);
    const mid = k >= 0 && h >= 0 ? g?.p50?.[k]?.[h] : null;
    if (!Number.isFinite(mid)) return none(row.name, "No estimate", `of homes permitted in ${year}`);
    // The export's words "406 (179 to 493)"; a lean file's numbers written the same way.
    const m = String(g.shown?.units?.[k]?.[h] || "").match(/^(\S+) \((.+) to (.+)\)$/);
    const [p50, p10, p90] = m ? m.slice(1) : [mid, g.p10?.[k]?.[h], g.p90?.[k]?.[h]].map(fmtCount);
    return { name: row.name, big: p50, line: `homes permitted in ${year}, likely ${p10} to ${p90}`, lineId: "tl-hover-line", ring: ring(g.class?.[k]?.[h] || "nodata"), said };
  };
}

/**
 * The state's homes of each year, one column per slider stop: the past years' homes permitted,
 * the model years' middle with the likely range as a thin line. Heights are drawing positions
 * only (each on the largest value drawn); no number is printed. A year with no value has no
 * column (`gap`).
 */
function columnsOf(t) {
  const rows = t.years.map((y) => {
    if (t.past.includes(y)) return { year: y, kind: "past", v: pastTotal(t.hist, y) };
    const r = stateRow(t, y);
    return { year: y, kind: "model", v: r?.p50 ?? null, lo: r?.p10 ?? null, hi: r?.p90 ?? null };
  });
  const top = Math.max(1e-9, ...rows.flatMap((r) => [Number.isFinite(r.v) ? r.v : 0, Number.isFinite(r.hi) ? r.hi : 0]));
  const h = (v) => (Number.isFinite(v) ? Math.max(0.04, Math.min(1, v / top)).toFixed(4) : "0");
  return rows.map((r) => ({ ...r, h: h(r.v), lo: h(r.lo), hi: h(r.hi), ranged: Number.isFinite(r.lo) && Number.isFinite(r.hi), gap: !Number.isFinite(r.v) }));
}

/** Play and its stop keys (any key or press stops it, except Space or Enter on Play itself). */
function usePlay(years) {
  const [playing, setPlaying] = useState(false);
  const list = years.join(",");
  useLayoutEffect(() => {
    if (!playing) return undefined;
    const stop = (e) => {
      const own = e.target?.closest?.(".tl-play") && (e.key === " " || e.key === "Enter");
      if (!own) setPlaying(false);
    };
    const t = setInterval(() => {
      const at = years.indexOf(timelineView.peek().year);
      if (at < 0 || at >= years.length - 1) {
        setPlaying(false);
        return;
      }
      timelineView.value = { on: true, year: years[at + 1] };
      if (at + 1 >= years.length - 1) setPlaying(false);
    }, PLAY_MS);
    window.addEventListener("keydown", stop);
    window.addEventListener("pointerdown", stop);
    return () => {
      clearInterval(t);
      window.removeEventListener("keydown", stop);
      window.removeEventListener("pointerdown", stop);
    };
  }, [playing, list]);
  // From the last year, Play starts again at the first.
  const toggle = () => {
    if (!playing && years.indexOf(timelineView.peek().year) >= years.length - 1) timelineView.value = { on: true, year: years[0] };
    setPlaying(!playing);
  };
  return [playing, toggle];
}

/**
 * The time bar: one slim bar over the bottom of the map's free area. Play / Pause, the year,
 * the columns and the slider. While the files load it keeps its size; if none can be read it
 * says why in one line.
 */
export function TimeBar({ t }) {
  if (t?.status !== "ok") {
    return html`<div class="tl-bar is-wait" data-testid="tl-bar" role="status">${t?.status === "error" ? t.why : "Loading…"}</div>`;
  }
  return html`<${TimeBarOn} t=${t} />`;
}

/** The time bar once the files are in (its own component, so its hooks always run). */
function TimeBarOn({ t }) {
  const years = t.years;
  const year = yearOf(t);
  const [playing, toggle] = usePlay(years);
  // Until the reader moves it, the signal holds no stop of this state (0 at first): write the
  // year shown, so Play starts from it. Never over a year the reader has just picked.
  useEffect(() => {
    if (!years.includes(timelineView.peek().year)) timelineView.value = { on: true, year };
  }, [year, years.join(",")]);
  const pick = (y) => (timelineView.value = { on: true, year: y });
  const idx = Math.max(0, years.indexOf(year));
  const n = Math.max(1, years.length - 1);
  // Each stop's place on the track, as the slider puts its thumb (the thumb's width is kept as
  // margin on the columns, so a column sits right under its stop).
  const at = (i) => `${((100 * i) / n).toFixed(3)}%`;
  const model = t.ahead.includes(year);
  const still = reducedMotion();
  const cols = columnsOf(t);
  const from = years.indexOf(t.ahead[0]);
  const last = years[years.length - 1];
  // A few labels: the first year, each new decade of the past, and the model years as one span.
  const labels = years.map((y, i) => ({ y, i })).filter(({ y, i }) => i === 0 || (!t.ahead.includes(y) && y % 10 === 0 && i > 2 && (from < 0 || i < from - 2)));
  const words = lc(modelWords(t));
  const valueText = model ? `${year}, ${words}, middle estimate` : `${year}, homes permitted`;
  const label = `Homes permitted in the state each year, ${years[0]} to ${last}${from >= 0 ? `; ${t.ahead[0]} to ${last}: ${words}, middle estimate and likely range` : ""}.`;
  // The year's classes and the model file in view, on the bar for the tests (the map gets the
  // same classes from ui/shell.js).
  return html`<div class="tl-bar" data-testid="tl-bar" data-year=${year} data-kind=${model ? "model" : "past"} data-still=${still ? "" : undefined}
      data-model=${t.file?.scenario || ""} data-classes=${JSON.stringify(timelineClasses(t))}>
    ${!still &&
    html`<button type="button" class="tl-play" data-testid="tl-play" data-playing=${playing ? "true" : "false"} title=${playing ? "Pause" : "Play the years"}
        onPointerDown=${(e) => e.stopPropagation()} onClick=${(e) => {
          e.stopPropagation();
          toggle();
        }}>
      <${Icon} name=${playing ? "pause" : "play"} size=${14} /><span class="visually-hidden">${playing ? "Pause" : "Play"}</span></button>`}
    <output class=${`tl-year ${model ? "is-model" : ""}`} data-testid="tl-year" aria-hidden="true">${year}</output>
    <div class="tl-track">
      <div class="tl-cols" role="img" aria-label=${label} style=${`--n: ${years.length}`}>
        ${cols.map((c, i) => html`<span key=${c.year} data-year=${c.year} class=${`tl-col is-${c.kind}${i === idx ? " is-now" : ""}${c.gap ? " is-gap" : ""}`}
            style=${`--x: ${at(i)}; --h: ${c.h}; --lo: ${c.lo}; --hi: ${c.hi}`}>
          ${c.ranged && html`<span class="tl-range"></span>`}<span class="tl-fill"></span></span>`)}
      </div>
      <label class="tl-slider">
        <span class="visually-hidden">Year on the map</span>
        <input type="range" min="0" max=${years.length - 1} step="1" value=${idx} data-testid="tl-slider"
          aria-valuetext=${valueText} onInput=${(e) => pick(years[Number(e.currentTarget.value)])} />
      </label>
      <div class="tl-labels" aria-hidden="true">
        ${labels.map(({ y, i }) => html`<span key=${y} style=${`--x: ${at(i)}`}>${y}</span>`)}
        ${from >= 0 && html`<span class="is-model" style=${`--x: ${at((from + n) / 2)}`}>${t.ahead[0]}–${last}</span>`}
      </div>
    </div>
  </div>`;
}
