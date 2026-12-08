/**
 * Mode 3, Compare. The map shades the counties by all five reforms together.
 *   left panel   the shared left panel (ui/controls.js; "Compare reforms" is marked under
 *                Show). The reforms switched on are marked in the bars.
 *   right panel  the results: "Which reform does the most?". Header: Expand / Collapse,
 *                Present (the story), Share and export. Preview (the default, narrow): all
 *                five together (likely range), every reform alone as likely-range bars on one
 *                scale, one line of why and one of limits. Expanded (wide, in columns): the
 *                same lead and bars, the paired-draw line, the headline sentence and the scale
 *                note, then the package waterfall (each reform alone added up, minus lots
 *                counted twice, plus savings that feed another reform, equals all five
 *                together) and the table behind both, with a CSV download. A picked county
 *                opens there instead.
 *
 * Under the bars, the paired-draw line (`PairLine`): how often the leading reform adds more
 * than the runner-up in the same modeled draws, the server's own sentence from the ranking
 * part's `pairs[]` (on the headline permit scope), with the other ADU scopes one press away
 * (`pairs[].by_scope.<scope>.text`) and "What would reverse it": the tested inputs whose
 * range end swaps the two (the ranking part's `cases`), with a button that opens the ranking
 * card. Verdict words alone never carry the comparison. A reform not measured statewide
 * (`reform_results.<k>.not_measured`, `comparisons.ranking.not_measured`) carries the label
 * "not measured" in the bars and the table, is never the "Most" chip or one of the pair, and
 * its mark is said under the line.
 *
 * Below the table, "More comparisons" (folded; drawn and asked for only when opened) holds the
 * interaction accounting (ui/comparisons.js InteractionWaterfall: the reforms alone, each named
 * overlap or saving, the package; last in vs alone) and the ranking check (RankingStability).
 * Below it, "Budget and target (ADUs)" (ui/budget-target.js, folded, asked for only when opened;
 * the ADU Decision tab's link opens it): which tested option reaches a target within a budget,
 * and the demo path.
 *
 * Data: one POST /run of the five benchmark reforms together (each reform is also run alone
 * inside it) and, for Pennsylvania, one run per state bill (a bill reaches the same lots as
 * the ADU reform, so it cannot join the package). The table is the text twin of the charts:
 * same rows, same order, same engine text. The folded cards ask
 * GET /states/ST/comparisons?part=interactions and ?part=ranking (static: only when exported).
 */
import { GapMark } from "../ui/gap.js";
import { BENCHMARK_IDS, BILL_STATUS, REFORMS, reformById, reformsFor } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { learn, numberOf, useRun } from "../lib/data.js";
import { downloadCsv } from "../lib/exports.js";
import "../../css/compare.css";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { panelWide, scenario } from "../state/store.js";
import { Card, RangeBar, scaleOf, Status } from "../ui/bits.js";
import { CountyPanel } from "../ui/county-panel.js";
import { Dock, ResultActions } from "../ui/dock.js";
import { ExpandHint, OneLine } from "../ui/preview.js";
import { StoryStrip } from "../ui/story-strip.js";
import { Ticker, useGrow } from "../ui/motion.js";
import { Icon } from "../ui/icons.js";
import { Num, Term } from "../ui/popover.js";
import { ComparisonFold, InteractionWaterfall, RankingStability, useComparison } from "../ui/comparisons.js";
import { BudgetFold } from "../ui/budget-target.js";
import { PanelHead } from "../ui/panel.js";
import { PackageNotes, statusView } from "../ui/tod-status.js";

