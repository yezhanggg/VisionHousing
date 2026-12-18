/**
 * The Results column, explained: every headline number with a picture of its likely range and,
 * one press away, how the engine got it.
 *
 *   `RangeDot`     a slim likely-range bar: a band from P10 to P90 and a dot at P50, on a scale
 *                  the caller gives (shared by every row of one chart, so rows compare). The band
 *                  grows out of the dot when it first shows and glides to a new range; a range
 *                  the engine does not show (not measured) is an empty, hatched track, never a 0.
 *   `DotBand`      rows of reforms on one shared scale: name, the engine's range words, the band
 *                  and dot, and each row's own "How we got this" (the Preview's "Each reform
 *                  alone" and, with the test hooks of the old bars, the Expanded Results tab).
 *                  Rows keep the benchmark order (the order of the left panel's switches), so a
 *                  row never jumps when the state changes and no rank is implied where the
 *                  ranges overlap; the shared scale already shows which reaches furthest.
 *   `Explainer`    "How we got this" (or the caller's `label`: the State headline's "Details"): a
 *                  button (closed by default; Enter or Space opens it) and
 *                  a panel whose height glides open and shut (motion.js `useHeightMorph`). One is
 *                  open at a time in the column; a new state or set of reforms closes it.
 *   `ReformChain`  a reform's own funnel from the run reply (`explanation.funnels.<key>`): each
 *                  step's label, middle value and likely range (range steps carry a band, scaled
 *                  with the other steps of the same unit), then the key assumptions behind the
 *                  steps: label, central value and range, ledger id, evidence class (when the
 *                  reply or the state's ledger carries it) and source. Without a funnel in the
 *                  reply it lists the assumptions only and says so.
 *   `LazyReformChain`  the same for a reform that is not switched on (the five rows): its run
 *                  is read when the panel opens (the run a switch would read anyway).
 *   `BaselineChain`  what the baseline is: the recent yearly permits (the baseline card's own
 *                  years and rule), times the years in the window, the back-tested range, its
 *                  formula, assumption ids and source.
 *   `PackageChain` several reforms: the engine's four steps (each alone added up, minus lots
 *                  counted twice, plus savings that feed another reform, together).
 *   `ChangeChain`  the change against the baseline: homes added and the baseline, each with its
 *                  range, and the engine's formula (worked out draw by draw).
 *
 * Nothing here makes a number. Every figure and word is the run reply's, the baseline card's,
 * the ledger's or the ranking check's; positions on a bar only place the engine's values.
 * Motion keeps the shared rules (css/explain.css, ui/motion.js): transform and opacity only,
 * about 400 ms ease-out, nothing under reduced motion.
 */
import "../../css/explain.css";
import { signal } from "@preact/signals";
import { BENCHMARK_IDS, reformById } from "../content/reforms.js";
import { api, baselineCard } from "../lib/api.js";
import { runKeep, useJson, useRun } from "../lib/data.js";
import { html, useId, useRef, useState } from "../lib/html.js";
import { hrefFor, scenario } from "../state/store.js";
import { scaleOf, Status } from "./bits.js";
import { About } from "./charts.js";
import { classWords, EvidenceMark } from "./evidence-legend.js";
import { Gap } from "./gap.js";
import { Icon } from "./icons.js";
import { Ticker, useHeightMorph } from "./motion.js";
import { splitFirst } from "./preview.js";
import { methodJump } from "./spine.js";
import { hiddenView, viewText } from "./tod-status.js";

/* ------------------------------------------------------------------ small readers */

const NONE = { scope: "", id: "" };

/** The one open explainer in the column: {scope, id}; `scope` is the scenario it opened in. */
export const openExplainer = signal(NONE);

/** "P10 to P90" in the engine's words, or "". */
export const rangeWords = (sh) => (sh?.p10 !== undefined && sh?.p90 !== undefined ? `${sh.p10} to ${sh.p90}` : "");

/** What a reform measured and found to add none shows: never "0 to 0" (Maine's TOD, say). */
export const MEASURED_ZERO = "0 (measured)";

/** A shown record (not hidden) whose likely range and middle are all exactly 0. */
export const measuredZero = (n) => Boolean(n) && n.p10 === 0 && n.p50 === 0 && n.p90 === 0;

const fin = (v) => Number.isFinite(v);

/** A record has a drawable range (numbers for P10 and P90). */
const hasRange = (n) => Boolean(n) && fin(n.p10) && fin(n.p90);

