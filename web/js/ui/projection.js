/**
 * The Projection layer: the map's one time view (PROJECTION_MAP.md §4). It replaces the old
 * "Permits by year" layer and keeps its history: 2000-2025 are the homes permitted each year,
 * 2026 is carried at today's pace and not counted, and 2027-2031 are a model's likely ranges.
 *
 * What the reader picks (left panel, "Map" section, while the layer is on):
 *   Show   one segmented choice, the four models as the rows of one rounded group: Today's
 *          pace / With a reform [picker] / Added by a reform [picker] / Model A vs Model B
 *          [two pickers]; the row on carries its picker inside it. A picker is the shared list
 *          box (ui/list-box.js, the same as "Colour by"): one row per reform and the package,
 *          each with the legend's swatch for what it draws, its name and one plain line (the
 *          reform list's own short line); in difference mode a row that cannot be picked
 *          (Model B = Model A, or a pair the pairs file does not hold) is greyed with its reason
 *   Count  this year / since 2027 (the default is "this year" for the baseline, "since 2027"
 *          for a reform, because a reform ramps up)
 *   Units  per 1,000 homes / homes / % of baseline (homes added only), each with the export's
 *          fixed classes; a unit the export has no classes for is greyed, with the reason.
 *
 * What it draws:
 *   - the counties' classes for the year (the export's fixed classes, the same breaks as the
 *     history, so the colour change from 2025 to 2027 is real, not a rescale); counties whose
 *     evidence coverage is Thin (the map reply's `coverage`) are hatched;
 *   - `TimeBar` at the bottom centre of the map's free area: the year in view in large type,
 *     a timeline of slim columns (the statewide homes each year: history grey, model years in
 *     the map's colours with the baseline's likely range), the hatched carried year, the law
 *     ticks and reform starts with a chip once the slider passes one, the slider (arrow keys,
 *     Home, End), step buttons and Play (any key stops it; with reduced motion there is no Play
 *     and no animation, only the steps);
 *   - `YearCard` at the top of the right panel: the year, the model, the homes so far with the
 *     likely range, the top counties (the export's ranks), the file's note, the back-test
 *     sentence (when the export has one; the time bar does not repeat it), the Thin counties;
 *     in difference mode the paired share ("A adds more here in X% of paired draws");
 *   - `ProjectionKey` in the legend (classes, the hatch, the tract note when zoomed in) and,
 *     above them, the running total for the year in view: the export's statewide figure for
 *     the year (homes so far, or this year) rolling to the next year's text as the year moves,
 *     and the five projected years as small bars that fill one by one (bar heights are drawing
 *     positions of the export's middles; the only number shown is the export's text);
 *   - motion while the year moves (Play or the slider): the counties move to the year's class
 *     as a quick wave and the ones that cross the most class steps pulse (ui/map.js), the
 *     year's column takes the accent as the slider moves; none of it with reduced motion;
 *   - the hover card's lines for the year shown are drawn by ui/hover-ring.js (helpers exported here).
 *
 * Data (the exporter is the source of truth; api/projection.py): ST/projection/index.json
 * (`models[{key,kind,name,file}]`, `years`, `classes`, `law_ticks`, `starts`, `history`,
 * `pairs`), the model files (`series.{baseline,added,total}.{year,cumulative}` grids, rows =
 * `counties`, columns = `years`; `state.{year,cumulative}` rows; `added.pct_of_baseline`; the
 * county `ranks`), pairs.json (both orders stored, each row's diverging `class`), the fixed
 * `classes` per unit and the `backtest` sentence (null hides the line). History: permit-years (`usePermitYears`). A "lean" file
 * (a state short of room) has no per-cell words: then `fmt*` below write the exporter's
 * numbers as words (formatting only; nothing is computed, nothing is sorted).
 */
import "../../css/projection.css";
import { api } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html, useEffect, useLayoutEffect, useState } from "../lib/html.js";
import { Icon } from "./icons.js";
import { ListBox } from "./list-box.js";
import { BENCHMARK_IDS, reformById } from "../content/reforms.js";
import { mainMap, mapZoom, projView, view3d, yearView } from "./map-state.js";
import { reducedMotion, Ticker } from "./motion.js";
import { usePermitYears, yearCell } from "./years.js";
import { TRACT_LEGEND_ZOOM } from "./columns.js";
import { token } from "./map.js";

/** One year of Play: long enough for the map's year wave and pulse and the total's roll to land. */
const PLAY_MS = 1100;

/** The words of the four "Show" choices. */
export const SHOW_WORDS = {
  baseline: "Today's pace",
  reform: "With a reform",
  added: "Added by a reform",
  diff: "Model A vs Model B",
};

/** The units the reader can pick (web words; the values and classes are the export's). */
const UNITS = [
  ["per_1000", "Per 1,000 homes"],
  ["units", "Homes"],
  ["pct_baseline", "% of baseline"],
];

/** Web words of the layer (no numbers in them; the back-test sentence is the export's `backtest.shown`). */
const WORDS = {
  tracts: "Zoomed in: tracts show five-year totals (2027-2031); tract by year is not saved.",
  noPairs: "Difference of middles: a range needs the paired export.",
  noDiffClasses: "This export has no difference classes; the card and the hover give the shares.",
  thin: "Hatched: thin evidence",
  history: "Before 2027 the map shows homes permitted (history); the models start in 2027.",
  noClasses: "No fixed classes for this unit in this export",
  pctAdded: "Only for homes added by a reform",
};

/** The diverging classes of difference mode, as colour tokens (used if the export gives a `class`). */
export const DIFF_COLOURS = { pd_b2: "--div-1", pd_b1: "--div-2", pd_tie: "--div-3", pd_a1: "--div-4", pd_a2: "--div-5" };