const BILL_IDS = REFORMS.filter((r) => r.group === "bill").map((r) => r.id);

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
  return html`<ul class="bars">
    ${rows.map((r, i) => {
      const name = reformById(r.key)?.name || r.key;
      if (r.nm && !r.hidden) {
        return html`<li class=${`bar-row stagger is-apart ${current.includes(r.key) ? "is-on" : ""}`} data-key=${r.key} data-hidden="true" style=${`--i: ${i}`}>
          <span class="bar-label">${name} <span class="tod-badge" title=${r.nm.text} data-testid="not-measured-label" data-gap="unknown"><${GapMark} kind="unknown" /> ${r.nm.label}</span></span>
          <span class="headline-sub">${r.nm.text}</span>
        </li>`;
      }
      if (r.hidden) {
        return html`<li class=${`bar-row stagger ${current.includes(r.key) ? "is-on" : ""}`} data-key=${r.key} data-hidden="true" style=${`--i: ${i}`}>
          <span class="bar-label">${name}${r.nm && html` <span class="tod-badge" title=${r.nm.text} data-testid="not-measured-label" data-gap="unknown"><${GapMark} kind="unknown" /> ${r.nm.label}</span>`}</span>
          <span class="tod-badge" data-testid="tod-compare-hidden" title=${r.hidden.label || undefined}>${r.hidden.hidden_word}</span>
        </li>`;
      }
      return html`<li class=${`bar-row stagger ${current.includes(r.key) ? "is-on" : ""}`} data-key=${r.key} style=${`--i: ${i}`}>
        <span class="bar-label">${name}${reformById(r.key)?.group === "bill" && html` <span class="tod-badge" data-testid="bill-status">${BILL_STATUS}</span>`}${r.view?.partial && html` <span class="tod-badge" title=${r.view.label} data-testid="tod-compare-partial">${r.view.badge}</span>`}</span>
        <${RangeBar} label=${name} n=${r.added} lo=${lo} hi=${hi} />
        <${Num} of=${`${name}: homes added`} n=${r.added} text=${r.added.shown.p50} />
      </li>`;
    })}
  </ul>`;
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
          <span class="headline-sub">middle ${st.shown.p50}</span>
        </li>`,
      )}
    </ol>
    <p class="card-sub">${w.text.text}</p>
    ${w.interactions?.some((x) => x.p50 !== 0) &&
    html`<details class="tract-details"><summary>Savings that feed another reform</summary>
      <ul class="verdict-list">
        ${w.interactions.map(
          (x) => html`<li class="verdict"><span>${x.label.text}</span>
            <${Num} of=${x.label.text} n=${{ ...numberOf(run, x.ref), shown: x.shown }} text=${`${x.shown.p10} to ${x.shown.p90}`} /></li>`,
        )}
      </ul></details>`}`;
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

/** Open "More comparisons" and bring the ranking card into view. */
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
      card.scrollIntoView({ block: "start" });
      setTimeout(() => card.scrollIntoView({ block: "start" }), 120);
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

/**
 * The two reforms of the pair as likely-range bars on one scale. Keyed by place (first,
 * second), so when the pair changes the bands slide to their new positions.
 */
