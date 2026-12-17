/**
 * Mode 3, Compare: opened from "Compare with other reforms" beside Story (ui/compare-menu.js),
 * not a tab. It compares the reforms the address names (`#/compare/<ids>`, the reforms switched
 * on plus the ones ticked in that menu) or, with none named (`#/compare`, older links), every
 * reform offered here: the five benchmarks and, in Pennsylvania, its bills. Every row is a saved
 * result (each benchmark alone inside the five-reform run, each bill's own run), so no choice
 * starts an engine run. The parts about all five together (their likely range, how they add up,
 * the engine's sentence, More comparisons) show only while all five are compared. The map
 * shades the counties by all five reforms together.
 *   left panel   the shared left panel (ui/controls.js). The reforms switched on are marked in
 *                the bars.
 *   right panel  "Back to <the reforms on>" (the reform's results tab), one headline, "Which
 *                reform adds the most homes?", then one message per card:
 *                  - Each reform alone: likely-range bars on one scale (short names; a status
 *                    tag such as a bill that did not pass sits on its own line), with a key,
 *                    then the top two (`PairLine`): a split bar of how often the leader adds
 *                    more, and one or two plain points (first, so all five bars are in view
 *                    at 1280 x 720);
 *                  - All five reforms together: the likely range (the waterfall's total);
 *                The short view (the default) stops after the bars with "Expand"
 *                (ui/preview.js `LookMore`); pressed, the full detail opens under it in the
 *                same panel (the panel keeps its width), all of it, one level (no fold inside
 *                Expand, so one "Show less" at its end and the button at its top close it):
 *                  - How the five add up: the package waterfall (each reform alone added up,
 *                    minus lots counted twice, plus savings that feed another reform, equals
 *                    all five together);
 *                  - the top two in detail (other ADU counts, what would reverse the order,
 *                    where it flips, the ranking test), the engine's sentence and the
 *                    waterfall's own words, the table with its CSV, "More comparisons"
 *                    (ui/comparisons.js, a card worked out only when opened) and "Budget and
 *                    target (ADUs)" (ui/budget-target.js; the ADU Decision tab's link opens it,
 *                    and Expand with it). A picked county opens in the right panel instead.
 *
 * The top two (`PairLine`) read the server's paired win-share records (the ranking part's
 * `pairs[]`, on the headline permit scope, or `pairs[].by_scope.<scope>`): the plain point is
 * built from the record's `share_text` and `near_tie` only; the server's own sentence
 * (`pairs[].text`) is in Expand. A reform not measured statewide
 * (`reform_results.<k>.not_measured`, `comparisons.ranking.not_measured`) carries the label
 * "not measured" in the bars and the table, is never the "Most" chip or one of the pair, and
 * its mark is said under the split bar.
 *
 * Data: one POST /run of the five benchmark reforms together (each reform is also run alone
 * inside it) and, for Pennsylvania, one run per state bill (a bill reaches the same lots as
 * the ADU reform, so it cannot join the package). The table is the text twin of the bars:
 * same rows, same order, same engine text. GET /states/ST/comparisons?part=ranking feeds the
 * top two; the folded cards ask ?part=interactions as well (static: only when exported).
 */
import { GapMark } from "../ui/gap.js";
import { BENCHMARK_IDS, BILL_STATUS, REFORMS, reformById, reformsFor } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { learn, numberOf, useJson, useMap, useRun } from "../lib/data.js";
import { api, onSlowTry, runBody, slowKey, slowTry, slowWords } from "../lib/api.js";
import { downloadCsv } from "../lib/exports.js";
import "../../css/look.css";
import "../../css/compare.css";
import { signal } from "@preact/signals";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { useMemo } from "preact/hooks";
import { lookMore, route, scenario, setLookMore } from "../state/store.js";
import { compareSet } from "../ui/compare-menu.js";
import { answerTab, tabLink } from "../ui/controls.js";
import { RangeBar, scaleOf, Status } from "../ui/bits.js";
import { CountyPanel } from "../ui/county-panel.js";
import { Dock, ResultActions } from "../ui/dock.js";
import { LookMore, scrollInPanel } from "../ui/preview.js";
import { Ticker, useGrow } from "../ui/motion.js";
import { Icon } from "../ui/icons.js";
import { MEASURED_ZERO, measuredZero } from "../ui/explain.js";
import { Num, Term } from "../ui/popover.js";
import { ComparisonFold, InteractionWaterfall, RankingStability, useComparison } from "../ui/comparisons.js";
import { BudgetFold, budgetOpen } from "../ui/budget-target.js";
import { PackageNotes, statusView } from "../ui/tod-status.js";
import { TinyMap } from "../ui/tiny-map.js";
import { WhenNear } from "../ui/answer-lines.js";
import { classesFor, MAP_COLOURS } from "../ui/map.js";

const BILL_IDS = REFORMS.filter((r) => r.group === "bill").map((r) => r.id);

/**
 * The time-limit retry a scenario's run is on (lib/api.js `slowTry`): 0 while it runs on its
 * first ask, n (1 to 6) once the back end's time limit passed and it waits to ask again.
 * It is the same request `useRun` makes (the same body), so the words follow that run.
 */