/** The name of a reform for people. */
const nameOf = (k, run = null) => reformById(k)?.name || run?.reform_results?.[k]?.title || k;

/** Open the Methods page at the Assumption Ledger. */
function toLedger() {
  methodJump.value = "ledger";
}

/* ------------------------------------------------------------------ the range bar */

/**
 * A slim likely-range bar on the scale `lo`..`hi`: band P10 to P90, dot at P50. `i` staggers the
 * entry in a list. `hidden`: the engine shows no range (an empty, hatched track). `decorative`:
 * the words are beside it already (a row's text), so the drawing is hidden from screen readers.
 * `ig`: the hooks the Results tab's checks read (`.hbar-track`, `.hbar-fill` with `--w`, the
 * middle's share of the scale; 0 when hidden).
 */
export function RangeDot({ n = null, lo = 0, hi = 0, label = "", i = 0, hidden = false, decorative = false, ig = false, tone = "" }) {
  const ok = !hidden && hasRange(n) && hi > lo;
  const pct = (v) => (100 * (Math.min(hi, Math.max(lo, v)) - lo)) / (hi - lo);
  const left = ok ? pct(Math.min(n.p10, n.p90)) : 0;
  const width = ok ? Math.max(0.8, pct(Math.max(n.p10, n.p90)) - left) : 0;
  const mid = ok && fin(n.p50) ? pct(n.p50) : null;
  const sh = n?.shown || {};
  const words = hidden ? "not measured" : measuredZero(n) ? MEASURED_ZERO : ok ? `likely ${rangeWords(sh)}${sh.p50 ? `, middle ${sh.p50}` : ""}` : "range not available";
  // The middle's share of the scale's top (the old bars' `--w`), for the Results tab's checks.
  const share = ok && fin(n.p50) && hi > 0 ? n.p50 / hi : 0;
  const cls = `xb ${tone ? `is-${tone}` : ""} ${hidden ? "is-hatched" : ""} ${ig ? `hbar-track ${hidden ? "is-hatched" : ""}` : ""}`;
  return html`<span class=${cls} style=${`--i: ${Math.min(i, 8)}`}
      role=${decorative ? undefined : "img"} aria-hidden=${decorative ? "true" : undefined}
      aria-label=${decorative ? undefined : `${label}: ${words}`}>
    <span class="xb-track"></span>
    ${lo < 0 && hi > 0 && html`<span class="xb-zero" style=${`--x: ${pct(0).toFixed(2)}`}></span>`}
    ${ok &&
    html`<span class="xb-grow" style=${`--o: ${(mid ?? left).toFixed(2)}%`}>
      <span class="xb-band" style=${`--l: ${left.toFixed(2)}; --w: ${width.toFixed(2)}`}></span>
    </span>`}
    ${ok && mid !== null && html`<span class="xb-dot" style=${`--x: ${mid.toFixed(2)}`}></span>`}
    ${ig && html`<span class="hbar-fill xb-w" style=${`--w: ${(hidden ? 0 : Math.max(0, Math.min(1, share))).toFixed(4)}`}></span>`}
  </span>`;
}

/** The chart key: what the dot and the band stand for. */
export function DotKey() {
  return html`<p class="xb-key" aria-hidden="true">
    <span class="xb-key-item"><span class="xb-key-dot"></span>middle</span>
    <span class="xb-key-item"><span class="xb-key-band"></span>likely range</span>
  </p>`;
}

/* ------------------------------------------------------------------ the explainer */

/**
 * "How we got this": closed by default; one open at a time in the column. `render` draws the
 * panel (called only while it is open). With `lead` (a row's own content) the button is a
 * small "i" at the row's end and the panel opens under the whole row.
 */
