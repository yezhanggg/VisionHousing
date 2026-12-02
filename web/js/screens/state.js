/**
 * Mode 1, State (home). The map shades each county by the homes the scenario adds there.
 *   left panel   "Scenario": state picker, reform switches, Back to baseline, All five reforms,
 *                and under them the folded "Variants · More scenarios" group, never the
 *                headline (the state's bills, shown as what-ifs that did not pass, and the
 *                extra scenarios of ui/extras.js), the folded "Score a bill" section
 *                (ui/bill-score.js: live app only, an AI proposes levers from a bill, a script
 *                checks each quote, the reader confirms, the engine runs them), then the folded
 *                Current law note
 *                (ui/current-law.js). A switch that
 *                reaches the same lots as a reform that is on is greyed out with its reason
 *                (the back end refuses that package); "All five reforms" stays the benchmarks.
 *                On the static site the panel says up front what it holds ("On this site: one
 *                reform, or all five"). A switch whose press would make a mix the export did
 *                not save (`useUnsaved`) shows no warning while the saved mix is on: only when it
 *                is focused or pressed does it grey and give the reason, as its hint, and the
 *                press does nothing.
 *   right panel  "Results". Its header holds Expand / Collapse, Present (the story), the Share
 *                and export menu and "County table", with a loading bar while the engine runs.
 *                A scored bill's card (ui/bill-score.js) heads the results, and the folded AI
 *                draft of the brief and story (ui/ai-brief.js, every number checked against
 *                the engine) sits below them; both only in the live app with the assistant on.
 *                Preview (the default, narrow): the headline range, the change from the
 *                baseline, the top counties, one line of why and one of limits
 *                (`StatePreview`). Expanded (wide, in columns): the tabs below (Left / Right
 *                arrows move between them):
 *                  Results   one headline number (homes added, a likely range) with its
 *                            evidence-grade chip (ui/spine.js `EvidenceChip`), and the
 *                            engine's sentence; with one reform on, the decision view
 *                            (ui/decision.js: question, answer by year, where and why, what
 *                            to change, use it); then the three key figures (baseline, homes
 *                            added, change), then each reform alone as bars, then the verdict
 *                            per reform (each opens to say why); at the end the folded brief
 *                            preview, the slide deck as live small cards (ui/brief.js)
 *                  Counties  counties ranked by homes added, per 1,000 homes or as a share of
 *                            the baseline (top or bottom ten, ui/rankings.js); press one to
 *                            centre it on the map
 *                  Why and limits  a reform alone: its top drivers (the sensitivity tornado);
 *                            several: how the package adds up, with links to each reform's
 *                            drivers; then what the model cannot tell you, grouped and folding
 *                A picked county replaces either form with the county panel (Esc closes it);
 *                "County table" shows every county as a table (the map's twin).
 * Numbers move from their old to their new text when the scenario changes (ui/motion.js).
 *
 * Data: POST /run (the scenario, with its explanation) and the map reply the shell loaded
 * (GET /states/{st}/map). Every number is the engine's text.
 */
import { BENCHMARK_IDS, BILL_STATUS, reformById, reformsFor } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { canShow, IS_STATIC, LOCAL_LINE, rankingStability } from "../lib/api.js";
import { learn, numberOf, useRun } from "../lib/data.js";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import {
  attention,
  backToBaseline,
  callAttention,
  defaultReform,
  hrefFor,
  panelWide,
  prefs,
  scenario,
  setPref,
  setReforms,
  toggleReform,
  updateScenario,
} from "../state/store.js";
import { BaselineCard, HearingButton, ScopeNote } from "../ui/baseline-card.js";
import { Empty, RangeBar, scaleOf, Status, Switch } from "../ui/bits.js";
import { BriefFold } from "../ui/brief.js";
import { HBars } from "../ui/charts.js";
import { CountyPanel } from "../ui/county-panel.js";
import { CountyTable } from "../ui/county-table.js";
import { DecisionView } from "../ui/decision.js";
import { CurrentLawNote } from "../ui/current-law.js";
import { EvidenceChip } from "../ui/spine.js";
import { COMPARISONS_WAIT, useComparison } from "../ui/comparisons.js";
import { Gap } from "../ui/gap.js";
import { HiddenRange, hiddenView, PackageNotes, PartialLabel, statusView } from "../ui/tod-status.js";
import { Dock, ResultActions } from "../ui/dock.js";
import { StateChooser } from "../ui/state-chooser.js";
import { ExpandHint, OneLine, PreviewCard, TopCounties } from "../ui/preview.js";
import { Icon } from "../ui/icons.js";
import { Ticker, useHeightMorph } from "../ui/motion.js";
import { panelProps, Tabs } from "../ui/panel.js";
import { Explain, Num, Term } from "../ui/popover.js";
import { Rankings } from "../ui/rankings.js";
import { ExtraSwitches, OutsideCount, overlapReason, useCatalog } from "../ui/extras.js";
import { BillCard, BillScore } from "../ui/bill-score.js";
import { AiBrief } from "../ui/ai-brief.js";