function useSlowTry(sc, skip = false) {
  const key = skip ? "" : slowKey("/run", runBody(sc, { explain: true, drivers: false }));
  const [n, setN] = useState(() => (key ? slowTry(key) : 0));
  useEffect(() => {
    setN(key ? slowTry(key) : 0);
    if (!key) return undefined;
    return onSlowTry((k, v) => k === key && setN(v));
  }, [key]);
  return n;
}

/**
 * A reform's "not measured" mark ({label, reason, text}) or null: the engine's
 * `reform_results.<k>.not_measured`; a run saved before that field carries the same rule as a
 * hidden status view (`shown` false), whose words stand in. Not measured is never a zero: such
 * a reform gets no bar, no "Most" chip and no place in the paired-draw line.
 */
export function notMeasuredOf(run, key) {
  const mark = run?.reform_results?.[key]?.not_measured;
  if (mark && mark.label) return mark;
  const view = statusView(run, key);
  if (view && view.shown === false) return { label: "not measured", reason: view.label, text: view.text };
  return null;
}

/** One row: a reform alone, read from the run that holds it. */
function rowOf(run, key) {
  const added = numberOf(run, `reform_results.${key}.added`);
  const pct = numberOf(run, `reform_results.${key}.pct_change`);
  const verdict = run?.explanation?.verdicts?.[key];
  // The transit status (api/status_view.py): `hidden` rows show no range.
  const view = statusView(run, key);
  const hidden = view && view.shown === false ? view : null;
  const nm = notMeasuredOf(run, key);
  return added ? { key, added, pct, verdict, view, hidden, nm } : null;
}

function Bars({ rows: all, current }) {
  // A reform not measured statewide is listed apart, after the measured ones, never ranked.
  const rows = [...all.filter((r) => !(r.nm && !r.hidden)), ...all.filter((r) => r.nm && !r.hidden)];
  const [lo, hi] = scaleOf(rows.filter((r) => !r.hidden && !r.nm).map((r) => r.added));
  // The short name keeps every row on one line; the full name is the row's tooltip and the
  // bar's spoken label. A status tag (a bill that did not pass, a partial footprint) gets a
  // line of its own under the row, so it never runs into the bar or the number.
  const nameOf = (r) => reformById(r.key)?.short || reformById(r.key)?.name || r.key;
  const fullOf = (r) => reformById(r.key)?.name || r.key;
  return html`<ul class="bars">
    ${rows.map((r, i) => {
      const name = nameOf(r);
      const full = fullOf(r);
      if (r.pending) {
        // A state bill's own run is still on its way: its row keeps its place (and height), so
        // nothing under the bars moves when the numbers arrive.
        return html`<li class="bar-row is-pending" data-key=${r.key} data-pending="true" aria-busy="true">
          <span class="bar-label" title=${full}>${name}</span>
          <span class="range"><span class="range-track"></span></span>
          <span class="bar-wait" data-testid="bar-wait">${slowWords(r.slow) || "Running…"}</span>
          <span class="bar-tags"><span class="tod-badge bar-tag">Bill: ${BILL_STATUS}</span></span>
        </li>`;
      }
      if (r.failed) {
        // A state bill's own run failed (a time limit, a busy back end): say so, offer Retry.
        return html`<li class="bar-row is-failed" data-key=${r.key} data-failed="true" data-testid="bar-failed">
          <span class="bar-label" title=${full}>${name}</span>
          <span class="bar-fail" role="note" title=${r.error}>Did not run</span>
          <button type="button" class="btn btn-ghost btn-xs bar-retry" data-testid="bar-retry" onClick=${r.retry}
            aria-label=${`Run ${full} again`}>Retry</button>
          <span class="bar-tags"><span class="tod-badge bar-tag">Bill: ${BILL_STATUS}</span></span>
        </li>`;
      }
      if (r.nm && !r.hidden) {
        return html`<li class=${`bar-row stagger is-apart ${current.includes(r.key) ? "is-on" : ""}`} data-key=${r.key} data-hidden="true" style=${`--i: ${i}`}>
          <span class="bar-label" title=${full}>${name}</span>
          <span class="tod-badge bar-tag" title=${r.nm.text} data-testid="not-measured-label" data-gap="unknown"><${GapMark} kind="unknown" /> ${r.nm.label}</span>
        </li>`;
      }
      if (r.hidden) {
        return html`<li class=${`bar-row stagger ${current.includes(r.key) ? "is-on" : ""}`} data-key=${r.key} data-hidden="true" style=${`--i: ${i}`}>
          <span class="bar-label" title=${full}>${name}</span>
          <span class="tod-badge bar-tag" data-testid="tod-compare-hidden" title=${r.hidden.label || undefined}>${r.hidden.hidden_word}</span>
          ${r.nm && html`<span class="tod-badge bar-tag" title=${r.nm.text} data-testid="not-measured-label" data-gap="unknown"><${GapMark} kind="unknown" /> ${r.nm.label}</span>`}
        </li>`;
      }
      const bill = reformById(r.key)?.group === "bill";
      return html`<li class=${`bar-row stagger ${current.includes(r.key) ? "is-on" : ""}`} data-key=${r.key} style=${`--i: ${i}`}>
        <span class="bar-label" title=${full}>${name}</span>
        <${RangeBar} label=${full} n=${r.added} lo=${lo} hi=${hi} />
        <${Num} of=${`${full}: homes added`} n=${r.added} text=${measuredZero(r.added) ? MEASURED_ZERO : r.added.shown.p50} />
        ${(bill || r.view?.partial) && html`<span class="bar-tags">
          ${bill && html`<span class="tod-badge bar-tag" data-testid="bill-status">Bill: ${BILL_STATUS}</span>`}
          ${r.view?.partial && html`<span class="tod-badge bar-tag" title=${r.view.label} data-testid="tod-compare-partial">${r.view.badge}</span>`}
        </span>`}
      </li>`;
    })}
  </ul>`;
}