export function Explainer({ id, title, render, lead = null, label = "How we got this", testid = "explainer" }) {
  const scope = runKeep(scenario.value);
  const cur = openExplainer.value;
  const open = cur.scope === scope && cur.id === id;
  const box = useRef(null);
  const button = useRef(null);
  const pid = `xp-${useId()}`;
  useHeightMorph(box, open ? "open" : "shut");
  const toggle = () => {
    openExplainer.value = open ? NONE : { scope, id };
  };
  const onKey = (e) => {
    if (e.key !== "Escape" || !open) return;
    e.stopPropagation();
    openExplainer.value = NONE;
    button.current?.focus();
  };
  const name = `${label}: ${title}`;
  const btn = html`<button type="button" ref=${button} class=${`xp-toggle ${lead ? "is-icon" : ""}`} data-testid="xp-toggle"
      aria-expanded=${open ? "true" : "false"} aria-controls=${pid} aria-label=${name}
      title=${lead ? name : undefined} onClick=${toggle}>
    ${lead
      ? html`<${Icon} name="info" size=${16} />`
      : html`<span class="xp-i" aria-hidden="true">i</span><span class="xp-label">${label}</span><span class="xp-chev"><${Icon} name="chevronDown" size=${14} /></span>`}
  </button>`;
  return html`<div class=${`xp ${open ? "is-open" : ""} ${lead ? "has-lead" : ""}`} ref=${box} onKeyDown=${onKey}
      data-testid=${testid} data-explain=${id}>
    ${lead ? html`<div class="xp-line">${lead}${btn}</div>` : btn}
    <div class="xp-panel" id=${pid} role="region" aria-label=${name} hidden=${!open}>
      ${open && render()}
    </div>
  </div>`;
}

/* ------------------------------------------------------------------ evidence and sources */

/** The state's ledger rows by id (read only once a panel is open; the export's own file). */
function useLedger(state) {
  const reply = useJson(state ? `ledger:${state}` : "", () => api.ledger({ state }));
  const rows = reply.data?.parameters || [];
  const byId = {};
  for (const r of rows) byId[r.id] = r;
  return { byId, words: classWords(rows) };
}

/** The evidence class of an input: the state's ledger row, else the run's top-driver labels. */
function classOf(id, ledger, run, k) {
  const row = ledger.byId[id];
  if (row?.evidence_class) return row.evidence_class;
  const top = run?.evidence?.reforms?.[k]?.evidence_mix?.top_inputs || [];
  return top.find((t) => t.parameter === id)?.evidence_class || "";
}

/** The first source of an input, as the engine or the ledger cites it. */
function sourceOf(a, run, row) {
  const sid = a?.source_ids?.[0];
  const src = sid ? run?.explanation?.sources?.[sid] : null;
  if (src?.citation) return { text: src.citation, url: src.url || "", more: (a.source_ids?.length || 1) - 1 };
  const r = row?.source?.[0];
  return r?.citation ? { text: r.citation, url: r.url || "", more: (row.source.length || 1) - 1 } : null;
}

/** The class mark and label, when the reply or ledger carries a class. */
function ClassTag({ cls, words }) {
  if (!cls) return null;
  return html`<span class="xs-class" data-class=${cls} title=${words[cls]?.meaning || undefined}>
    <${EvidenceMark} cls=${cls} />${words[cls]?.label || cls}</span>`;
}

/** One key assumption: its words, central value and range, id, evidence class and source. */
function InputRow({ id, step, head = -1, run, k, ledger }) {
  const a = run?.explanation?.assumptions?.[id];
  const row = ledger.byId[id];
  const label = a?.label || row?.label || id;
  const sh = a?.shown || {};
  const fixed = (a?.shape || row?.shape) === "fixed" || (a && a.low === a.high);
  const cls = classOf(id, ledger, run, k);
  const src = sourceOf(a, run, row);
  return html`<li class="xs-in" data-assumption=${id}>
    <p class="xs-in-top">
      ${step !== null && step !== undefined &&
      html`<span class="xs-in-step" title=${step === head ? "Used from the last step" : `Used from step ${step + 1}`}>${step === head ? "=" : step + 1}</span>`}
      <span class="xs-in-label">${label}</span>
    </p>
    <p class="xs-in-val">
      ${sh.central && html`<strong>${sh.central}</strong>`}
      ${sh.central && html`<span class="xs-in-range">${fixed ? "fixed" : `range ${sh.low} to ${sh.high}`}</span>`}
    </p>
    <p class="xs-in-meta"><code class="xs-id">${id}</code><${ClassTag} cls=${cls} words=${ledger.words} /></p>
    ${src && html`<p class="xs-in-src" title=${src.text}>Source: ${src.url && /^https?:/.test(src.url)
      ? html`<a href=${src.url} target="_blank" rel="noopener noreferrer">${src.text}<span class="visually-hidden"> (opens in a new tab)</span></a>`
      : src.text}${src.more > 0 ? ` (+${src.more})` : ""}</p>`}
  </li>`;
}

/* ------------------------------------------------------------------ a reform's chain */

/** The step at which each assumption id first enters the chain (step index), from the step records. */
function firstSteps(steps, nums) {
  const at = new Map();
  steps.forEach((s, i) => {
    for (const a of nums[s.ref]?.assumptions || []) if (!at.has(a.id)) at.set(a.id, i);
  });
  return at;
}