const TERMS = { baseline: "baseline", added: "unit", pct_change: "range" };

export const STATIC_MIXES_NOTE = `On this site: one reform, or all five. Other mixes: ${LOCAL_LINE}`;
const NOT_SAVED = LOCAL_LINE;

/** The reforms a press on `id` would leave on (the same rule as `toggleReform` in state/store.js). */
function afterToggle(reforms, id) {
  if (reforms.includes(id)) return reforms.filter((r) => r !== id);
  const family = reformById(id)?.family;
  return [...reforms.filter((r) => reformById(r)?.family !== family), id];
}

/**
 * Static site only: the switches whose press would leave a mix this export did not save (a
 * set of reform ids). Nothing is greyed while the scenario in view is itself not saved (for
 * example a link with changed assumptions), so the reader can always find a way back.
 */
function useUnsaved(sc, ids) {
  const [blocked, setBlocked] = useState(new Set());
  const key = `${sc.state}|${sc.reforms.join(",")}|${JSON.stringify(sc.overrides)}|${sc.preset || "central"}|${ids.join(",")}`;
  useEffect(() => {
    if (!IS_STATIC) return undefined;
    let live = true;
    (async () => {
      const now = await canShow(sc);
      const out = new Set();
      if (now) {
        const checks = await Promise.all(ids.map((id) => canShow({ ...sc, reforms: afterToggle(sc.reforms, id) })));
        ids.forEach((id, i) => !checks[i] && out.add(id));
      }
      if (live) setBlocked(out);
    })();
    return () => {
      live = false;
    };
  }, [key]);
  return blocked;
}

/**
 * "More scenarios": one closed fold under the benchmark switches, holding the state's bills
 * (Pennsylvania) and the extra scenarios (ui/extras.js). It opens by itself when one of them is
 * on, so a scenario never hides what it has switched on.
 */
function MoreScenarios({ sc, bills, catalog, row }) {
  const n = bills.length + catalog.extras.length;
  if (!n) return null;
  const anyOn = [...bills, ...catalog.extras].some((x) => sc.reforms.includes(x.id));
  return html`<details class="extra-group more-scenarios spine-variants" data-testid="extra-scenarios" open=${anyOn}>
    <summary><span>Variants · More scenarios</span><span class="limit-count">${n}</span><span class="spine-fold-tag">never the headline</span></summary>
    ${bills.length > 0 &&
    html`<div class="group" role="group" aria-labelledby="reforms-label-bills">
      <p class="field-label" id="reforms-label-bills">Pennsylvania bills: ${BILL_STATUS}; what-ifs</p>
      <div class="switches is-compact">${bills.map(row)}</div>
    </div>`}
    <${ExtraSwitches} sc=${sc} catalog=${catalog} />
  </details>`;
}

/**
 * The left panel's content on State and Compare (the state chooser sits above it, at the top
 * of the panel): the five benchmark switches as compact rows (name and one short line; the
 * whole description is the row's tooltip), the two quick buttons on the group's title line,
 * then the closed "More scenarios" fold.
 */