function PairRanges({ run, pair }) {
  const rows = [pair.higher, pair.lower].map((k) => ({ k, n: numberOf(run, `reform_results.${k}.added`) }));
  if (rows.some((r) => !r.n?.shown)) return null;
  const [lo, hi] = scaleOf(rows.map((r) => r.n));
  return html`<ul class="pair-ranges" data-testid="pair-ranges">
    ${rows.map(({ k, n }, i) => {
      const name = reformById(k)?.name || k;
      return html`<li key=${`slot-${i}`} class="pair-range" data-key=${k}>
        <span class="pair-range-name">${name}</span>
        <${RangeBar} label=${name} n=${n} lo=${lo} hi=${hi} />
        <span class="pair-range-text"><${Ticker} text=${`${n.shown.p10} to ${n.shown.p90}`} /></span>
      </li>`;
    })}
  </ul>`;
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

/**
 * One plain line for the leading pair, from the server's paired win-share records: the share
 * of modeled draws in which the leader adds more, with its Monte Carlo standard error, on the
 * headline permit scope; the other ADU scopes are one press away. Every word with a number is
 * the server's text (`pairs[].text`, `pairs[].by_scope.<scope>.text`).
 */
export function PairLine({ state, run, canOpen = true, compact = false }) {
  const st = useComparison(state, "ranking");
  const [scope, setScope] = useState("");
  const rank = st.data?.ranking;
  const skip = unmeasured(rank, run);
  const pair = leadingPair(rank, skip);
  if (st.localOnly) return null;
  if (st.loading || st.error) {
    return html`<p class="pair-line is-quiet" data-testid="pair-line-wait" aria-live="polite">${st.loading
      ? "Working out how often the leading reform adds more than the next, draw by draw…"
      : "The paired-draw comparison could not be read; see More comparisons."}</p>`;
  }
  if (!pair) return null;
  const others = Object.entries(pair.by_scope || {}).filter(([, v]) => v?.text);
  const adu = [pair.higher, pair.lower].find((k) => run?.reform_results?.[k]?.accounting?.headline?.setting);
  // The headline scope's own words are long ("detached ADUs, which the permit survey counts") and
  // wrap in the left panel, so the button says "Headline count" and carries the words as its
  // title and description; the other buttons print the server's `short` words the same way.
  const headLabel = run?.reform_results?.[adu]?.accounting?.headline?.scope_label || "";
  const shown = others.find(([s]) => s === scope);
  const text = shown ? shown[1].text : pair.text;
  const flips = reversals(rank, pair);
  if (compact) {
    // The folded Compare panel: the verdict, whether it is settled, and the first thing that
    // would reverse it, without the scope buttons ("Show the full detail" has those).
    return html`<section class="pair-box is-compact" data-testid="pair-line" data-compact="true"
        data-higher=${pair.higher} data-lower=${pair.lower} aria-label="How often the leading reform adds more">
      <${SplitBar} share=${pair.share_draws_higher_adds_more} shareText=${pair.share_text} pairKey=${`${pair.higher}:${pair.lower}`}
        higher=${reformById(pair.higher)?.short || pair.higher} lower=${reformById(pair.lower)?.short || pair.lower} />
      <p class="pair-line" data-testid="pair-line-text" aria-live="polite">${pair.text}</p>
      ${pair.near_tie === true &&
      html`<p class="pair-note" data-testid="pair-not-settled">Their likely ranges overlap, so the order between these two is not settled.</p>`}
      ${flips.length > 0 &&
      html`<p class="pair-note" data-testid="pair-flip-first"><span class="pair-sub">What would reverse it:</span> ${flips[0].text}</p>`}
    </section>`;
  }
  return html`<section class="pair-box" data-testid="pair-line" data-higher=${pair.higher} data-lower=${pair.lower}
      data-scope=${shown ? shown[0] : rank.scope || ""} aria-label="How often the leading reform adds more">
    <${PairRanges} run=${run} pair=${pair} />
    <${SplitBar} share=${shown ? shown[1].share_draws_higher_adds_more : pair.share_draws_higher_adds_more}
      shareText=${shown ? shown[1].share_text : pair.share_text} pairKey=${`${pair.higher}:${pair.lower}`}
      higher=${reformById(pair.higher)?.short || pair.higher} lower=${reformById(pair.lower)?.short || pair.lower} />
    <p class="pair-line" data-testid="pair-line-text" aria-live="polite">${text}</p>
    ${(shown ? shown[1].near_tie : pair.near_tie) === true &&
    html`<p class="pair-note" data-testid="pair-not-settled">Their likely ranges overlap, so the order between these two is not settled.</p>`}
    ${Object.entries(skip).map(([k, u]) => html`<p class="pair-note" key=${k} data-testid="pair-not-measured" data-key=${k}>
      <span class="tod-badge">${u.label}</span> ${u.text}</p>`)}
    ${others.length > 0 &&
    html`<div class="seg-row pair-scopes" role="group" aria-labelledby="pair-scopes-label">
      <span class="pair-sub" id="pair-scopes-label">Which ADUs to count</span>
      <button type="button" class="seg" data-scope=${rank.scope || "headline"} aria-pressed=${shown ? "false" : "true"}
        title=${headLabel || undefined} aria-describedby=${headLabel ? "pair-scope-head-words" : undefined}
        onClick=${() => setScope("")}>Headline count</button>
      ${headLabel && html`<span class="visually-hidden" id="pair-scope-head-words">${headLabel}</span>`}
      ${others.map(([s]) => {
        // The server's short words on the button; its long label as title and description.
        const words = rank.by_scope?.[s] || {};
        const label = words.label || s;
        const id = `pair-scope-words-${s}`;
        return html`<button type="button" class="seg" data-scope=${s} aria-pressed=${shown?.[0] === s ? "true" : "false"}
          title=${label} aria-describedby=${id} onClick=${() => setScope(s)}>${words.short || label}</button>
          <span class="visually-hidden" id=${id}>${label}</span>`;
      })}
    </div>`}
    <div class="pair-reverse">
      <p class="pair-sub">What would reverse it</p>
      ${flips.length
        ? html`<ul class="pair-flips" data-testid="pair-flips">${flips.slice(0, 3).map((f) => html`<li key=${f.key}>${f.text}</li>`)}</ul>`
        : html`<p class="pair-note" data-testid="pair-flips-none">No tested input, moved alone to either end of its range, swaps these two.</p>`}
      <${FlipPoints} rank=${rank} pair=${pair} />
      ${canOpen &&
      html`<button type="button" class="btn btn-quiet btn-xs" data-testid="pair-open-ranking" onClick=${() => openRanking(state)}>
        Open the ranking test</button>`}
    </div>
  </section>`;
}

export function CompareMode({ map, mapScenario, picked, close }) {
  const sc = scenario.value;
  const pkgScenario = { state: sc.state, reforms: [...BENCHMARK_IDS], overrides: sc.overrides, preset: sc.preset };
  const run = useRun(pkgScenario);
  useEffect(() => learn(run.data), [run.data]);
  // Each state bill is its own run (it cannot join the package). The ids are fixed, so the
  // hooks are always called; a state without bills skips the requests.
  const offered = reformsFor(sc.state).some((r) => r.group === "bill");
  const billRuns = BILL_IDS.map((id) =>
    [id, useRun({ state: sc.state, reforms: [id], overrides: sc.overrides, preset: sc.preset }, { skip: !offered || !run.data })],
  );
  useEffect(() => billRuns.forEach(([, r]) => learn(r.data)), billRuns.map(([, r]) => r.data));
  const bench = [
    ...BENCHMARK_IDS.map((k) => rowOf(run.data, k)),
    ...billRuns.map(([id, r]) => rowOf(r.data, id)),
  ].filter(Boolean);
  const total = run.data?.explanation?.waterfall?.steps?.find((st) => st.kind === "total");
  // "Most" is read among measured reforms only: not measured is never a zero, nor a winner.
  const best = [...bench].filter((r) => !r.nm).sort((a, b) => (b.added.p50 ?? 0) - (a.added.p50 ?? 0))[0];
  const row = map.data?.counties.find((c) => c.fips === picked);
  const which = run.data &&
    html`<p class="bars-caption" data-testid="bars-caption">Homes added over five years, each reform alone:
        <${Term} id="range">likely range<//>, one scale.</p>
      <${Bars} rows=${bench} current=${sc.reforms} />`;
  const lead = total &&
    html`<div class="lead"><p class="lead-label">All five together, likely range</p>
      <p class="lead-number"><${Ticker} text=${`${total.shown.p10} to ${total.shown.p90}`} /></p></div>`;
  return html`<${Dock} side="left" mode="compare" title="Scenario" />
    <${Dock} side="right" mode=${picked ? "county" : panelWide.value ? "compare" : "compare-preview"}
      title=${picked ? "County" : "Which reform does the most?"} icon="compare"
      sub=${picked ? "All five reforms together" : `${stateName(sc.state)} · each alone, then all five`}
      chip=${best ? `Most: ${reformById(best.key)?.short || best.key}` : total ? `${total.shown.p10} to ${total.shown.p90}` : ""} busy=${run.loading}
      actions=${html`<${ResultActions} />`}>
      ${!picked && html`<${Status} state=${run} what="the comparison">Running all five reforms… A large state can take a few minutes.<//>`}
      ${!picked && !panelWide.value && run.data &&
      html`<div class="pv">
        <${PanelHead} of="answer" />
        ${lead}
        ${which}
        <${PairLine} state=${sc.state} run=${run.data} canOpen=${false} compact=${true} />
        <${PanelHead} of="why" />
        <${OneLine} label="" text=${run.data.explanation?.headline?.sentence?.text} testid="compare-sentence" />
        <${PanelHead} of="sure" />
        <${OneLine} label="Limits" text=${run.data.explanation?.limits?.general?.items?.[0]?.text} testid="pv-limits" />
        <${StoryStrip} />
        <${ExpandHint} />
      </div>`}
      ${picked
        ? html`<${CountyPanel} key=${picked} sc=${mapScenario} fips=${picked} row=${row} ids=${map.data?.ids}
            run=${run.data} onClose=${close} />`
        : run.data && panelWide.value &&
          html`<${PanelHead} of="answer" />
          ${lead}
          ${which}
          <${PairLine} state=${sc.state} run=${run.data} canOpen=${!picked} />
          <${PanelHead} of="why" />
          <p class="sentence compare-sentence" data-testid="compare-sentence">${run.data.explanation?.headline?.sentence?.text}</p>
          <p class="card-sub">Each bar is against the <${Term} id="baseline">baseline<//>: the bar runs from P10 to P90 and
            the mark is the middle (P50). Every bar uses the same scale.</p>
          <${PackageNotes} run=${run.data} />
          <${Card} id="package" title="How the package adds up"
              sub=${html`Reforms that open the same lots <${Term} id="overlap">overlap<//>; one reform's savings can help another.
                These steps are averages over the modeled draws, so their total is not the middle estimate above: quote the likely range and its middle.`}>
            <${Waterfall} run=${run.data} />
          <//>
          <${Card} id="table" title="Table"
              action=${html`<button type="button" class="btn btn-primary btn-xs" onClick=${() => downloadCsv(pkgScenario)}>
                <${Icon} name="download" size=${15} /><span>Download CSV</span></button>`}>
            <div class="table-wrap">
              <table class="table">
                <caption class="visually-hidden">Homes added by reform, each alone: likely range and change from the baseline</caption>
                <thead><tr>
                  <th scope="col">Reform</th><th scope="col" class="num">Low (P10)</th><th scope="col" class="num">Middle (P50)</th>
                  <th scope="col" class="num">High (P90)</th><th scope="col" class="num">Change, middle</th><th scope="col">Verdict</th>
                </tr></thead>
                <tbody>
                  ${bench.map((r) => {
                    const name = reformById(r.key)?.name || r.key;
                    if (r.nm && !r.hidden) {
                      return html`<tr data-key=${r.key} data-hidden="true">
                        <th scope="row">${name}<span class="headline-sub">${r.nm.text}</span></th>
                        <td class="num" colspan="4">${r.nm.label}</td>
                        <td data-testid="not-measured-verdict">${r.nm.label}</td>
                      </tr>`;
                    }
                    if (r.hidden) {
                      return html`<tr data-key=${r.key} data-hidden="true">
                        <th scope="row">${name}<span class="headline-sub">${r.hidden.label}</span></th>
                        <td class="num">${r.hidden.not_shown}</td>
                        <td class="num">${r.hidden.not_shown}</td>
                        <td class="num">${r.hidden.not_shown}</td>
                        <td class="num">${r.hidden.not_shown}</td>
                        <td data-testid=${r.nm ? "not-measured-verdict" : null}>${r.nm ? r.nm.label : r.hidden.hidden_word}</td>
                      </tr>`;
                    }
                    return html`<tr data-key=${r.key}>
                      <th scope="row">${name}${r.view?.partial && html`<span class="headline-sub" data-testid="tod-compare-partial-label">${r.view.label}</span>`}</th>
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
            <p class="card-sub">The CSV holds every state and county record of the five-reform run, each stamped with the code, data and assumption fingerprints.</p>
          <//>
          <${PanelHead} of="sure" />
          <${ComparisonFold} id="cmp-more" title="More comparisons"
              sub="How the reforms add up (last in vs alone), and whether their order holds. Computed when opened; the first time can take about a minute.">
            <${InteractionWaterfall} state=${sc.state} h=${3}
              hidden=${Object.fromEntries(bench.filter((r) => r.hidden).map((r) => [r.key, r.hidden]))} />
            <${RankingStability} state=${sc.state} h=${3} />
          <//>
          <${BudgetFold} state=${sc.state} />`}
    <//>`;
}