/**
 * The key assumptions of a reform: its top drivers when the reply ranks them (biggest effect
 * first), else one uncertain input per step in step order (an input whose range is not a single
 * value), then the rest in the engine's order. At most `n`.
 */
export function keyInputs(run, k, steps, n = 3) {
  const e = run?.explanation || {};
  const A = e.assumptions || {};
  const nums = e.numbers || {};
  const at = firstSteps(steps, nums);
  const head = nums[`reform_results.${k}.added`]?.assumptions || [];
  const all = [...new Set([...at.keys(), ...head.map((a) => a.id)])].filter((id) => !id.startsWith("explain."));
  const drivers = (e.drivers?.[k]?.items || []).map((d) => d.parameter).filter((id) => A[id]);
  if (drivers.length) return { ids: drivers.slice(0, n), at, total: all.length, ranked: true };
  const uncertain = (id) => A[id] && A[id].low !== A[id].high && A[id].shape !== "fixed";
  const picks = [];
  const used = new Set();
  steps.forEach((_, i) => {
    if (picks.length >= n) return;
    const id = all.find((x) => at.get(x) === i && uncertain(x) && !used.has(x));
    if (id) {
      picks.push(id);
      used.add(id);
    }
  });
  for (const id of all) {
    if (picks.length >= n) break;
    if (!used.has(id) && uncertain(id)) {
      picks.push(id);
      used.add(id);
    }
  }
  return { ids: picks, at, total: all.length, ranked: false };
}

/** Steps shown at once before "Show all steps" (long central chains: fees, parking). */
const SHORT_CHAIN = 7;

/** One step of a chain: label, middle value; a range step adds its band and its range words. */
function Step({ s, i, scale, head }) {
  const sh = s.shown || {};
  const range = s.kind === "range" && hasRange(s);
  const mid = range ? sh.p50 : sh.value ?? sh.p50;
  const [lo, hi] = scale || [0, 0];
  return html`<li class=${`xs-step ${head ? "is-head" : ""} ${range ? "is-range" : "is-central"}`} style=${`--i: ${Math.min(i, 8)}`} data-ref=${s.ref}>
    <span class="xs-n" aria-hidden="true">${head ? "=" : i + 1}</span>
    <div class="xs-body">
      <p class="xs-top"><span class="xs-label" title=${s.meaning?.text || undefined}>${s.label?.text || s.ref}</span>
        ${mid && html`<strong class="xs-val xb-num">${mid}</strong>`}</p>
      ${s.meaning?.text && html`<span class="visually-hidden">${s.meaning.text}</span>`}
      ${range &&
      html`<p class="xs-range"><${RangeDot} n=${s} lo=${lo} hi=${hi} i=${i} decorative=${true} tone=${head ? "head" : ""} />
        <span class="xs-rtext">${rangeWords(sh)}</span></p>`}
    </div>
  </li>`;
}

/** Each unit's shared scale over the range steps (lots with lots, homes with homes). */
function unitScales(steps) {
  const by = {};
  for (const s of steps) if (s.kind === "range" && hasRange(s)) (by[s.unit || ""] ||= []).push(s);
  return Object.fromEntries(Object.entries(by).map(([u, list]) => [u, scaleOf(list)]));
}

/**
 * A reform's chain from a run reply. `state` is the state whose ledger gives the evidence
 * classes; the panel reads it once (the export's own file, or GET /ledger?state=).
 */