export function ScenarioBody() {
  const sc = scenario.value;
  const offered = reformsFor(sc.state);
  const catalog = useCatalog(sc.state);
  const bench = offered.filter((r) => r.group === "benchmark");
  const bills = offered.filter((r) => r.group === "bill");
  const allFive = BENCHMARK_IDS.every((id) => sc.reforms.includes(id)) && sc.reforms.length === BENCHMARK_IDS.length;
  const card = useRef(null);
  const unsaved = useUnsaved(sc, offered.map((r) => r.id));
  // The switch focused or pressed (static site): only it shows the "not saved" hint.
  const [touched, setTouched] = useState("");
  const press = (id) => (unsaved.has(id) ? setTouched(id) : toggleReform(id));
  // "Choose in Scenario" (the results' prompt): open the panel, flash it, focus its first switch.
  const ask = attention.value;
  useEffect(() => {
    if (ask.id !== "scenario") return undefined;
    if (prefs.value.leftMin) setPref({ leftMin: false });
    const t = setTimeout(() => {
      const el = card.current;
      if (!el) return;
      el.classList.remove("is-flash");
      void el.offsetWidth;
      el.classList.add("is-flash");
      el.querySelector(".switch")?.focus();
    }, 80);
    return () => clearTimeout(t);
  }, [ask.n]);
  const row = (r) => html`<div key=${r.id} data-unsaved=${IS_STATIC ? String(unsaved.has(r.id)) : undefined}
      onFocusCapture=${() => setTouched(r.id)} onBlurCapture=${() => setTouched((t) => (t === r.id ? "" : t))}>
    <${Switch} on=${sc.reforms.includes(r.id)} label=${r.name} caption=${r.hint || r.line} tip=${r.line}
    id=${r.id} onToggle=${() => press(r.id)}
    reason=${(sc.reforms.includes(r.id) ? "" : overlapReason(catalog.blockers(r.id, sc.reforms))) || (unsaved.has(r.id) && touched === r.id ? NOT_SAVED : "")} /></div>`;
  return html`<div class="scenario-body" ref=${card}>
    ${IS_STATIC && html`<p class="static-mixes" data-testid="static-mixes">${STATIC_MIXES_NOTE}</p>`}
    <div class="group" role="group" aria-labelledby="reforms-label-0">
      <div class="group-head">
        <p class="field-label" id="reforms-label-0">Benchmark reforms</p>
        <span class="group-quick">
          <button type="button" class="btn btn-ghost btn-xs" aria-label="All five reforms" title="Switch on all five benchmark reforms"
            onClick=${() => setReforms([...BENCHMARK_IDS])} disabled=${allFive}>All five</button>
          <button type="button" class="btn btn-ghost btn-xs" aria-label="Back to baseline" title="Switch every reform off (current law)"
            onClick=${backToBaseline} disabled=${sc.reforms.length === 0 && Object.keys(sc.overrides).length === 0}>
            <${Icon} name="reset" size=${13} /><span>Baseline</span></button>
        </span>
      </div>
      <div class="switches is-compact">${bench.map(row)}</div>
    </div>
    <${MoreScenarios} sc=${sc} bills=${bills} catalog=${catalog} row=${row} />
    <${BillScore} />
    <${CurrentLawNote} state=${sc.state} />
  </div>`;
}

/** The folded Scenario box's key words: "Baseline", "1 reform on", "3 reforms on". */
export function reformsOnWords(n) {
  return n ? `${n} ${n === 1 ? "reform" : "reforms"} on` : "Baseline";
}

/** The reform the map's prompt suggests: the first benchmark. */
function suggestion() {
  const r = reformById(BENCHMARK_IDS[0]);
  return r ? { id: r.id, name: r.name, short: r.short } : null;
}

/** No reform on: say so, and offer the next step. */
function StartPrompt({ text }) {
  const s = suggestion();
  return html`<div class="start-prompt">
    <p class="start-text">${text}</p>
    <div class="start-actions">
      ${s && html`<button type="button" class="btn btn-primary btn-xs" onClick=${() => toggleReform(s.id)}>Switch on ${s.name}</button>`}
      <button type="button" class="btn btn-quiet btn-xs" onClick=${() => setReforms([...BENCHMARK_IDS])}>Switch on all five</button>
      <button type="button" class="btn btn-ghost btn-xs" onClick=${() => callAttention("scenario")}>Choose in Scenario</button>
    </div>
  </div>`;
}

/**
 * Nothing switched on: the five benchmarks as five rows, each with its likely range alone
 * (the server's ranking check, `ranking.benchmark.ranges`: the same records the Compare
 * screen's ranking card shows), and one press switches a reform on. Until the ranges arrive
 * (or where this build has none) each row says so with the one gap component.
 */