// ---- formatting for lean files (the exporter's numbers written as words; nothing computed)
const NF0 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const NF3 = new Intl.NumberFormat("en-US", { maximumSignificantDigits: 3 });
/** A count of homes as the exporter writes one: 3 figures, whole numbers from 1 up. */
function fmtCount(v) {
  if (v == null || !Number.isFinite(v)) return "—";
  const a = Math.abs(v);
  return a >= 100 || a < 1 ? NF3.format(v) : NF0.format(v);
}
const fmtUnits = (p50, p10, p90) => `${fmtCount(p50)} (${fmtCount(p10)} to ${fmtCount(p90)})`;
const fmtRate = (v) => (v == null ? "—" : NF3.format(v));
const fmtPct = (v) => (v == null ? "—" : `${NF3.format(v)}%`);
const fmtShare = (v) => (v == null ? "—" : `${NF0.format(100 * v)}%`);
const fmtSigned = (v) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${fmtCount(Math.abs(v))} homes`);

/** Load a projection file once per state and name ("" loads nothing). */
function useProjFile(state, name) {
  return useJson(name ? `projection:${state}:${name}` : "", () => api.projection(state, name));
}

/** What the reader picked, made whole against the index (a missing or stale pick falls back). */
export function settingsOf(index, scReforms = []) {
  const v = projView.value;
  const reforms = (index?.models || []).filter((m) => m.kind !== "baseline");
  const a = reforms.find((m) => m.key === v.a)?.key || reforms.find((m) => scReforms.includes(m.key))?.key || reforms[0]?.key || "";
  const b = reforms.find((m) => m.key === v.b && m.key !== a)?.key || reforms.find((m) => m.key !== a)?.key || "";
  let show = SHOW_WORDS[v.show] ? v.show : "reform";
  if (!a) show = "baseline";
  if (show === "diff" && !b) show = "reform";
  const count = v.count || (show === "baseline" ? "year" : "cum");
  const unit = unitOk(v.unit, show, index) ? v.unit : "per_1000";
  return { show, a, b, count, unit };
}

/**
 * Why a unit cannot colour the map ("" when it can): the export has no fixed classes for it
 * (`index.classes[unit]`), or it is % of baseline, which exists only for homes added.
 */
function unitWhy(id, show, index) {
  if (!index?.classes?.[id]) return WORDS.noClasses;
  if (id === "pct_baseline" && show !== "added") return WORDS.pctAdded;
  return "";
}
const unitOk = (id, show, index) => UNITS.some(([u]) => u === id) && !unitWhy(id, show, index);

/**
 * Everything the layer needs while it is on: the index, the files of the models in view, the
 * pairs, the history and the Thin counties (from the map reply's evidence coverage). `on` false
 * loads nothing. Returns {status: "off" | "loading" | "error" | "ok", why, index, set, years
 * (every slider stop), history, files, pairs, thin}.
 */
export function useProjection(state, scReforms, on, mapReply = null) {
  const idx = useProjFile(state, on ? "index.json" : "");
  const index = idx.data;
  const set = settingsOf(index, scReforms);
  const fileOf = (key) => (index?.models || []).find((m) => m.key === key)?.file || "";
  const base = useProjFile(state, on && index ? fileOf("baseline") : "");
  const fa = useProjFile(state, on && index && set.show !== "baseline" ? fileOf(set.a) : "");
  const fb = useProjFile(state, on && index && set.show === "diff" ? fileOf(set.b) : "");
  const pairs = useProjFile(state, on && index && set.show === "diff" && index.pairs ? index.pairs : "");
  const history = usePermitYears(state, on);
  if (!on) return { status: "off" };
  if (idx.error) return { status: "error", why: idx.error, localOnly: idx.localOnly };
  if (!index) return { status: "loading" };
  const past = history.data?.years || [];
  const years = [...past, ...index.years];
  const files = { baseline: base.data, [set.a]: fa.data, [set.b]: fb.data };
  const loading = !base.data || (set.show !== "baseline" && !fa.data) || (set.show === "diff" && !fb.data) || history.loading;
  const thin = (mapReply?.counties || []).filter((c) => c.coverage?.class === "cov_thin").map((c) => c.fips);
  const names = Object.fromEntries((history.data?.counties || mapReply?.counties || []).map((c) => [c.fips, c.name]));
  return { status: loading ? "loading" : "ok", index, set, years, history: history.data, files, pairs: pairs.data, pairsError: pairs.error, thin, names };
}

/** The model's name (from the index). */
export function nameOf(p, key) {
  return (p.index.models || []).find((m) => m.key === key)?.name || key;
}

/** A county's name (history or map reply), else its code. */
const countyName = (p, fips) => p.names?.[fips] || fips;

/** The year the map shows: the reader's, else the latest past year. */
export function yearOf(p) {
  const y = yearView.value.year;
  if (p.years?.includes(y)) return y;
  return p.history?.latest || p.index?.years?.[0] || 0;
}

/** The model file in view and its series key ("baseline", "total" or "added"), or nulls. */
function sourceOf(p) {
  const { show, a } = p.set;
  if (show === "baseline") return { file: p.files.baseline, key: "baseline" };
  return { file: p.files[a], key: show === "added" ? "added" : "total" };
}

/** The series the map shows in model mode, or null. */
function seriesOf(p) {
  const { file, key } = sourceOf(p);
  return file?.series?.[key] || null;
}

/** "year" / "cumulative": the export's key for the Count pick. */
const countKey = (p) => (p.set.count === "cum" ? "cumulative" : "year");

/** The pair entry for A vs B, or null (the export may lack the pair or the whole file). */
export function pairOf(p) {
  return (p.pairs?.pairs || []).find((x) => x.a === p.set.a && x.b === p.set.b) || null;
}

/** "this year" or "since 2027" in words, for titles. */
export function countWords(p) {
  return p.set.count === "cum" ? `since ${p.index.years[0]}` : "this year";
}

/** The model as one short line, from the index's view words ("With ADUs", "ADUs vs Fee cut"). */
export function modelLine(p) {
  const { show, a, b } = p.set;
  const v = p.index.views || {};
  if (show === "baseline") return v.baseline || SHOW_WORDS.baseline;
  if (show === "diff") return (v.difference || "{a} vs {b}").replace("{a}", nameOf(p, a)).replace("{b}", nameOf(p, b));
  return (show === "added" ? v.added || "Added by {name}" : v.with || "With {name}").replace("{name}", nameOf(p, a));
}

/** What one year is: "history", "model" (2027-2031) or "diff" (difference mode, projected years). */
export function kindOf(p, year) {
  if (!p.index.years.includes(year)) return "history";
  return p.set.show === "diff" ? "diff" : "model";
}

/**
 * One county's cell in the series in view for the year: the numbers and their words (the
 * export's words, or the numbers formatted when the file is lean).
 */
export function cellOf(p, fips, year) {
  const { file, key } = sourceOf(p);
  const s = file?.series?.[key];
  const i = (file?.counties || []).indexOf(fips);
  const h = p.index.years.indexOf(year);
  if (!s || i < 0 || h < 0) return null;
  const g = s[countKey(p)];
  const pct = key === "added" ? s.pct_of_baseline : null;
  const ck = countKey(p);
  // The class of the unit picked: per 1,000 (`class`), homes (`class_units`), % of baseline
  // (`pct_of_baseline.class`), all the export's.
  const cls = p.set.unit === "units" ? g.class_units?.[i]?.[h] : p.set.unit === "pct_baseline" ? pct?.class?.[ck]?.[i]?.[h] : g.class[i][h];
  return {
    p10: g.p10[i][h],
    p50: g.p50[i][h],
    p90: g.p90[i][h],
    cls: cls || "nodata",
    units: g.shown?.units?.[i]?.[h] ?? fmtUnits(g.p50[i][h], g.p10[i][h], g.p90[i][h]),
    rate: `${g.shown?.per_1000?.[i]?.[h] ?? fmtRate(g.per_1000[i][h])} ${file.rate_unit || "per 1,000 homes"}`,
    pct: pct ? pct.shown?.[ck]?.[i]?.[h] ?? fmtPct(pct[ck][i][h]) : "",
  };
}

/** Each county's class in `year`, for the map. */
export function projectionClasses(p, year) {
  const out = {};
  if (p?.status !== "ok") return out;
  const kind = kindOf(p, year);
  if (kind === "history") {
    for (const row of p.history?.counties || []) out[row.fips] = yearCell(p.history, row, year).cls;
    return out;
  }
  if (kind === "diff") {
    for (const row of pairOf(p)?.counties || []) out[row.fips] = row.class || "nodata";
    return out;
  }
  const { file } = sourceOf(p);
  for (const fips of file?.counties || []) out[fips] = cellOf(p, fips, year)?.cls || "nodata";
  return out;
}

/** The counties with Thin evidence (hatched on the map): [{fips, name}]. */
export function thinCounties(p) {
  if (p?.status !== "ok") return [];
  return (p.thin || []).map((fips) => ({ fips, name: countyName(p, fips) }));
}

/** A pair row's words (the export's, or formatted from its numbers when lean). */
export function pairWords(row) {
  return {
    share: row.shown?.share ?? fmtShare(row.share),
    diff_p50: row.shown?.diff_p50 ?? fmtSigned(row.p50),
    diff_range: row.shown?.diff_range ?? `${fmtSigned(row.p10).replace(/ homes$/, "")} to ${fmtSigned(row.p90)}`,
  };
}

/** Radio chips (one fieldset); an option [id, label, why] with a reason is greyed. */
function Chips({ legend, name, value, options, onPick, testid }) {
  return html`<fieldset class="ms-field proj-field" data-testid=${testid}>
    <legend class="ms-legend">${legend}</legend>
    <div class="ms-chips">
      ${options.map(([id, label, why = ""]) => html`<label class=${`ms-chip ${why ? "is-off" : ""}`} key=${id} data-value=${id} title=${why || undefined}>
        <input type="radio" name=${name} value=${id} checked=${value === id} disabled=${Boolean(why)} onChange=${() => onPick(id)} />
        <span>${label}</span>
      </label>`)}
    </div>
  </fieldset>`;
}

/**
 * The swatch of a reform row: the colours that pick gives the map, in the legend's own tokens.
 * One model ("With", "Added by"): the projection classes (`PROJ_SEQ`). Difference mode: Model A
 * is the side whose counties take the warm classes ("A adds more", `pd_a1`, `pd_a2`), Model B
 * the cool ones (`pd_b1`, `pd_b2`), as the legend draws them (`DIFF_COLOURS`).
 */
function swatchOf(tone) {
  if (tone === "a") return [DIFF_COLOURS.pd_a1, DIFF_COLOURS.pd_a2];
  if (tone === "b") return [DIFF_COLOURS.pd_b1, DIFF_COLOURS.pd_b2];
  return Object.values(PROJ_SEQ);
}

/**
 * A model's one plain line: the reform's own short line from the reform list (content/reforms.js
 * `hint`, else `line`); the package lists the benchmark reforms it holds, by their short names.
 */
export function modelNote(m) {
  if (m.kind === "package") {
    const shorts = BENCHMARK_IDS.map((k) => reformById(k)?.short).filter(Boolean);
    return shorts.length > 1 ? `${shorts.slice(0, -1).join(", ")} and ${shorts[shorts.length - 1]}` : shorts.join("");
  }
  const r = reformById(m.key);
  return r?.hint || r?.line || "";
}

/** Words of a greyed reform row in difference mode (the reason is the row's line). */
const PICK_WHY = {
  isA: "shown as Model A",
  noPairA: "no paired comparison saved for it",
  noPairB: "not compared with Model A in this export",
};

/**
 * Why a reform cannot be picked here ("" when it can). Only difference mode greys rows: Model B
 * cannot be Model A, and once the export's pairs file is in, a pair it does not hold is greyed
 * (the map would have no difference classes for it). Without the pairs file nothing is greyed:
 * the year card says what is missing.
 */
function pickWhy(p, tone, key) {
  const list = Array.isArray(p.pairs?.pairs) ? p.pairs.pairs : null;
  if (tone === "b") {
    if (key === p.set.a) return PICK_WHY.isA;
    if (list && !list.some((x) => x.a === p.set.a && x.b === key)) return PICK_WHY.noPairB;
  }
  if (tone === "a" && list && !list.some((x) => x.a === key)) return PICK_WHY.noPairA;
  return "";
}

/**
 * A model picker: the shared list box (ui/list-box.js), one row per reform and the package of
 * the index, each with its swatch, its name and one plain line. `tone` "one" (With / Added by),
 * "a" or "b" (difference mode).
 */
function ModelPick({ p, value, label, testid, tone = "one", onPick }) {
  const swatch = swatchOf(tone);
  const options = p.index.models.filter((m) => m.kind !== "baseline").map((m) => ({
    id: m.key,
    name: m.name,
    note: modelNote(m),
    why: tone === "one" ? "" : pickWhy(p, tone, m.key),
    swatch,
    testid: `${testid}-opt-${m.key}`,
  }));
  return html`<${ListBox} value=${value} options=${options} onPick=${onPick} label=${label}
    testid=${testid} listTestid=${`${testid}-list`} />`;
}

/**
 * The model chooser, in the left panel's "Map" section while the layer is on: Show, Count and
 * Units. "Show" is one segmented choice: the models as the rows of one rounded group (radio
 * buttons, so the arrows move between them), the row on highlighted and carrying its picker
 * inside it (With a reform / Added by a reform: the reform; Model A vs Model B: both models).
 * A new "Show" resets Count to that model's default.
 */
export function ProjectionChooser({ p }) {
  if (p?.status === "error") return html`<p class="ms-now proj-why" role="status">${p.why}</p>`;
  if (p?.status !== "ok" && !p?.index) return html`<p class="ms-now" role="status">Loading the projection…</p>`;
  const s = p.set;
  const put = (x) => (projView.value = { ...projView.peek(), ...x });
  const hasReforms = p.index.models.some((m) => m.kind !== "baseline");
  const shows = Object.entries(SHOW_WORDS).filter(([id]) => id === "baseline" || hasReforms);
  return html`<div class="proj-chooser" data-testid="proj-chooser">
    <fieldset class="ms-field proj-field" data-testid="proj-show">
      <legend class="ms-legend">Show</legend>
      <div class="proj-seg">
        ${shows.map(([id, label]) => {
          const on = s.show === id;
          return html`<div class=${`proj-seg-row ${on ? "is-on" : ""}`} key=${id} data-value=${id}>
            <label class="proj-seg-choice">
              <input type="radio" name="proj-show" value=${id} checked=${on} data-testid=${`proj-show-${id}`}
                onChange=${() => put({ show: id, count: "" })} />
              <span class="proj-seg-dot" aria-hidden="true"></span>
              <span class="proj-seg-name">${label}</span>
            </label>
            ${on && (id === "reform" || id === "added") && html`<div class="proj-seg-pick" data-testid="proj-pick">
              <${ModelPick} p=${p} value=${s.a} label="Reform" testid="proj-a" onPick=${(a) => put({ a })} />
            </div>`}
            ${on && id === "diff" && html`<div class="proj-seg-pick proj-pair" data-testid="proj-pick">
              <span class="proj-pair-tag" aria-hidden="true">A</span>
              <${ModelPick} p=${p} value=${s.a} label="Model A" testid="proj-a" tone="a" onPick=${(a) => put({ a, b: a === s.b ? s.a : s.b })} />
              <span class="proj-pair-tag" aria-hidden="true">B</span>
              <${ModelPick} p=${p} value=${s.b} label="Model B" testid="proj-b" tone="b" onPick=${(b) => put({ b })} />
            </div>`}
          </div>`;
        })}
      </div>
    </fieldset>
    ${s.show !== "diff" && html`<${Chips} legend="Count" name="proj-count" value=${s.count} testid="proj-count"
      options=${[["year", "This year"], ["cum", `Since ${p.index.years[0]}`]]} onPick=${(count) => put({ count })} />`}
    ${s.show !== "diff" && html`<${Chips} legend="Units" name="proj-unit" value=${s.unit} testid="proj-unit"
      options=${UNITS.map(([id, label]) => [id, label, unitWhy(id, s.show, p.index)])} onPick=${(unit) => put({ unit })} />`}
  </div>`;
}

/** Play and the stop keys (any key or press stops it, except Space or Enter on Play itself). */
function usePlay(years, start) {
  const [playing, setPlaying] = useState(false);
  useLayoutEffect(() => {
    if (!playing) return undefined;
    const stop = (e) => {
      const own = e.target?.closest?.(".year-play") && (e.key === " " || e.key === "Enter");
      if (!own) setPlaying(false);
    };
    const t = setInterval(() => {
      const at = years.indexOf(yearView.peek().year);
      if (at < 0 || at >= years.length - 1) {
        setPlaying(false);
        return;
      }
      yearView.value = { on: true, year: years[at + 1] };
    }, PLAY_MS);
    window.addEventListener("keydown", stop);
    window.addEventListener("pointerdown", stop);
    return () => {
      clearInterval(t);
      window.removeEventListener("keydown", stop);
      window.removeEventListener("pointerdown", stop);
    };
  }, [playing]);
  const toggle = () => {
    if (!playing && years.indexOf(yearView.peek().year) >= years.length - 1) yearView.value = { on: true, year: start };
    setPlaying(!playing);
  };
  return [playing, toggle];
}

/**
 * The statewide homes of each year on the bar, as one column per slider stop: the past years'
 * homes permitted, then the model years' middle (the reform's when one is shown, else the
 * baseline's) with the baseline's likely range as a thin line. Heights are drawing positions
 * only (each on the largest value drawn); no number is printed here.
 */
function columnsOf(p, years) {
  const past = new Map((p.history?.state_past || []).map((r) => [r.year, r.units]));
  const base = new Map((p.files.baseline?.series?.baseline?.state?.year || []).map((r) => [r.year, r]));
  const ref = p.set.show !== "baseline" ? new Map((p.files[p.set.a]?.series?.total?.state?.year || []).map((r) => [r.year, r.p50])) : new Map();
  const rows = years.map((y) => {
    if (past.has(y)) return { year: y, kind: "past", v: past.get(y) };
    const b = base.get(y);
    return { year: y, kind: "ahead", v: ref.has(y) ? ref.get(y) : b?.p50, lo: b?.p10, hi: b?.p90 };
  });
  const top = Math.max(1e-9, ...rows.flatMap((r) => [r.v || 0, r.hi || 0]));
  const h = (v) => (Number.isFinite(v) ? Math.max(0.04, Math.min(1, v / top)).toFixed(4) : "0");
  return rows.map((r) => ({ ...r, h: h(r.v), lo: h(r.lo), hi: h(r.hi), ranged: Number.isFinite(r.lo) && Number.isFinite(r.hi) }));
}

/**
 * The ticks on the bar: enacted laws in force later (`law_ticks`) and the reform starts in view
 * (`starts`), each {id, year, chip}. Words only; the years are the export's.
 */
function ticksOf(p) {
  const laws = (p.index.law_ticks || []).map((t) => ({ id: `law-${t.provision_id}`, year: t.year, label: t.provision_id, chip: `${t.provision_id} in force from ${t.effective_date}` }));
  const keys = [p.set.a, p.set.show === "diff" ? p.set.b : ""].filter(Boolean);
  const starts = p.set.show === "baseline" ? [] : (p.index.starts || []).filter((s) => keys.includes(s.reform))
    .map((s) => ({ id: `start-${s.reform}`, year: s.year, label: nameOf(p, s.reform), chip: `${nameOf(p, s.reform)}: ${s.text}` }));
  return [...laws, ...starts];
}

/**
 * The time bar, at the bottom centre of the map's free area: a calm card. On top, the year in
 * view in large type and what it is (homes permitted, or the model's projection); under it the
 * timeline: one slim column per year (the statewide homes, past years grey, model years in the
 * map's colours with the baseline's likely range as a thin line), the year in view in the
 * accent, the law ticks and reform starts as small diamonds, the carried year as a hatched
 * notch, a few year labels, then the slider (arrow keys, Home, End) over the columns with the
 * step buttons and Play beside it (any key stops it; with reduced motion there is no Play and
 * no animation, only the steps). A chip names a law or start once the year passes it. The
 * back-test sentence is the year card's (not repeated here).
 */
export function TimeBar({ p }) {
  if (p?.status !== "ok") {
    return html`<div class="proj-timebar is-wait" data-testid="proj-timebar" role="status">
      ${p?.status === "error" ? p.why : "Loading the projection…"}</div>`;
  }
  return html`<${TimeBarOn} p=${p} />`;
}

/** The time bar once the files are in (its own component, so its hooks always run). */
function TimeBarOn({ p }) {
  const years = p.years;
  const year = yearOf(p);
  const first = p.index.years[0];
  const [playing, toggle] = usePlay(years, years.includes(year) && year < first ? year : first);
  useEffect(() => {
    if (!years.includes(yearView.peek().year)) yearView.value = { on: true, year };
  }, [years.join(",")]);
  const pick = (y) => (yearView.value = { on: true, year: y });
  const idx = Math.max(0, years.indexOf(year));
  const n = Math.max(1, years.length - 1);
  // Each stop's place on the track, as the slider puts its thumb (the thumb's own width is
  // kept as padding on the columns, so a column sits right under its stop).
  const at = (i) => `${((100 * i) / n).toFixed(3)}%`;
  const carried = p.index.history?.carried_year;
  const carryText = carried ? `${carried} is carried at today's pace, not counted.` : "";
  const carryAt = carried ? years.findIndex((y) => y > carried) : -1;
  const projected = p.index.years.includes(year);
  const ticks = ticksOf(p);
  const passed = ticks.filter((t) => year >= t.year);
  const still = reducedMotion();
  const cols = columnsOf(p, years);
  const aheadFrom = years.indexOf(first);
  const last = years[years.length - 1];
  // A few labels: the first year, each new decade before the model years, and the model years
  // as one span.
  const labels = years.map((y, i) => ({ y, i })).filter(({ y, i }) => i === 0 || (y < first && y % 10 === 0 && i > 2 && i < aheadFrom - 2));
  const valueText = projected ? `${year}, ${modelLine(p)}, projected` : `${year}, homes permitted`;
  const label = `Homes each year in the state, ${years[0]} to ${last}: homes permitted before ${first}, then ${modelLine(p)}, with the baseline's likely range. The year card has the values.`;
  return html`<div class="proj-timebar" data-testid="proj-timebar" data-year=${year} data-still=${still ? "" : undefined}>
    <div class="tb-head">
      <output class="year-out" aria-hidden="true">${year}</output>
      <span class=${`tb-kind ${projected ? "is-ahead" : ""}`}>${projected ? html`<span class="tb-dot" aria-hidden="true"></span>${modelLine(p)}, projected` : "Homes permitted"}</span>
    </div>
    <div class="year-row proj-controls">
      <button type="button" class="btn btn-quiet btn-xs proj-step" data-testid="proj-prev" disabled=${idx <= 0}
        onClick=${() => pick(years[idx - 1])} title="Previous year">
        <${Icon} name="chevronLeft" size=${14} /><span class="visually-hidden">Previous year</span></button>
      <div class="tb-track">
        <div class="tb-cols" role="img" aria-label=${label} style=${`--n: ${years.length}`}>
          ${carryAt > 0 && html`<span class="tb-carry" style=${`--x: calc(${at(carryAt - 0.5)})`} title=${carryText}></span>`}
          ${cols.map((c, i) => html`<span key=${c.year} class=${`tb-col is-${c.kind} ${i === idx ? "is-now" : ""} ${i < idx ? "is-before" : ""}`}
              style=${`--x: ${at(i)}; --h: ${c.h}; --lo: ${c.lo}; --hi: ${c.hi}`} title=${String(c.year)}>
            ${c.ranged && html`<span class="tb-range"></span>`}<span class="tb-bar"></span></span>`)}
          ${ticks.filter((t) => years.includes(t.year)).map((t) => html`<span key=${t.id} class=${`tb-tick ${year >= t.year ? "is-passed" : ""}`}
              style=${`--x: ${at(years.indexOf(t.year))}`} title=${t.chip}></span>`)}
        </div>
        <label class="year-slider proj-slider tb-slider">
          <span class="visually-hidden">Year shown on the map</span>
          <input type="range" min="0" max=${years.length - 1} step="1" value=${idx} data-testid="proj-slider"
            aria-valuetext=${valueText} onInput=${(e) => pick(years[Number(e.currentTarget.value)])} />
        </label>
        <div class="tb-labels" aria-hidden="true">
          ${labels.map(({ y, i }) => html`<span key=${y} style=${`--x: ${at(i)}`}>${y}</span>`)}
          ${aheadFrom >= 0 && html`<span class="is-ahead" style=${`--x: ${at((aheadFrom + n) / 2)}`}>${first}–${last}</span>`}
        </div>
      </div>
      <button type="button" class="btn btn-quiet btn-xs proj-step" data-testid="proj-next" disabled=${idx >= years.length - 1}
        onClick=${() => pick(years[idx + 1])} title="Next year">
        <${Icon} name="chevronRight" size=${14} /><span class="visually-hidden">Next year</span></button>
      ${!still &&
      html`<button type="button" class="btn btn-xs year-play" data-playing=${playing ? "true" : "false"}
          onPointerDown=${(e) => e.stopPropagation()} onClick=${(e) => {
            e.stopPropagation();
            toggle();
          }}>
        <${Icon} name=${playing ? "pause" : "play"} size=${13} /><span>${playing ? "Pause" : "Play"}</span></button>`}
    </div>
    ${carried && html`<p class="proj-bar-note"><span class="proj-carry-key"><span class="proj-swatch is-carry" aria-hidden="true"></span>${carryText}</span></p>`}
    ${ticks.length > 0 &&
    html`<div class="proj-chips-slot">
      <ul class="proj-chips is-ghost" aria-hidden="true">${ticks.map((t) => html`<li class="proj-chip" key=${t.id}>◆ ${t.chip}</li>`)}</ul>
      ${passed.length > 0 && html`<ul class="proj-chips" role="status" data-testid="proj-law-chips">
        ${passed.map((t) => html`<li class="proj-chip" key=${t.id}>◆ ${t.chip}</li>`)}
      </ul>`}
    </div>`}
  </div>`;
}