export function ReformChain({ run, k, state }) {
  const ledger = useLedger(state);
  const e = run?.explanation;
  const f = e?.funnels?.[k];
  const steps = (f?.steps || []).filter((s) => s.shown);
  const hidden = hiddenView(run, k);
  const picked = keyInputs(run, k, steps);
  const head = steps.findIndex((s) => s.headline);
  const scales = unitScales(steps);
  return html`<div class="xs" data-reform=${k}>
    ${hidden && html`<p class="xs-note" data-testid="xs-not-measured">${viewText(hidden)}</p>`}
    ${!hidden && steps.length > 0 && html`<${StepList} steps=${steps} head=${head} scales=${scales} central=${f.central_only} />`}
    ${!hidden && !steps.length && html`<p class="xs-note"><${Gap} kind="unknown">no funnel in the engine's reply for this reform; its assumptions follow<//></p>`}
    ${picked.ids.length > 0 &&
    html`<p class="xs-sub">${picked.ranked ? "Key assumptions, biggest effect first" : "Key assumptions behind the steps"}</p>
      <ul class="xs-ins">${picked.ids.map((id) => html`<${InputRow} key=${id} id=${id} step=${!hidden && picked.at.has(id) ? picked.at.get(id) : null} head=${head} run=${run} k=${k} ledger=${ledger} />`)}</ul>`}
    ${run?.evidence?.reforms?.[k]?.range_tag &&
    html`<p class="xs-kind" title=${run.evidence.reforms[k].range_words || undefined}>Likely range: ${run.evidence.reforms[k].range_tag}</p>`}
    <p class="xs-links">
      <a href=${hrefFor("reform", k)}>Funnel and drivers<${Icon} name="chevronRight" size=${13} /></a>
      <a href=${hrefFor("method")} onClick=${toLedger}>Assumption Ledger<${Icon} name="chevronRight" size=${13} /></a>
      ${picked.total > picked.ids.length && html`<span class="xs-count">${picked.total} assumptions in this result</span>`}
    </p>
  </div>`;
}

/** The steps, with a long central chain folded to its first two and last three. */
function StepList({ steps, head, scales, central }) {
  const [more, setMore] = useState(false);
  const long = steps.length > SHORT_CHAIN && !more;
  const shown = long ? [...steps.slice(0, 2).map((s, i) => [s, i]), null, ...steps.slice(-3).map((s, j) => [s, steps.length - 3 + j])] : steps.map((s, i) => [s, i]);
  // The headline row's own words say how its range is made; the first sentence is enough here.
  const note = central ? splitFirst(steps[head]?.meaning?.text || "")[0] : "";
  return html`<ol class="xs-steps" data-testid="xs-steps">
      ${shown.map((x) =>
        x
          ? html`<${Step} key=${x[0].ref} s=${x[0]} i=${x[1]} head=${x[1] === head} scale=${scales[x[0].unit || ""]} />`
          : html`<li class="xs-more" key="more"><button type="button" class="xs-more-btn" onClick=${() => setMore(true)}>
              Show all ${steps.length} steps</button></li>`,
      )}
    </ol>
    ${central && note && html`<p class="xs-note">${head === steps.length - 1 ? "Steps before the last use central values; the last row is the likely range. " : ""}${note}</p>`}`;
}

/** The chain of a reform that is not switched on: its own run is read when the panel opens. */
export function LazyReformChain({ state, k }) {
  const run = useRun({ state, reforms: [k], overrides: {} });
  if (!run.data) {
    return html`<div class="xs-wait"><${Status} state=${run} what="how this was worked out" lines=${3}>Reading how ${nameOf(k)} was worked out…<//></div>`;
  }
  return html`<${ReformChain} run=${run.data} k=${k} state=${state} />`;
}

/* ------------------------------------------------------------------ the baseline */

/** Permits per year (the baseline card's own years), the rule's years lit. */
function YearCols({ card }) {
  const years = Object.entries(card?.annual || {}).filter(([, v]) => fin(v)).sort((a, b) => Number(a[0]) - Number(b[0]));
  if (!years.length) return null;
  const top = Math.max(...years.map(([, v]) => v)) || 1;
  const [a, b] = card.historical_years?.level_years || [];
  const lit = (y) => fin(a) && fin(b) && Number(y) >= a && Number(y) <= b;
  const words = years.map(([y, v]) => `${y} ${Number(v).toLocaleString("en-US")}`).join(", ");
  return html`<div class="xy" role="img" aria-label=${`Homes permitted per year: ${words}. The rule uses ${card.rule_text || "the lit years"}.`}>
    ${years.map(([y, v], i) => html`<span class=${`xy-col ${lit(y) ? "is-lit" : ""}`} key=${y} style=${`--i: ${i}`}>
      <span class="xy-bar" style=${`--h: ${(v / top).toFixed(4)}`}></span>
      <span class="xy-year">${y}</span>
    </span>`)}
  </div>`;
}

/**
 * The baseline card's formula in plain words, with the formula's own numbers (nothing is
 * recomputed): "5 years × average of 2023–2025 permits (a, b, c) = total". When the column's
 * rounded middle is within 1% of that total, "≈ middle" follows, so the two figures meet.
 * Returns null when the formula is not in the card's usual shape (then only the formula shows).
 */