function FiveChooser({ state }) {
  const st = useComparison(state, "ranking");
  const r = rankingStability(st.data);
  const ranges = r?.benchmark?.ranges || {};
  const rows = BENCHMARK_IDS.map((id) => reformById(id)).filter(Boolean);
  const gap = st.loading
    ? html`<${Gap} kind="working">reading the range<//>`
    : html`<${Gap} kind=${st.localOnly ? "not_built" : "unknown"}>range not read here<//>`;
  return html`<div class="five-chooser" data-testid="five-chooser">
    <p class="start-text">Pick a reform to see how many homes it adds. Each alone, against the baseline:</p>
    <ul class="five-rows">
      ${rows.map((x) => {
        const n = ranges[x.id];
        const nm = (r?.not_measured || []).some((m) => m === x.id || m?.key === x.id || m?.reform === x.id);
        return html`<li><button type="button" class="five-row" data-reform=${x.id} onClick=${() => toggleReform(x.id)}>
          <span class="five-name">${x.name}</span>
          <span class="five-range">${nm ? html`<${Gap} kind="unknown">not measured statewide<//>` : n?.likely ? html`${n.likely}<span class="five-mid">, middle ${n.shown?.p50}</span>` : gap}</span>
        </button></li>`;
      })}
    </ul>
    ${st.loading && !IS_STATIC && html`<p class="card-sub">${COMPARISONS_WAIT}</p>`}
    <div class="start-actions">
      <button type="button" class="btn btn-quiet btn-xs" onClick=${() => setReforms([...BENCHMARK_IDS])}>Switch on all five</button>
      <button type="button" class="btn btn-ghost btn-xs" onClick=${() => callAttention("scenario")}>Choose in Scenario</button>
    </div>
  </div>`;
}

/** One reform's verdict: the word in view, the reason one press away. */
function VerdictRow({ v }) {
  const [open, setOpen] = useState(false);
  const id = `verdict-${v.key}`;
  return html`<li class=${`verdict verdict-col ${open ? "is-open" : ""}`}>
    <button type="button" class="verdict-top" aria-expanded=${open ? "true" : "false"} aria-controls=${id}
        onClick=${() => setOpen(!open)}>
      <span>${reformById(v.key)?.name || v.title}</span>
      <span class="verdict-end"><strong class="verdict-word">${v.word}</strong>
        <${Icon} name="chevronDown" size=${14} /></span>
    </button>
    <div class="verdict-more" id=${id} hidden=${!open}>
      <span class="verdict-why">${v.why.text}</span>
      <a class="verdict-link" href=${hrefFor("reform", v.key)}>Funnel and drivers<${Icon} name="chevronRight" size=${14} /></a>
    </div>
  </li>`;
}

function HeadlineRow({ item, n, hidden = null }) {
  const label = item.label.text;
  const sh = item.shown;
  // A reform whose statewide range is hidden (transit status) shows its measured contribution
  // and "Not shown" instead (api/status_view.py).
  const off = hidden && item.key !== "baseline";
  if (off) {
    const text = item.key === "added" ? hidden.measured.text : hidden.not_shown;
    return html`<div class="headline-row" data-key=${item.key} data-hidden="true">
      <dt class="headline-label"><${Term} id=${TERMS[item.key] || "range"}>${label}<//></dt>
      <dd class="headline-value">
        ${item.key === "added" && n ? html`<${Num} of=${label} n=${{ ...n, shown: text }} text=${text} size="lg" />` : html`<strong>${text}</strong>`}
        <span class="headline-sub">${hidden.label}</span>
      </dd>
    </div>`;
  }
  // The baseline leads with its middle estimate; homes added and the change lead with the range.
  const main = item.key === "baseline" ? sh.p50 : `${sh.p10} to ${sh.p90}`;
  const sub = item.key === "baseline" ? `likely ${sh.p10} to ${sh.p90}` : `middle ${sh.p50}`;
  const [lo, hi] = scaleOf([item]);
  const payload = n ? { ...n, shown: sh } : null;
  return html`<div class="headline-row" data-key=${item.key}>
    <dt class="headline-label"><${Term} id=${TERMS[item.key] || "range"}>${label}<//></dt>
    <dd class="headline-value">
      <${Num} of=${label} n=${payload} text=${main} size="lg" />
      <span class="headline-sub">${sub}</span>
      <${RangeBar} label=${label} n=${item} lo=${lo} hi=${hi} />
    </dd>
    <dd class="headline-explain"><${Explain} of=${label} n=${payload} /></dd>
  </div>`;
}