/** The scenario of one reform alone, as its tiny map asks for it. */
function tinyScenario(sc, k) {
  return { state: sc.state, reforms: [k], overrides: sc.overrides, preset: sc.preset };
}

/** The request key of one reform's tiny map (the same key `useMap` uses for that scenario). */
function tinyKey(sc, k) {
  return `map:${JSON.stringify(runBody(tinyScenario(sc, k)))}`;
}

/**
 * The map reply's own words for its classes, for a tiny map's name: {class id: words}, e.g.
 * `in “Adds a lot” (5% or more)` from the reply's `word` and `label`. Null when the reply has
 * none (the tiny map then uses its plain words).
 */
function replyClassNames(reply) {
  const out = {};
  for (const c of reply?.classes || []) {
    const word = String(c?.word || "").trim();
    const label = String(c?.label?.text || c?.label || "").trim();
    if (!c?.id || (!word && !label)) continue;
    out[c.id] = word ? `in “${word}”${label ? ` (${label})` : ""}` : `in the class ${label}`;
  }
  return Object.keys(out).length ? out : null;
}

/** One reform alone as a tiny map: its own map reply's classes (% of baseline, the map's scale). */
function ReformTiny({ sc, k, go = true, onDone = null }) {
  const one = tinyScenario(sc, k);
  const asked = tinyKey(sc, k);
  // Asked for only when `go` (one tiny map after another; see `WhereEach`).
  // A failed map is never left blank without a word: it says so and offers Retry (a new key).
  const [tries, setTries] = useState(0);
  const m = useJson(go ? `${asked}${tries ? `#${tries}` : ""}` : "", () => api.map(one), sc.state);
  const classes = useMemo(() => (m.data ? classesFor(m.data, "change") : null), [m.data]);
  // The picture's name counts its counties in the reply's own words for each class.
  const names = useMemo(() => replyClassNames(m.data), [m.data]);
  const done = Boolean(m.data || m.error);
  // Says which map is done (its request), so the next one may start.
  useEffect(() => {
    if (done) onDone?.(asked);
  }, [done, asked]);
  const name = reformById(k)?.short || k;
  return html`<li class="cmp-tiny-item" data-key=${k} data-state=${m.error ? "failed" : m.data ? "ready" : "waiting"}>
    <${TinyMap} state=${sc.state} classes=${classes} names=${names} w=${88} caption=${name} testid="tiny-map-reform"
      label=${`${reformById(k)?.name || k}, alone: each county coloured by the homes it adds as a share of its baseline, as on the map`} />
    ${m.error && !m.localOnly &&
    html`<p class="cmp-tiny-fail" role="note" data-testid="tiny-map-failed" title=${m.error}>Did not load
      <button type="button" class="btn btn-ghost btn-xs" onClick=${() => setTries((n) => n + 1)}
        aria-label=${`Load the ${name} map again`}>Retry</button></p>`}
  </li>`;
}

/**
 * Where each reform adds homes: one tiny map per measured reform, each from that reform's own
 * map reply, all on the one scale (the share of each county's baseline, the map's verdict
 * classes), with the scale's words under them (the reply's own labels). Drawn when it comes near.
 */
function WhereEach({ sc, keys }) {
  const first = useMap({ state: sc.state, reforms: keys.slice(0, 1), overrides: sc.overrides, preset: sc.preset });
  const scale = (first.data?.classes || []).filter((c) => MAP_COLOURS[c.id] && c.id !== "nodata");
  // The maps are asked for one after another, not all at once: each is an engine run, and the
  // screen's own runs come first (the back end's run queue is short). A map may start once every
  // map before it is done (loaded or failed). Done is remembered by request, not by position, so
  // a list that grows while the maps load (a state bill's row arriving late) never stalls the
  // ones after a map that was already done.
  const [doneSet, setDoneSet] = useState(() => new Set());
  const markDone = (asked) => setDoneSet((s) => (s.has(asked) ? s : new Set(s).add(asked)));
  const next = keys.findIndex((k) => !doneSet.has(tinyKey(sc, k)));
  const ready = next < 0 ? keys.length : next + 1;
  if (!keys.length) return null;
  return html`<section class="look-card cmp-where" data-testid="cmp-where">
    <p class="look-kicker">Where each one adds homes</p>
    <ul class="cmp-tiny">${keys.map((k, i) => html`<${ReformTiny} key=${k} sc=${sc} k=${k} go=${i < ready}
      onDone=${markDone} />`)}</ul>
    ${scale.length > 0 && html`<ul class="cmp-tiny-key" aria-label="Colours: homes added as a share of each county's baseline">
      ${scale.map((c) => html`<li key=${c.id}><span class="cmp-tiny-swatch" style=${`background: var(${MAP_COLOURS[c.id]})`}></span>${c.label?.text || c.label || c.word || c.id}</li>`)}
    </ul>`}
  </section>`;
}

/** The bars' key: what the band and the line mean, in a few words. */
function BarsKey() {
  return html`<p class="bars-key" data-testid="bars-key">
    <span class="bars-key-band" aria-hidden="true"></span><${Term} id="range">likely range<//>
    <span class="bars-key-mid" aria-hidden="true"></span><span>middle</span>
  </p>`;
}

function Waterfall({ run }) {
  const w = run?.explanation?.waterfall;
  if (!w) return null;
  const [lo, hi] = scaleOf(w.steps);
  return html`<ol class="waterfall" aria-label="Package waterfall">
      ${w.steps.map(
        (st) => html`<li class=${`waterfall-step is-${st.kind}`} data-ref=${st.ref}>
          <span class="waterfall-label">${st.label.text}</span>
          <${RangeBar} label=${st.label.text} n=${st} lo=${lo} hi=${hi} />
          <${Num} of=${st.label.text} n=${{ ...numberOf(run, st.ref), shown: st.shown }}
            text=${`${st.shown.p10} to ${st.shown.p90}`} />
          <span class="headline-sub">middle <b class="fig">${st.shown.p50}</b></span>
        </li>`,
      )}
    </ol>`;
}

/** The waterfall's own words and its savings list (in Expand). */
function WaterfallNotes({ run }) {
  const w = run?.explanation?.waterfall;
  if (!w) return null;
  return html`<p class="card-sub" data-testid="waterfall-note">${w.text.text}</p>
    ${w.interactions?.some((x) => x.p50 !== 0) &&
    html`<p class="pair-sub">Savings that feed another reform</p>
    <ul class="verdict-list" aria-label="Savings that feed another reform">
      ${w.interactions.map(
        (x) => html`<li class="verdict"><span>${x.label.text}</span>
          <${Num} of=${x.label.text} n=${{ ...numberOf(run, x.ref), shown: x.shown }} text=${`${x.shown.p10} to ${x.shown.p90}`} /></li>`,
      )}
    </ul>`}`;
}

/**
 * The reforms the ranking must not rank: the ranking part's `not_measured` list, and any reform
 * the run marks not measured (a ranking saved before that list). Reform id -> {title, label,
 * reason, text}.
 */
export function unmeasured(rank, run) {
  const out = {};
  for (const u of rank?.not_measured || []) if (u?.reform) out[u.reform] = u;
  for (const k of Object.keys(run?.reform_results || {})) {
    const m = notMeasuredOf(run, k);
    if (m && !out[k]) out[k] = { reform: k, title: run.reform_results[k].title || k, ...m };
  }
  return out;
}

/**
 * The leading pair: the first two measured reforms of the ranking part's benchmark order, and
 * their paired-draw record (`pairs[]`, same orientation). Picks records only; computes nothing.
 * A reform not measured statewide is never one of the two.
 */
export function leadingPair(rank, skip = {}) {
  const order = (rank?.benchmark?.order || []).filter((k) => !skip[k]);
  if (order.length < 2) return null;
  return (rank.pairs || []).find((p) => p.higher === order[0] && p.lower === order[1]) || null;
}

/** The ranking's reforms left out of the comparison (`only`, the reforms compared; null = all). */
function outside(rank, only) {
  if (!only) return {};
  return Object.fromEntries((rank?.benchmark?.order || []).filter((k) => !only.includes(k)).map((k) => [k, true]));
}

/** The entries of `marks` (reform id -> mark) for the reforms compared only. */
function inSet(marks, only) {
  return only ? Object.fromEntries(Object.entries(marks).filter(([k]) => only.includes(k))) : marks;
}

/** Tested input ends that swap the two reforms of a pair (the ranking part's `cases`). */
function reversals(rank, pair) {
  const swaps = (rank.cases || []).filter((c) => {
    if (!c.changed || !Array.isArray(c.order)) return false;
    const a = c.order.indexOf(pair.higher);
    const b = c.order.indexOf(pair.lower);
    return a >= 0 && b >= 0 && b < a;
  });
  const label = (pid) => (rank.inputs || []).find((x) => x.parameter === pid)?.label || pid;
  return swaps.map((c) => ({ key: `${c.parameter}:${c.end}`, text: `${label(c.parameter)} at its ${c.end} end (${c.value_text})` }));
}

/** Open "More comparisons" (in Expand, already open) and bring the ranking card into view. */
function openRanking(state) {
  const fold = document.getElementById("cmp-more");
  if (!fold) return;
  fold.open = true;
  const id = `cmp-ranking-${String(state || "").toUpperCase()}`;
  let tries = 0;
  const go = () => {
    const card = document.getElementById(id) || document.querySelector(`[id="cmp-ranking-${state}"]`);
    if (card) {
      // Twice: once now, once after the card's body has drawn (its height moves the page).
      scrollInPanel(card, { offset: 48 });
      setTimeout(() => scrollInPanel(card, { offset: 48 }), 120);
      const head = card.querySelector(".card-title");
      if (head) {
        head.setAttribute("tabindex", "-1");
        head.focus({ preventScroll: true });
      }
    } else if (tries++ < 60) requestAnimationFrame(go);
  };
  requestAnimationFrame(go);
}

/**
 * The share of paired draws in which the leader adds more, as a split bar: the leader's part
 * fills to the engine's share (`--dur-bar`) with a tick at one half. The engine's sentence is
 * the bar's text twin beneath it; the only number on the bar is the engine's `share_text`.
 */
function SplitBar({ share, shareText, pairKey, higher, lower }) {
  const ref = useRef(null);
  useGrow(ref, pairKey);
  if (!Number.isFinite(share)) return null;
  const s = Math.min(1, Math.max(0, share));
  return html`<div class="pair-split" data-testid="pair-split" aria-hidden="true">
    <div class="pair-split-track">
      <span class="pair-split-grow" ref=${ref}><span class="pair-split-fill" style=${`--s: ${s.toFixed(4)}`}></span></span>
      <span class="pair-split-half"></span>
    </div>
    <p class="pair-split-ends"><span><strong>${higher}</strong>${shareText && html` <span data-testid="pair-share-text">${shareText}</span>`}</span>
      <span>${lower}</span></p>
  </div>`;
}

/** Flip points of the pair (the ranking part's `flip_points`), each a marked line with the engine's words. */
function FlipPoints({ rank, pair }) {
  const pts = (rank?.flip_points || []).filter(
    (f) => (f.leader === pair.higher && f.other === pair.lower) || (f.leader === pair.lower && f.other === pair.higher),
  );
  if (!pts.length) return null;
  return html`<div class="pair-flip-box">
    <p class="pair-sub">Where the order flips</p>
    <ul class="pair-flip-points" data-testid="pair-flip-points">
      ${pts.slice(0, 4).map((f, i) => html`<li key=${`${f.parameter}:${f.end}`} class="pair-flip-point stagger" style=${`--i: ${i}`}>${f.text}</li>`)}
    </ul>
  </div>`;
}


/** Which ADU count the top-two line reads ("" = the headline count): the line and its buttons share it. */
const pairScope = signal("");

/** The pair's record for the count in view: the headline record, or one of `pairs[].by_scope`. */
function scopedPair(pair) {
  const others = Object.entries(pair.by_scope || {}).filter(([, v]) => v?.text);
  const shown = others.find(([s]) => s === pairScope.value);
  return { others, shown, rec: shown ? shown[1] : pair };
}

/**
 * The top two in plain words, built from the server's own fields only: its share text (the
 * engine's "51%") and its near-tie flag. With no share text, the server's sentence stands in.
 */
function plainPair(pair, rec) {
  const top = reformById(pair.higher)?.short || pair.higher;
  const next = reformById(pair.lower)?.short || pair.lower;
  if (!rec.share_text) return rec.text;
  return rec.near_tie === true
    ? `Too close to call: ${top} comes out ahead in ${rec.share_text} of model runs.`
    : `${top} comes out ahead of ${next} in ${rec.share_text} of model runs.`;
}

/**
 * The top two reforms, under the bars: a split bar (how often the leader adds more, the
 * server's paired win share) and one or two plain points. Verdict words alone never carry
 * the comparison. A reform not measured statewide is never
 * one of the two; its mark is said here. The other ADU counts, what would reverse the order
 * and the ranking test sit in Expand (`PairDetail`).
 */
export function PairLine({ state, run, compact = false, only = null }) {
  const st = useComparison(state, "ranking");
  const rank = st.data?.ranking;
  const nm = inSet(unmeasured(rank, run), only);
  const pair = leadingPair(rank, { ...nm, ...outside(rank, only) });
  if (st.localOnly) return null;
  if (st.loading || st.error) {
    return html`<p class="pair-line is-quiet pair-wait" data-testid="pair-line-wait" aria-live="polite">${st.loading
      ? "Checking how often the top reform comes out ahead…"
      : "The top-two check could not be read."}</p>`;
  }
  if (!pair) return null;
  // The plain words and the split bar read the headline count; the other counts' sentences
  // are in Expand (their records carry no share text of their own).
  const { shown } = scopedPair(pair);
  const rec = pair;
  return html`<section class=${`pair-box ${compact ? "is-compact" : ""}`} data-testid="pair-line" data-compact=${compact ? "true" : undefined}
      data-higher=${pair.higher} data-lower=${pair.lower} data-scope=${shown ? shown[0] : rank.scope || ""}
      aria-label="The top two reforms">
    <p class="look-kicker">Top two</p>
    <${SplitBar} share=${rec.share_draws_higher_adds_more} shareText=${rec.share_text} pairKey=${`${pair.higher}:${pair.lower}`}
      higher=${reformById(pair.higher)?.short || pair.higher} lower=${reformById(pair.lower)?.short || pair.lower} />
    <ul class="look-points">
      <li data-testid="pair-plain">${plainPair(pair, rec)}</li>
      ${Object.entries(nm).map(([k, u]) => html`<li class="pair-note" key=${k} data-testid="pair-not-measured" data-key=${k}>
        <span class="tod-badge">${u.label}</span> ${u.text}</li>`)}
    </ul>
  </section>`;
}

/**
 * The top two in detail (in Expand): the server's own sentence with its standard error
 * (`pairs[].text`, or `pairs[].by_scope.<scope>.text`), the other ADU counts (the server's short words on each
 * button, its long label as title and description), the tested inputs whose range end swaps
 * the two, where the order flips, and a button that opens the ranking test.
 */
function PairDetail({ state, run, only = null }) {
  const st = useComparison(state, "ranking");
  const rank = st.data?.ranking;
  const pair = leadingPair(rank, { ...unmeasured(rank, run), ...outside(rank, only) });
  if (!pair) return null;
  const { others, shown, rec } = scopedPair(pair);
  const adu = [pair.higher, pair.lower].find((k) => run?.reform_results?.[k]?.accounting?.headline?.setting);
  const headLabel = run?.reform_results?.[adu]?.accounting?.headline?.scope_label || "";
  const flips = reversals(rank, pair);
  return html`<section class="look-sub pair-detail" data-testid="pair-detail" aria-labelledby="pair-detail-title">
    <h4 class="look-sub-title" id="pair-detail-title">The top two</h4>
    <p class="pair-line" data-testid="pair-line-text" aria-live="polite">${rec.text}</p>
    ${others.length > 0 &&
    html`<div class="seg-row pair-scopes" role="group" aria-labelledby="pair-scopes-label">
      <span class="pair-sub" id="pair-scopes-label">Which ADUs to count</span>
      <button type="button" class="seg" data-scope=${rank.scope || "headline"} aria-pressed=${shown ? "false" : "true"}
        title=${headLabel || undefined} aria-describedby=${headLabel ? "pair-scope-head-words" : undefined}
        onClick=${() => (pairScope.value = "")}>Headline count</button>
      ${headLabel && html`<span class="visually-hidden" id="pair-scope-head-words">${headLabel}</span>`}
      ${others.map(([s]) => {
        const words = rank.by_scope?.[s] || {};
        const label = words.label || s;
        const id = `pair-scope-words-${s}`;
        return html`<button type="button" class="seg" data-scope=${s} aria-pressed=${shown?.[0] === s ? "true" : "false"}
          title=${label} aria-describedby=${id} onClick=${() => (pairScope.value = s)}>${words.short || label}</button>
          <span class="visually-hidden" id=${id}>${label}</span>`;
      })}
    </div>`}
    <div class="pair-reverse">
      <p class="pair-sub">What would reverse it</p>
      ${flips.length
        ? html`<ul class="pair-flips" data-testid="pair-flips">${flips.slice(0, 3).map((f) => html`<li key=${f.key}>${f.text}</li>`)}</ul>`
        : html`<p class="pair-note" data-testid="pair-flips-none">No tested input, moved alone to either end of its range, swaps these two.</p>`}
      <${FlipPoints} rank=${rank} pair=${pair} />
      <button type="button" class="btn btn-quiet btn-xs" data-testid="pair-open-ranking" onClick=${() => openRanking(state)}>
        Open the ranking test</button>
    </div>
  </section>`;
}

/** The table behind the bars (the same rows, the engine's text), with its CSV download. */
function CompareTable({ bench, pkgScenario }) {
  return html`<section class="look-sub" id="table" aria-labelledby="cmp-table-title">
    <div class="look-sub-head">
      <h4 class="look-sub-title" id="cmp-table-title">Table</h4>
      <button type="button" class="btn btn-quiet btn-xs" onClick=${() => downloadCsv(pkgScenario)}>
        <${Icon} name="download" size=${15} /><span>Download CSV</span></button>
    </div>
    <div class="table-wrap">
      <table class="table cmp-table">
        <caption class="visually-hidden">Homes added by reform, each alone: likely range and change from the baseline</caption>
        <thead><tr>
          <th scope="col">Reform</th><th scope="col" class="num" title="P10">Low</th><th scope="col" class="num" title="P50">Middle</th>
          <th scope="col" class="num" title="P90">High</th><th scope="col" class="num" title="Change from the baseline, middle">Change</th><th scope="col">Verdict</th>
        </tr></thead>
        <tbody>
          ${bench.map((r) => {
            const name = reformById(r.key)?.name || r.key;
            const short = reformById(r.key)?.short || name;
            if (r.failed) {
              // A state bill's own run failed: the bars above say so and offer Retry; the
              // table keeps its row with the same words.
              return html`<tr data-key=${r.key} data-failed="true">
                <th scope="row" title=${name}>${short}</th>
                <td class="num" colspan="4">Did not run</td>
                <td>—</td>
              </tr>`;
            }
            if (r.nm && !r.hidden) {
              return html`<tr data-key=${r.key} data-hidden="true">
                <th scope="row" title=${name}>${short}<span class="headline-sub">${r.nm.text}</span></th>
                <td class="num" colspan="4">${r.nm.label}</td>
                <td data-testid="not-measured-verdict">${r.nm.label}</td>
              </tr>`;
            }
            if (r.hidden) {
              return html`<tr data-key=${r.key} data-hidden="true">
                <th scope="row" title=${name}>${short}<span class="headline-sub">${r.hidden.label}</span></th>
                <td class="num">${r.hidden.not_shown}</td>
                <td class="num">${r.hidden.not_shown}</td>
                <td class="num">${r.hidden.not_shown}</td>
                <td class="num">${r.hidden.not_shown}</td>
                <td data-testid=${r.nm ? "not-measured-verdict" : null}>${r.nm ? r.nm.label : r.hidden.hidden_word}</td>
              </tr>`;
            }
            return html`<tr data-key=${r.key}>
              <th scope="row" title=${name}>${short}${r.view?.partial && html`<span class="headline-sub" data-testid="tod-compare-partial-label">${r.view.label}</span>`}</th>
              <td class="num"><${Num} of=${`${name}: low`} n=${r.added} text=${r.added.shown.p10} /></td>
              <td class="num"><${Num} of=${`${name}: middle`} n=${r.added} text=${r.added.shown.p50} /></td>
              <td class="num"><${Num} of=${`${name}: high`} n=${r.added} text=${r.added.shown.p90} /></td>
              <td class="num"><${Num} of=${`${name}: change`} n=${r.pct} text=${r.pct?.shown.p50} /></td>
              <td>${r.verdict?.word || "—"}</td>
            </tr>`;
          })}
        </tbody>
      </table>
    </div>
    <p class="card-sub">The CSV holds every state and county record of the five-reform run.</p>
  </section>`;
}

export function CompareMode({ map, mapScenario, picked, close }) {
  const sc = scenario.value;
  const pkgScenario = { state: sc.state, reforms: [...BENCHMARK_IDS], overrides: sc.overrides, preset: sc.preset };
  // Retry after a failed run asks again (state/data.js `useRun` `retry`).
  const [tries, setTries] = useState(0);
  const [billTries, setBillTries] = useState({});
  const run = useRun(pkgScenario, { retry: tries });
  useEffect(() => learn(run.data), [run.data]);
  // "Budget and target" asked for from another screen opens the full detail (Expand).
  const [detailOpen] = useState(() => budgetOpen.peek());
  useEffect(() => {
    if (detailOpen && !lookMore.peek()) setLookMore(true);
  }, []);
  // Each state bill is its own run (it cannot join the package). The ids are fixed, so the
  // hooks are always called; a state without bills skips the requests.
  // The reforms compared (the address's, with the ones switched on), all saved results.
  const set = compareSet(sc, route.value.param);
  const five = BENCHMARK_IDS.every((k) => set.includes(k));
  const only = set.length === reformsFor(sc.state).length ? null : set;
  const offered = reformsFor(sc.state).some((r) => r.group === "bill");
  const billRuns = BILL_IDS.map((id) => {
    const one = { state: sc.state, reforms: [id], overrides: sc.overrides, preset: sc.preset };
    const skip = !offered || !run.data || !set.includes(id);
    return [id, useRun(one, { skip, retry: billTries[id] || 0 }), useSlowTry(one, skip)];
  });
  // During the back end's time-limit retries (up to 6, 15 s apart) the wait line says which
  // retry it is on, never only "Running…".
  const pkgSlow = useSlowTry(pkgScenario);
  useEffect(() => billRuns.forEach(([, r]) => learn(r.data)), billRuns.map(([, r]) => r.data));
  const bench = [
    ...BENCHMARK_IDS.filter((k) => set.includes(k)).map((k) => rowOf(run.data, k)),
    ...billRuns.filter(([id]) => set.includes(id)).map(([id, r]) => rowOf(r.data, id)),
  ].filter(Boolean);
  // Offered bills whose own run is not in yet: a placeholder row each, under the bars.
  // Offered bills whose own run failed: a row that says so, with Retry (never a row that
  // quietly disappears or says "Running…" for ever).
  const pending = offered
    ? billRuns.filter(([id, r]) => set.includes(id) && !r.data && (!r.error || !r.localOnly)).map(([id, r, slow]) =>
        r.error
          ? { key: id, failed: true, error: r.error, retry: () => setBillTries((t) => ({ ...t, [id]: (t[id] || 0) + 1 })) }
          : { key: id, pending: true, slow })
    : [];
  const total = five ? run.data?.explanation?.waterfall?.steps?.find((st) => st.kind === "total") : null;
  const span = run.data?.explanation?.span || "";
  // "Most" is read among measured reforms only: not measured is never a zero, nor a winner.
  const best = [...bench].filter((r) => !r.nm).sort((a, b) => (b.added.p50 ?? 0) - (a.added.p50 ?? 0))[0];
  // When the server's paired draws call the top two a near tie, the folded box says so
  // instead of naming one (the same record as the top-two line; asked once, cached).
  const ranking = useComparison(sc.state, "ranking").data?.ranking;
  const tie = leadingPair(ranking, { ...unmeasured(ranking, run.data), ...outside(ranking, only) })?.near_tie === true;
  const row = map.data?.counties.find((c) => c.fips === picked);
  const more = lookMore.value;
  // One headline; one message per card: each alone (with the top two), then all five together
  // (the bars answer the question first, all five in view at 1280 x 720).
  // "Expand" opens all the rest under them, one level: how the five add up, then the detail.
  const back = answerTab(sc);
  const view = run.data &&
    html`<div class="look" data-view="compare" data-set=${set.join(",")}>
      <h3 class="look-head" data-testid="look-head">Which reform adds the most homes?</h3>
      <section class="look-card cmp-each" data-testid="cmp-each">
        <div class="cmp-each-head"><p class="look-kicker">Each reform alone</p><${BarsKey} /></div>
        <${Bars} rows=${[...bench, ...pending]} current=${sc.reforms} />
        <${PairLine} state=${sc.state} run=${run.data} compact=${!more} only=${only} />
      </section>
      ${total &&
      html`<section class="look-card cmp-total" data-testid="cmp-total">
        <p class="look-kicker">All five reforms together${span ? `, ${span}` : ""}</p>
        <p class="lead-number cmp-lead"><${Ticker} text=${`${total.shown.p10} to ${total.shown.p90}`} /></p>
      </section>`}
      <${WhenNear} margin="200px"><${WhereEach} sc=${sc} keys=${bench.filter((r) => !r.hidden && !r.nm).map((r) => r.key)} /><//>
      <${LookMore} id="cmp-full" what=${five ? "How they add up, top two, table" : "Top two, table"}>
        ${five && run.data.explanation?.waterfall &&
        html`<section class="look-card cmp-sum" id="package" data-testid="cmp-sum">
          <p class="look-kicker">How the five add up</p>
          <ul class="look-points">
            <li>Lots that two reforms both reach count once.</li>
            <li>One reform's savings can help another.</li>
          </ul>
          <${Waterfall} run=${run.data} />
        </section>`}
        <${PairDetail} state=${sc.state} run=${run.data} only=${only} />
        ${five && html`<section class="look-sub" aria-labelledby="cmp-words-title">
          <h4 class="look-sub-title" id="cmp-words-title">In words</h4>
          <p class="sentence compare-sentence" data-testid="compare-sentence">${run.data.explanation?.headline?.sentence?.text}</p>
          <${WaterfallNotes} run=${run.data} />
          <${PackageNotes} run=${run.data} />
        </section>`}
        <${CompareTable} bench=${bench} pkgScenario=${pkgScenario} />
        ${five && html`<${ComparisonFold} id="cmp-more" title="More comparisons"
            sub="How the reforms add up, and whether their order holds. Worked out when opened (up to a minute).">
          <${InteractionWaterfall} state=${sc.state} h=${3}
            hidden=${Object.fromEntries(bench.filter((r) => r.hidden).map((r) => [r.key, r.hidden]))} />
          <${RankingStability} state=${sc.state} h=${3} />
        <//>`}
        ${set.includes("adu") && html`<${BudgetFold} state=${sc.state} />`}
      <//>
    </div>`;
  return html`<${Dock} side="left" mode="compare" title="Controls" />
    <${Dock} side="right" mode=${picked ? "county" : "compare"}
      title="Results" icon="compare"
      sub=${picked ? `${row?.name || "County"} · all five reforms together` : `Compare reforms · ${stateName(sc.state)}`}
      chip=${tie ? "Too close to call" : best ? `Most: ${reformById(best.key)?.short || best.key}` : total ? `${total.shown.p10} to ${total.shown.p90}` : ""} busy=${run.loading}
      actions=${html`<${ResultActions} />`}>
      ${!picked && html`<a class="cmp-back" href=${tabLink("answer", sc)} data-testid="compare-back">
        <${Icon} name="chevronLeft" size=${15} /><span>Back to ${back.label}</span></a>`}
      ${!picked && html`<${Status} state=${run} what="the comparison" ghost=${more ? 0 : 2}>${pkgSlow
        ? html`<span data-testid="compare-slow">${slowWords(pkgSlow)}. All five reforms on a large state can take a few minutes.</span>`
        : "Running all five reforms… A large state can take a few minutes."}<//>`}
      ${!picked && run.error && !run.localOnly &&
      html`<p class="status-retry"><button type="button" class="btn btn-secondary btn-sm" data-testid="compare-retry"
        onClick=${() => setTries((n) => n + 1)}>Retry the comparison</button></p>`}
      ${picked
        ? html`<${CountyPanel} key=${picked} sc=${mapScenario} fips=${picked} row=${row} ids=${map.data?.ids}
            run=${run.data} onClose=${close} />`
        : view}
    <//>`;
}