export function plainFormula(formula, shown) {
  const m = /^state component = (\d+) x mean of (\d{4})-(\d{4}) state units = \d+ x \(([^)]*)\) \/ \d+ = ([\d,]+) units/.exec(formula || "");
  if (!m) return null;
  const [, k, a, b, list, total] = m;
  const vals = list.split("+").map((v) => v.trim()).filter(Boolean);
  const t = Number(total.replace(/,/g, ""));
  const shownNum = Number(String(shown || "").replace(/[^\d.]/g, ""));
  const near = fin(t) && fin(shownNum) && shownNum > 0 && shownNum !== t && Math.abs(shownNum - t) / t < 0.01;
  const unit = near ? ` ≈ ${String(shown).trim()}` : " homes";
  return `${k} years × average of ${a}–${b} permits (${vals.join(", ")}) = ${total}${unit}`;
}

/**
 * An engine formula kept one press away: `plain` (words) shows; "Show formula" opens the
 * engine's own text on a plain panel. Without `plain` the formula sits behind the same toggle.
 */
export function Formula({ text, plain = null, testid = "xs-formula" }) {
  const [open, setOpen] = useState(false);
  const id = `xf-${useId()}`;
  if (!text) return null;
  return html`<div class="xs-fx" data-testid=${testid}>
    ${plain && html`<p class="xs-plain">${plain}</p>`}
    <button type="button" class="xs-fx-btn" aria-expanded=${open ? "true" : "false"} aria-controls=${id} onClick=${() => setOpen(!open)}>
      ${open ? "Hide formula" : "Show formula"}<${Icon} name="chevronRight" size=${12} />
    </button>
    <p class="xs-formula" id=${id} hidden=${!open}>${text}</p>
  </div>`;
}

/**
 * The baseline: homes permitted in the window under current law. Its steps come from the
 * baseline card (the recent yearly level and its rule, the window, the formula) and the run's
 * baseline record (middle, range, assumption ids, sources).
 */
export function BaselineChain({ run, state }) {
  const reply = useJson(`baseline-card:${state}`, () => baselineCard(state));
  const e = run?.explanation || {};
  const n = e.numbers?.baseline;
  const head = (e.headline?.numbers || []).find((x) => x.key === "baseline");
  const card = reply.data;
  const span = e.span || "";
  const sh = n?.shown || head?.shown || {};
  const horizon = e.assumptions?.["baseline.horizon_years"]?.shown?.central;
  const tag = run?.evidence?.baseline;
  const ids = card?.assumption_ids?.length ? card.assumption_ids : (n?.assumptions || []).map((a) => a.id);
  const srcIds = card?.sources?.length ? card.sources : n?.source_ids || [];
  const srcs = srcIds.map((id) => e.sources?.[id]).filter(Boolean);
  const [lo, hi] = scaleOf([n || head]);
  return html`<div class="xs" data-reform="baseline">
    <p class="xs-what">Homes permitted ${span} under current law, with no reform switched on.</p>
    ${reply.loading && html`<div class="xs-wait"><${Status} state=${reply} what="the baseline card" lines=${2} /></div>`}
    <ol class="xs-steps">
      ${card?.rule_text &&
      html`<li class="xs-step is-central" style="--i: 0">
        <span class="xs-n" aria-hidden="true">1</span>
        <div class="xs-body">
          <p class="xs-top"><span class="xs-label">Recent permits a year</span></p>
          <${YearCols} card=${card} />
          <p class="xs-cap">Rule: ${card.rule_text}</p>
        </div>
      </li>`}
      <li class="xs-step is-central" style="--i: 1">
        <span class="xs-n" aria-hidden="true">${card?.rule_text ? 2 : 1}</span>
        <div class="xs-body">
          <p class="xs-top"><span class="xs-label">${card?.rule_text && horizon ? `× ${horizon}, ${span}` : `Middle, ${span}`}</span>
            ${sh.p50 && html`<strong class="xs-val xb-num">${sh.p50}</strong>`}</p>
          ${card?.rule_text && horizon && html`<p class="xs-cap">middle</p>`}
          ${card?.formula && html`<${Formula} text=${card.formula} plain=${plainFormula(card.formula, sh.p50)} />`}
        </div>
      </li>
      <li class="xs-step is-range is-head" style="--i: 2">
        <span class="xs-n" aria-hidden="true">=</span>
        <div class="xs-body">
          <p class="xs-top"><span class="xs-label">${tag?.range_tag ? tag.range_tag[0].toUpperCase() + tag.range_tag.slice(1) : "Range from past back-tests"}</span></p>
          <p class="xs-range"><${RangeDot} n=${n || head} lo=${lo} hi=${hi} decorative=${true} tone="head" />
            <span class="xs-rtext">${rangeWords(sh)}</span></p>
          ${(tag?.range_words || head?.label?.text) && html`<p class="xs-cap">${tag?.range_words || head.label.text}</p>`}
        </div>
      </li>
    </ol>
    ${ids.length > 0 && html`<p class="xs-ids"><span>Assumption ids:</span> ${ids.map((id, i) => html`${i ? " " : ""}<code class="xs-id">${id}</code>`)}</p>`}
    ${srcs.length > 0
      ? html`<p class="xs-in-src" title=${srcs.map((x) => x.citation).join("; ")}>Source: ${srcs[0].citation}${srcs.length > 1 ? ` (+${srcs.length - 1})` : ""}</p>`
      : srcIds.length > 0 &&
        html`<p class="xs-in-src">Source: <code class="xs-id">${srcIds[0]}</code>${card?.data_release?.vintage ? ` · ${card.data_release.vintage}` : ""}${card?.data_release?.release_date ? `, posted ${card.data_release.release_date}` : ""}</p>`}
    <p class="xs-links"><a href=${hrefFor("method")} onClick=${() => (methodJump.value = "baseline-card")}>The full baseline card<${Icon} name="chevronRight" size=${13} /></a></p>
  </div>`;
}