/**
 * The top three counties of the cell in view, from the export's ranks
 * (`ranks.<series>.<year|cumulative>.<unit>.top[h]`, the server's order; the browser never sorts),
 * with the rank words when the file has them ("1st of 67"). `basis` is the unit ranked by and
 * `title` that ranking's own name in the export (`ranks...<unit>.title`).
 */
function topOf(p, year) {
  const { file, key } = sourceOf(p);
  const own = file?.ranks?.[key]?.[countKey(p)]?.[p.set.unit];
  const r = own || file?.ranks?.[key]?.[countKey(p)]?.per_1000;
  const basis = own ? p.set.unit : "per_1000";
  const h = p.index.years.indexOf(year);
  const rows = (r?.top?.[h] || []).slice(0, 3).map((fips, n) => ({ fips, c: cellOf(p, fips, year), rank: r.shown?.top?.[h]?.[n] || "" }));
  rows.basis = basis;
  rows.title = r?.title || "";
  return rows;
}

/**
 * The heading of the top-county list. It names the ranking basis, because the list can be
 * ranked by the rate while the figure beside each name is a count of homes (the statewide
 * headline ranks counties by homes). The rate's unit is the export's own (`rate_unit`, "per
 * 1,000 homes": 1,000 x the county's homes / its existing housing units, api/projection.py),
 * the same unit the map's "Per 1,000 homes" shades. Any other basis is named by its ranking's
 * own title in the export (`title`: "Homes (middle estimate)", "Homes added as a share of
 * today's pace (middle estimate)"), so "% of baseline" never reads as ranked by homes; the
 * picker's words stand in only for an older export with no title.
 */