/**
 * Three tabs (were five): Rankings is "Counties"; Drivers and Limits are one tab, "Why and
 * limits"; the brief preview is a fold at the end of Results. Nothing was removed.
 */
const RESULT_TABS = [
  { id: "results", label: "Results" },
  { id: "counties", label: "Counties" },
  { id: "why", label: "Why and limits" },
];

/** Each reform switched on, run alone, as bars (the engine's middle estimate and range). */
function ByReform({ run, sc }) {
  const items = sc.reforms
    .map((k) => {
      const n = numberOf(run.data, `reform_results.${k}.added`);
      const off = hiddenView(run.data, k);
      if (off && n) return { key: k, label: reformById(k)?.name || k, value: n.p50, text: off.measured.text };
      return n?.shown ? { key: k, label: reformById(k)?.name || k, value: n.p50, text: `${n.shown.p10} to ${n.shown.p90}` } : null;
    })
    .filter(Boolean);
  if (items.length < 2) return null;
  return html`<${HBars} title="Each reform alone: homes added" items=${items}
    note="Bars show the middle estimate; the words give the likely range. Reforms that reach the same lots overlap, so these do not add up to the package." />`;
}

/** The headline: one number, one sentence, then the key figures, a chart, and the details. */
function ResultsTab({ run: given, sc, map, held = false }) {
  // `held`: the run is in but the map reply the decision view also reads is not (a first
  // load). The skeleton stays until both are in, so the view never grows under the reader.
  const run = held && given.data && !given.error ? { ...given, data: null, loading: true } : given;
  const e = run.data?.explanation;
  const items = e?.headline?.numbers || [];
  const verdicts = e?.verdicts || {};
  const lead = items.find((x) => x.key === "added") || items.find((x) => x.key === "baseline");
  const hidden = sc.reforms.length === 1 ? hiddenView(run.data, sc.reforms[0]) : null;
  return html`${!run.data || run.error
      ? html`<${Status} state=${run} what="the results" lines=${4}>Running the engine… A large state can take a minute.<//>`
      : null}
    ${run.data && !e && html`<p class="status-line is-error">The engine sent numbers but no explanation (${run.data.explanation_status}).</p>`}
    ${hidden && html`<${HiddenRange} view=${hidden} />`}
    ${lead && !(hidden && lead.key === "added") &&
    html`<div class="lead">
      <p class="lead-label">${lead.key === "added" ? "Homes added, likely range" : "Baseline homes, middle estimate"}</p>
      <p class="lead-number"><${Ticker} text=${lead.key === "added" ? `${lead.shown.p10} to ${lead.shown.p90}` : lead.shown.p50} live=${true} /></p>
      ${lead.key === "added" && html`<${EvidenceChip} map=${map} />`}
    </div>`}
    ${run.data && sc.reforms.length > 1 && html`<${PackageNotes} run=${run.data} />`}
    ${run.data && sc.reforms.map((id) => html`<${PartialLabel} key=${`partial-${id}`} view=${statusView(run.data, id)} named=${sc.reforms.length > 1} />`)}
    ${e && html`<p class="sentence" data-testid="headline-sentence">${hidden ? hidden.text : e.headline.sentence.text}</p>`}
    ${e && sc.reforms.length === 0 && html`<${FiveChooser} state=${sc.state} />`}
    ${e && sc.reforms.length === 1 && html`<${DecisionView} run=${run} map=${map} id=${sc.reforms[0]} compact=${true} />`}
    ${e && sc.reforms.map((id) => html`<${OutsideCount} key=${id} run=${run.data} id=${id} />`)}
    ${e && sc.reforms.map((id) => html`<${ScopeNote} key=${`scope-${id}`} run=${run.data} id=${id} />`)}
    ${e && sc.reforms.length === 1 && items.length > 0 && html`<h2 class="section-head">Key figures</h2>`}
    ${items.length > 0 &&
    html`<dl class="headline">
      ${items.map((item) => html`<${HeadlineRow} item=${item} n=${e.numbers?.[item.ref]} hidden=${hidden} />`)}
    </dl>`}
    ${e && html`<${BaselineCard} state=${sc.state} compact=${true} />`}
    ${e && html`<${ByReform} run=${run} sc=${sc} />`}
    ${Object.keys(verdicts).length > 0 &&
    html`<div class="verdicts">
      <p class="field-label">Verdict by reform, each alone · press one for why</p>
      <ul class="verdict-list">
        ${Object.values(verdicts).map((v) => {
          const off = hiddenView(run.data, v.key);
          return html`<${VerdictRow} key=${v.key} v=${off ? { ...v, word: off.hidden_word, why: { text: off.text } } : v} />`;
        })}
      </ul>
    </div>`}`;
}

/** Top drivers of a reform alone (the sensitivity tornado), or how a package adds up. */
function DriversTab({ run, sc }) {
  const e = run.data?.explanation;
  const one = sc.reforms.length === 1 ? sc.reforms[0] : "";
  const [hot, setHot] = useState(-1);
  if (!sc.reforms.length) return html`<${StartPrompt} text="Switch a reform on to see what drives its result." />`;
  if (!run.data) {
    return html`<${Status} state=${run} what="the drivers">Ranking the drivers… This reruns the reform once per input; a large state can take a few minutes.<//>`;
  }
  const off = one ? hiddenView(run.data, one) : null;
  if (off) return html`<${HiddenRange} view=${off} testid="tod-hidden-drivers" />`;
  const d = one ? e?.drivers?.[one] : null;
  if (one && !d?.items?.length) return html`<${Empty} kind="unknown">No drivers in the engine's reply for this reform.<//>`;
  if (d) {
    const vals = d.items.flatMap((x) => [x.total_low, x.total_high]).concat([d.central_total]);
    const lo = Math.min(0, ...vals);
    const hi = Math.max(0, ...vals);
    const at = (v) => `${(100 * (v - lo)) / (hi - lo || 1)}%`;
    return html`<p class="card-sub">${d.lead.text}</p>
      <ol class="driver-list" onMouseLeave=${() => setHot(-1)}>
        ${d.items.map((x, i) => {
          const a = Math.min(x.total_low, x.total_high);
          const b = Math.max(x.total_low, x.total_high);
          return html`<li class=${`driver-row ${hot === i ? "is-hot" : ""}`} tabindex="0"
              onMouseEnter=${() => setHot(i)} onFocus=${() => setHot(i)} onBlur=${() => setHot(-1)}>
            <p class="driver-label">${x.rank}. ${x.label}</p>
            <div class="tornado-bar" role="img" aria-label=${x.text.text}>
              <span class="tornado-band" style=${`left: ${at(a)}; width: calc(${at(b)} - ${at(a)})`}></span>
              <span class="tornado-mid" style=${`left: ${at(d.central_total)}`}></span>
            </div>
            <p class="driver-text">${x.text.text}</p>
          </li>`;
        })}
      </ol>
      <a class="btn btn-quiet btn-xs" href=${hrefFor("reform", one)}>All drivers and assumptions<${Icon} name="chevronRight" size=${14} /></a>`;
  }
  const w = e?.waterfall;
  return html`<p class="card-sub">Drivers are ranked for one reform at a time. Together, the reforms add up like this:</p>
    ${w?.steps?.length > 0 &&
    html`<ol class="driver-list">
      ${w.steps.map(
        (st) => html`<li class=${`driver-row is-${st.kind}`}>
          <p class="driver-label">${st.label.text}</p>
          <p class="driver-text"><${Num} of=${st.label.text} n=${numberOf(run.data, st.ref) || st}
            text=${st.shown?.p10 !== undefined ? `${st.shown.p10} to ${st.shown.p90}` : st.shown?.value} /></p>
        </li>`,
      )}
    </ol>`}
    <p class="field-label">Drivers of each reform</p>
    <ul class="link-list">
      ${sc.reforms.map((id) => html`<li><a href=${hrefFor("reform", id)}>${reformById(id)?.name || id}</a></li>`)}
    </ul>`;
}