/* ------------------------------------------------------------------ several reforms */

const SIGN = { start: "", minus: "−", plus: "+", total: "=" };

/** How the reforms on add up: the engine's four steps, each with its likely range (and mean). */
export function PackageChain({ run }) {
  const w = run?.explanation?.waterfall;
  const steps = (w?.steps || []).filter((s) => s.shown);
  if (steps.length < 2) return html`<p class="xs-note"><${Gap} kind="unknown">no package steps in the engine's reply<//></p>`;
  const [lo, hi] = scaleOf(steps.filter(hasRange));
  const tag = run?.evidence?.package;
  return html`<div class="xs" data-reform="package">
    <p class="xs-what">Each reform is run alone, then together; lots two reforms reach are counted once.</p>
    <ol class="xs-steps">
      ${steps.map((s, i) => html`<li class=${`xs-step is-range ${s.kind === "total" ? "is-head" : ""}`} key=${s.ref} style=${`--i: ${i}`}>
        <span class="xs-n" aria-hidden="true">${SIGN[s.kind] ?? ""}</span>
        <div class="xs-body">
          <p class="xs-top"><span class="xs-label">${s.label.text}</span>${s.shown.p50 && html`<strong class="xs-val xb-num">${s.shown.p50}</strong>`}</p>
          <p class="xs-range"><${RangeDot} n=${s} lo=${lo} hi=${hi} i=${i} decorative=${true} tone=${s.kind === "total" ? "head" : ""} />
            <span class="xs-rtext">${rangeWords(s.shown)}</span></p>
          ${s.mean_shown && html`<p class="xs-cap">mean ${s.mean_shown}</p>`}
        </div>
      </li>`)}
    </ol>
    ${w.text?.text && html`<p class="xs-note">${w.text.text}</p>`}
    ${tag?.range_tag && html`<p class="xs-kind" title=${tag.range_words || undefined}>Likely range: ${tag.range_tag}</p>`}
    <p class="xs-links"><a href=${hrefFor("compare")}>Compare the reforms<${Icon} name="chevronRight" size=${13} /></a></p>
  </div>`;
}

/* ------------------------------------------------------------------ the change */

/** The change against the baseline: the two ranges it divides and the engine's formula. */
export function ChangeChain({ run }) {
  const e = run?.explanation || {};
  const heads = Object.fromEntries((e.headline?.numbers || []).map((x) => [x.key, x]));
  const pct = e.numbers?.[heads.pct_change?.ref] || heads.pct_change;
  const rows = [
    ["Homes added", heads.added],
    ["÷ Baseline", heads.baseline],
    ["= Change", heads.pct_change],
  ].filter(([, x]) => x?.shown);
  return html`<div class="xs" data-reform="change">
    <p class="xs-what">In each simulated draw, the homes added are divided by that draw's baseline; the likely range is read across all the draws.</p>
    <ol class="xs-steps">
      ${rows.map(([label, x], i) => {
        const [lo, hi] = scaleOf([x]);
        return html`<li class=${`xs-step is-range ${i === rows.length - 1 ? "is-head" : ""}`} style=${`--i: ${i}`}>
          <span class="xs-n" aria-hidden="true">${i + 1}</span>
          <div class="xs-body">
            <p class="xs-top"><span class="xs-label">${label}</span><strong class="xs-val xb-num">${x.shown.p50}</strong></p>
            <p class="xs-range"><${RangeDot} n=${x} lo=${lo} hi=${hi} i=${i} decorative=${true} tone=${i === rows.length - 1 ? "head" : ""} />
              <span class="xs-rtext">${rangeWords(x.shown)}</span></p>
          </div>
        </li>`;
      })}
    </ol>
    ${pct?.formula && html`<${Formula} text=${pct.formula} />`}
  </div>`;
}