export function topHeading(basis, rateUnit = "", title = "") {
  if (basis === "per_1000") return `Top counties, ranked ${rateUnit || "per 1,000 homes"} (figure: homes)`;
  const own = /^[A-Z][a-z]/.test(title) ? title[0].toLowerCase() + title.slice(1) : title;
  const by = own || (basis === "units" ? "homes" : (UNITS.find(([u]) => u === basis)?.[1] || basis).toLowerCase());
  return basis === "units" ? `Top counties, ranked by ${by}` : `Top counties, ranked by ${by}; figure: homes`;
}

/**
 * The year card, at the top of the right panel while the layer is on. `picked` is the county
 * open in the shell (its paired line shows in difference mode).
 */
export function YearCard({ p, picked = "" }) {
  if (p?.status !== "ok") return null;
  const year = yearOf(p);
  const kind = kindOf(p, year);
  const thin = thinCounties(p);
  // A long list of hatched counties folds behind its count, so the card stays short.
  const thinLine = thin.length > 0 && html`<details class="card-sub proj-thin" data-testid="proj-thin">
    <summary><span class="proj-swatch is-thin" aria-hidden="true"></span>${WORDS.thin}: ${thin.length} ${thin.length === 1 ? "county" : "counties"} (list)</summary>
    ${thin.map((c) => c.name).join(", ")}</details>`;
  let body;
  if (kind === "history") {
    const r = (p.history?.state_past || []).find((x) => x.year === year);
    body = html`<p class="proj-big" data-testid="proj-state">${r ? `${r.shown} permitted` : "—"}</p>
      <p class="card-sub">${WORDS.history}</p>`;
  } else if (kind === "diff") {
    const pr = pairOf(p);
    const A = nameOf(p, p.set.a);
    const row = picked && pr?.counties?.find((c) => c.fips === picked);
    const w = row && pairWords(row);
    body = !pr
      ? html`<p class="card-sub" data-testid="proj-no-pair">${p.pairsError || "This pair is not in the export."}</p>`
      : html`
        ${pr.paired
          ? html`<p class="proj-big" data-testid="proj-state">${A} adds more statewide in ${pr.state.shown?.share ?? fmtShare(pr.state.share)} of paired draws</p>
            ${pr.state.shown?.text && html`<p class="card-sub">${pr.state.shown.text}</p>`}`
          : html`<p class="proj-note" data-testid="proj-middles">${WORDS.noPairs}</p>`}
        <p class="card-sub">Difference over ${p.pairs.span} (five-year total); the slider does not change this map.</p>
        ${row && html`<div class="proj-county" data-testid="proj-county-pair">
          <strong>${countyName(p, row.fips)}</strong>
          ${pr.paired
            ? html`<span>${A} adds more here in ${w.share} of paired draws</span><span>Difference: ${w.diff_range}</span>`
            : html`<span>Difference of middles: ${w.diff_p50}</span>`}
        </div>`}`;
  } else {
    const { file } = sourceOf(p);
    const s = seriesOf(p);
    const h = p.index.years.indexOf(year);
    const st = s?.state?.[countKey(p)]?.[h];
    const top = topOf(p, year);
    const lead = p.set.show === "added" ? "Homes added" : "Homes permitted";
    body = html`<p class="proj-big" data-testid="proj-state">${lead} ${p.set.count === "cum" ? "so far" : "this year"}: ${st?.shown?.p50 || "—"}
      ${st && html` <span class="proj-range-text">(likely ${st.shown.range})</span>`}</p>
      ${p.set.count === "cum" && s?.cumulative_formula && html`<details class="proj-how"><summary class="card-sub">How this is computed</summary>
        <p class="card-sub">${s.cumulative_formula}.</p></details>`}
      ${top.length > 0 && html`<div class="proj-top"><h4 class="proj-h" data-testid="proj-top-basis" data-basis=${top.basis}>${topHeading(top.basis, file?.rate_unit, top.title)}</h4>
        <ol data-testid="proj-top">${top.map((r) => html`<li key=${r.fips}><span>${countyName(p, r.fips)}</span> <span class="num">${r.c?.units}</span>${r.rank ? html` <span class="card-sub">· ${r.rank}</span>` : ""}</li>`)}</ol></div>`}
      <p class="card-sub" data-testid="proj-flat">${file?.note}</p>`;
  }
  return html`<section class="card proj-card" aria-labelledby="proj-card-title" data-testid="proj-card" data-kind=${kind}>
    <h3 class="card-title" id="proj-card-title">${year} · ${kind === "history" ? "Homes permitted (history)" : modelLine(p)}</h3>
    ${body}
    ${p.index.backtest?.shown && html`<p class="card-sub proj-sure" data-testid="proj-sure">${p.index.backtest.shown}</p>`}
    ${kind !== "history" && thinLine}
  </section>`;
}