/** What the model cannot tell you: general limits, the baseline's, each reform's. */
function LimitsTab({ run, sc }) {
  const l = run.data?.explanation?.limits;
  if (!l) return html`<${Status} state=${run} what="the limits" />`;
  const groups = [l.general, l.baseline, sc.reforms.length > 1 ? l.package : null, ...sc.reforms.map((id) => l.reforms?.[id])]
    .filter((g) => g?.items?.length);
  return html`${groups.map(
    (g, i) => html`<details class="limit-group" open=${i === 0}>
      <summary>${g.title}<span class="limit-count">${g.items.length}</span></summary>
      <ul class="limits-list">${g.items.map((t) => html`<li>${t.text}</li>`)}</ul>
    </details>`,
  )}
  <p class="method-link"><a href=${hrefFor("method")}>How the method works: Methods & GitHub</a></p>`;
}

/** The right panel's tabs. */
function ResultsTabs({ run, map, onOpen }) {
  const sc = scenario.value;
  const e = run.data?.explanation;
  const [tab, setTab] = useState("results");
  const [briefOpen, setBriefOpen] = useState(false);
  // One reform on: its decision view reads the map reply too. On a first load (no map reply
  // yet) the results wait for both, so nothing grows under the reader (no load shift). The
  // foot (brief, funnel) comes with the results, so it is never pushed down under the reader.
  const held = sc.reforms.length === 1 && Boolean(map?.loading) && !map?.data;
  // The first reform switched on (or a new tab) changes the body: its height glides.
  const body = useRef(null);
  useHeightMorph(body, `${tab}|${sc.reforms.length > 0}|${Boolean(e) && !held}`);
  // Drivers and the brief ask for the drivers run of a reform alone (as the Slides view does);
  // it is only asked for once "Why and limits" or the brief preview is opened.
  const wantsDrivers = tab === "why" || (tab === "results" && briefOpen);
  const deep = useRun(sc, { drivers: sc.reforms.length === 1, skip: !wantsDrivers });
  const deepRun = deep.data ? deep : run;
  const panel = (id, content) =>
    html`<div ...${panelProps("results", id, tab)}>${tab === id ? content : null}</div>`;
  return html`<div class=${`results-tabs ${run.loading && run.data ? "is-updating" : ""}`} ref=${body}
      aria-busy=${run.loading || (wantsDrivers && deep.loading) ? "true" : "false"}>
    <${Tabs} group="results" label="Results views" tabs=${RESULT_TABS} current=${tab} onChange=${setTab} />
    ${panel("results", html`<${ResultsTab} run=${run} sc=${sc} map=${map} held=${held} />
      ${e && !held && html`<${BriefFold} run=${deep.loading && !deep.data ? deep : deepRun} onOpen=${setBriefOpen} />`}`)}
    ${panel("counties", html`<${Rankings} map=${map} onPick=${onOpen} />`)}
    ${panel("why", html`<h2 class="section-head">Drivers</h2>
      <${DriversTab} run=${deep.loading && !deep.data ? deep : deepRun} sc=${sc} />
      <h2 class="section-head">What the model cannot tell you</h2>
      <${LimitsTab} run=${run} sc=${sc} />`)}
    ${!held && !(run.loading && !run.data) && html`<div class="dock-foot">
      <${HearingButton} sc=${sc} />
      <a class="btn btn-primary btn-xs" href=${hrefFor("reform", defaultReform())}>
        <span>See the funnel</span><${Icon} name="chevronRight" size=${16} />
      </a>
    </div>`}
  </div>`;
}