/* ------------------------------------------------------------------ reforms on one scale */

/**
 * Rows of reforms on one shared scale. `rows`: [{key, name, n, text, hidden, wait}] where `n`
 * is the record (p10/p50/p90 and `shown`), `text` the engine's range words, `hidden` true for a
 * reform with no statewide range, `wait` a gap while its range is read. `explain(key)` draws a
 * row's panel. `ig` adds the Results tab's hooks (`data-part="by-reform"`, `.ig-row`,
 * `.hbar-value`, `.hbar-track`, `.hbar-fill`).
 */
export function DotBand({ rows, explain = null, ig = false, label = "Each reform alone" }) {
  const [lo, hi] = scaleOf(rows.filter((r) => !r.hidden && hasRange(r.n)).map((r) => r.n));
  return html`<ol class=${`xb-rows ${ig ? "hbars" : ""}`} data-part=${ig ? "by-reform" : undefined} aria-label=${label}>
    ${rows.map((r, i) => {
      const main = html`<div class=${`xb-main ${ig ? "hbar-btn" : ""}`}>
        <span class=${`xb-name ${ig ? "hbar-label" : ""}`}>${r.name}</span>
        <span class=${`xb-text ${ig ? "hbar-value" : ""}`} data-testid=${ig ? "reform-value" : "xb-text"}>${r.wait || html`<${Ticker} text=${r.text} />`}</span>
        <span class="xb-lane"><${RangeDot} n=${r.n} lo=${lo} hi=${hi} i=${i} hidden=${r.hidden} ig=${ig}
          label=${r.name} decorative=${true} /></span>
      </div>`;
      return html`<li class=${`xb-row ${ig ? `hbar ig-row ${r.hidden ? "is-hidden" : ""}` : ""} ${r.hidden ? "is-hidden" : ""}`} key=${r.key} data-reform=${r.key} style=${`--i: ${Math.min(i, 8)}`}>
        ${explain ? html`<${Explainer} id=${`reform:${r.key}`} title=${r.name} lead=${main} render=${() => explain(r.key)} />` : main}
      </li>`;
    })}
  </ol>`;
}

/** A reform's row record from a run: its added homes, or its hidden view. */
export function reformRow(run, k) {
  const n = run?.explanation?.numbers?.[`reform_results.${k}.added`];
  const off = hiddenView(run, k);
  const name = nameOf(k, run);
  if (off) return { key: k, name, n: null, text: off.hidden_word || off.not_shown, hidden: true };
  return n?.shown ? { key: k, name, n, text: measuredZero(n) ? MEASURED_ZERO : rangeWords(n.shown), hidden: false } : null;
}

/** Each reform switched on, run alone, as dot-and-band rows with their own explainers. */
export function EachAlone({ run, reforms, state, ig = false }) {
  // The benchmark order (the left panel's), then any other scenario in the order switched on.
  const at = (k) => (BENCHMARK_IDS.includes(k) ? BENCHMARK_IDS.indexOf(k) : BENCHMARK_IDS.length);
  const order = reforms.map((k, i) => [k, i]).sort((a, b) => at(a[0]) - at(b[0]) || a[1] - b[1]).map(([k]) => k);
  const rows = order.map((k) => reformRow(run, k)).filter(Boolean);
  if (rows.length < 2) return null;
  return html`<section class=${`xb-card ${ig ? "ig-bars" : "pv-card"}`} data-testid="each-alone">
    <p class=${ig ? "xb-title" : "pv-label"}>Each reform alone: homes added</p>
    <${DotKey} />
    <${DotBand} rows=${rows} ig=${ig} explain=${(k) => html`<${ReformChain} run=${run} k=${k} state=${state} />`} />
    <${About} label="Why these do not add up">
      <p>Reforms that reach the same lots overlap, so these do not add up to the package. The dot is each reform's middle estimate and the band its likely range, on one scale.</p>
    <//>
  </section>`;
}