/** The legend body while the layer is on: the classes for the year shown, the hatch, the tract note. */
export function ProjectionKey({ p }) {
  if (p?.status !== "ok") {
    return html`<div class="year-key"><h2 class="key-title" id="map-key-title">Projection</h2>
      <p class="key-hint" role="status">${p?.status === "error" ? p.why : "Loading the projection…"}</p></div>`;
  }
  const year = yearOf(p);
  const kind = kindOf(p, year);
  const A = nameOf(p, p.set.a);
  const B = nameOf(p, p.set.b);
  const rows = kind === "history"
    ? (p.history?.classes || []).map((c) => [c.id, c.label])
    : kind === "diff"
      ? (p.index.classes?.diff || []).map((c) => [c.id, c.label.replace(/^A\b/, A).replace(/^B\b/, B)])
      : (p.index.classes?.[p.set.unit] || []).map((c) => [c.id, c.label]);
  const title = kind === "history"
    ? `${p.history?.title || "Homes permitted per 1,000 homes"}, ${year}`
    : kind === "diff" ? `${A} vs ${B}, ${p.pairs?.span || ""}` : `${modelLine(p)}, ${year}, ${countWords(p)} · ${UNITS.find(([u]) => u === p.set.unit)?.[1] || ""}`;
  const zoomed = mapZoom.value >= TRACT_LEGEND_ZOOM;
  return html`<div class="year-key proj-key" data-testid="proj-key">
    <h2 class="key-title" id="map-key-title">${title}</h2>
    ${kind !== "diff" && html`<${YearTotal} p=${p} year=${year} kind=${kind} />`}
    ${rows.length > 0 && html`<ol class="key-ramp" aria-label=${title}>
      ${rows.map(([id, label], i) => html`<li class="key-step" style=${`--i: ${i}`} key=${id}>
        <span class="key-chip is-static"><span class="key-swatch" style=${`background: var(${DIFF_COLOURS[id] || PROJ_SEQ[id] || "--no-data"})`}></span>
          <span class="key-label"><span class="key-range">${label}</span></span></span>
      </li>`)}
    </ol>`}
    ${kind === "diff" && rows.length === 0 && html`<p class="key-hint" data-testid="proj-no-diff-classes">${WORDS.noDiffClasses}</p>`}
    ${kind !== "history" && thinCounties(p).length > 0 && html`<p class="key-hint"><span class="proj-swatch is-thin" aria-hidden="true"></span>${WORDS.thin}</p>`}
    ${zoomed && html`<p class="key-hint" data-testid="proj-tract-note">${WORDS.tracts}</p>`}
  </div>`;
}