/**
 * The right panel's Preview on State: the headline range, the change from the baseline, the
 * top counties, and one line each of why and limits. With no reform on: the baseline and the
 * five reforms to pick from. "Expand" opens the full detail (`ResultsTabs`).
 */
function StatePreview({ run, map, sc, onPick }) {
  const e = run.data?.explanation;
  // A reform on and its map reply still on its way (a first load): the cards wait for both,
  // so the top counties never push the others down under the reader (no load shift).
  const held = sc.reforms.length > 0 && Boolean(map?.loading) && !map?.data;
  if (!run.data || run.error || held) {
    return html`<${Status} state=${held && run.data && !run.error ? { ...run, data: null, loading: true } : run} what="the results" lines=${3}>Running the engine… A large state can take a minute.<//>`;
  }
  if (!e) return html`<p class="status-line is-error">The engine sent numbers but no explanation (${run.data.explanation_status}).</p>`;
  const items = e.headline?.numbers || [];
  const pick = (k) => items.find((x) => x.key === k)?.shown;
  const hidden = sc.reforms.length === 1 ? hiddenView(run.data, sc.reforms[0]) : null;
  const l = e.limits || {};
  const limit = (sc.reforms.length === 1 ? l.reforms?.[sc.reforms[0]] : null)?.items?.[0]?.text || l.general?.items?.[0]?.text || "";
  if (!sc.reforms.length) {
    const base = pick("baseline");
    return html`<div class="pv">
      ${base && html`<${PreviewCard} label="Baseline homes, middle estimate" text=${base.p50} sub=${`likely ${base.p10} to ${base.p90}`} testid="pv-lead" />`}
      <${FiveChooser} state=${sc.state} />
      <${ExpandHint} />
    </div>`;
  }
  const added = pick("added");
  const pct = pick("pct_change");
  return html`<div class="pv">
    ${hidden
      ? html`<${HiddenRange} view=${hidden} />`
      : added && html`<${PreviewCard} label="Homes added, likely range" text=${`${added.p10} to ${added.p90}`} sub=${`middle ${added.p50}`} live=${true} testid="pv-lead"><${EvidenceChip} map=${map} /><//>`}
    ${!hidden && pct && html`<${PreviewCard} label="Change vs baseline" text=${`${pct.p10} to ${pct.p90}`} sub=${`middle ${pct.p50}`} testid="pv-change" />`}
    <${TopCounties} map=${map.data} onPick=${onPick} />
    <${OneLine} label="Why" text=${hidden ? hidden.text : e.headline?.sentence?.text} testid="pv-why" />
    <${OneLine} label="Limits" text=${limit} testid="pv-limits" />
    <${ExpandHint} />
  </div>`;
}

/** The State mode: the scenario on the left, the results (or the open county) on the right. */
export function StateMode({ map, picked, pick, close, table, setTable, toggleTable }) {
  const sc = scenario.value;
  const run = useRun(sc);
  useEffect(() => learn(run.data), [run.data]);
  const e = run.data?.explanation;
  // The header line counts the five benchmark reforms apart from the state bills and the
  // extra scenarios (the catalogue is read so the extras' count is ready when one is on).
  void useCatalog(sc.state);
  const benchOn = sc.reforms.filter((id) => BENCHMARK_IDS.includes(id)).length;
  const otherOn = sc.reforms.length - benchOn;
  const onWords = [
    `${benchOn} of the ${BENCHMARK_IDS.length} benchmark reforms on`,
    otherOn ? `${otherOn} other scenario${otherOn > 1 ? "s" : ""} on` : "",
  ].filter(Boolean).join(" · ");
  const added = e?.headline?.numbers?.find((x) => x.key === "added");
  const row = map.data?.counties.find((c) => c.fips === picked);
  const chip = added ? `${added.shown.p10} to ${added.shown.p90}` : e ? "No reform on" : "";
  let right;
  if (picked) {
    right = html`<${CountyPanel} key=${picked} sc=${sc} fips=${picked} row=${row} ids=${map.data?.ids}
      run=${run.data} onClose=${close} />`;
  } else if (table && map.data) {
    right = html`<${CountyTable} map=${map.data} onOpen=${pick} selected=${picked} />
      <div class="dock-foot"><button type="button" class="btn btn-quiet btn-xs" onClick=${() => setTable(false)}>
        <${Icon} name="chevronLeft" size=${15} /><span>Back to the results</span></button></div>`;
  } else if (panelWide.value) {
    right = html`<${ResultsTabs} run=${run} map=${map} onOpen=${pick} />`;
  } else {
    right = html`<${StatePreview} run=${run} map=${map} sc=${sc} onPick=${pick} />`;
  }
  // A scored bill's scenario (ui/bill-score.js): its confirmed levers and quotes head the
  // results; the AI draft of the brief (ui/ai-brief.js) sits below them, beside the fixed-rule
  // brief. Both are absent when the assistant setting is off.
  if (!picked && !table) right = html`<${BillCard} sc=${sc} />${right}<${AiBrief} sc=${sc} />`;
  return html`<${Dock} side="left" mode="state" title="Scenario" icon="sliders"
      sub=${sc.reforms.length ? onWords : "Pick a state and switch reforms on."}
      chip=${reformsOnWords(sc.reforms.length)} lead=${html`<${StateChooser} state=${sc.state} />`}>
      <${ScenarioBody} />
    <//>
    <${Dock} side="right" mode=${picked ? "county" : table ? "table" : "state"} title="Results" icon="chart"
      sub=${`${stateName(sc.state)} · ${e?.span || "five years"}`} chip=${chip}
      busy=${run.loading || map.loading} actions=${html`<${ResultActions} table=${{ open: table, onToggle: toggleTable, ready: Boolean(map.data) }} />`}>
      ${right}
    <//>`;
}