const PROJ_SEQ = { q1: "--seq-2", q2: "--seq-3", q3: "--seq-5", q4: "--seq-6" };

/**
 * The running total in the key: the export's statewide figure for the year in view (projected
 * years: the series in view, "since 2027" or "this year"; past years: the homes permitted that
 * year) and one small bar per projected year, filled up to the year in view. The text is the
 * export's (`state.<count>[h].shown`, `state_past[].shown`; formatted only for a lean file);
 * when it changes, its digits roll to the new text (`Ticker`). The bars' heights are the
 * export's middles as drawing positions; they are hidden from screen readers.
 */
function YearTotal({ p, year, kind }) {
  const s = seriesOf(p);
  const rows = s?.state?.[countKey(p)] || [];
  const h = p.index.years.indexOf(year);
  let lead;
  let text;
  let range = "";
  if (kind === "history") {
    const r = (p.history?.state_past || []).find((x) => x.year === year);
    if (!r) return null;
    lead = `Homes permitted in ${year}`;
    text = r.shown ?? fmtCount(r.units);
  } else {
    const st = rows[h];
    if (!st) return null;
    const y0 = p.index.years[0];
    const span = p.set.count === "cum" && year !== y0 ? `, ${y0} to ${year}` : ` in ${year}`;
    lead = `${p.set.show === "added" ? "Homes added" : "Homes permitted"}${span}`;
    text = st.shown?.p50 ?? fmtCount(st.p50);
    range = st.shown?.range ?? `${fmtCount(st.p10)} to ${fmtCount(st.p90)}`;
  }
  const top = Math.max(1e-9, ...rows.map((r) => (Number.isFinite(r?.p50) ? r.p50 : 0)));
  return html`<div class="proj-total" data-testid="proj-total" data-kind=${kind}>
    <p class="proj-total-lead">${lead}</p>
    <p class="proj-total-line"><${Ticker} text=${text} className="tick proj-total-num" />
      ${range && html` <span class="proj-total-range">likely ${range}</span>`}</p>
    ${rows.length > 0 && html`<ol class="proj-total-bars" aria-hidden="true">
      ${p.index.years.map((y, i) => html`<li key=${y} class=${`proj-total-year ${kind !== "history" && y <= year ? "is-on" : ""} ${y === year ? "is-now" : ""}`}
          style=${`--h: ${Math.max(0.04, (Number.isFinite(rows[i]?.p50) ? rows[i].p50 : 0) / top).toFixed(3)}`}>
        <span class="proj-total-bar"><span class="proj-total-fill"></span></span><span class="proj-total-y">${String(y).slice(2)}</span></li>`)}
    </ol>`}
  </div>`;
}

/** A small diagonal hatch for the Thin counties, drawn once per map. */
function hatchImage() {
  const n = 8;
  const c = document.createElement("canvas");
  c.width = n;
  c.height = n;
  const g = c.getContext("2d");
  g.strokeStyle = token("--text");
  g.globalAlpha = 0.5;
  g.lineWidth = 1.1;
  g.beginPath();
  g.moveTo(0, n);
  g.lineTo(n, 0);
  g.moveTo(-n / 2, n / 2);
  g.lineTo(n / 2, -n / 2);
  g.moveTo(n / 2, n + n / 2);
  g.lineTo(n + n / 2, n / 2);
  g.stroke();
  const img = g.getImageData(0, 0, n, n);
  return { width: n, height: n, data: new Uint8Array(img.data.buffer) };
}

const HATCH_SRC = "proj-thin";
const EMPTY = { type: "FeatureCollection", features: [] };

/**
 * The Thin-evidence hatch on the main map: the outlines of the Thin counties, filled with the
 * hatch, while the layer is on and the year is projected. It writes the hatched ids on the map
 * box (`data-proj-thin`) for the tests.
 */
export function ProjectionHatch({ p, outlines }) {
  const map = mainMap.value;
  const year = p?.status === "ok" ? yearOf(p) : 0;
  const on = p?.status === "ok" && p.index.years.includes(year) && !view3d.value;
  const ids = on ? thinCounties(p).map((c) => c.fips) : [];
  const key = ids.join(",");
  useEffect(() => {
    if (!map) return;
    try {
      if (!map.getSource(HATCH_SRC)) {
        if (!map.hasImage("proj-hatch")) map.addImage("proj-hatch", hatchImage());
        map.addSource(HATCH_SRC, { type: "geojson", data: EMPTY });
        map.addLayer({ id: "proj-hatch", type: "fill", source: HATCH_SRC, paint: { "fill-pattern": "proj-hatch", "fill-opacity": 0.85 } });
      }
      const want = new Set(ids);
      const features = (outlines?.features || []).filter((f) => want.has(String(f.properties?.geoid)));
      map.getSource(HATCH_SRC).setData({ type: "FeatureCollection", features });
      map.getContainer().dataset.projThin = key;
    } catch {
      // A map without a style yet: the next change draws it.
    }
  }, [map, key, outlines]);
  useEffect(() => () => {
    try {
      map?.getSource(HATCH_SRC)?.setData(EMPTY);
      if (map) delete map.getContainer().dataset.projThin;
    } catch {
      // The map is gone.
    }
  }, [map]);
  return null;
}
