/**
 * The left panel: every control of the tool, one panel shared by every tool screen, read top to
 * bottom as "pick reforms → pick a state → choose what to see".
 *
 *   1 Reforms   the five benchmark reforms as switch rows; each row shows that reform's middle
 *               estimate of homes added in the state in view (alone, against the baseline: the
 *               server's ranking check, the same records the Compare screen's ranking card and
 *               the results' five rows show). "All five" and "Clear" sit on the title line.
 *   2 State     the US as small squares beside a wheel of the covered states
 *               (ui/state-chooser.js), then the county search.
 *   3 Show      what the map and the results panel show: The answer (the State screen),
 *               Compare reforms (Compare), How it works (Reform: the funnel and assumptions of
 *               the first reform on, else ADU), One place (Place), Year by year (the Projection
 *               layer on the answer). Each row is a link to the same address as before, so
 *               Back, a new tab and a shared link work as they did.
 *   Settings for this view   the screen's own controls (Reform: the reform picker, its funnel
 *               steps and assumptions; Place: the place search), only where it has some.
 *   Map         the shell's folded "Map" section (ui/map-shows.js).
 *   More        folded: Current law (the baseline), the state's bills and extra scenarios
 *               (never the headline), Score a bill (live app with the assistant on).
 *   foot        one grey line: frozen at <as-of> · run <id> (the same run id the exports and
 *               the question box print), and the guided tour.
 *
 * Nothing here makes a number: the middles are the engine's own text.
 */
import "../../css/controls.css";
import { BENCHMARK_IDS, BILL_STATUS, reformById, reformsFor } from "../content/reforms.js";
import { asOf, canShow, IS_STATIC, rankingStability } from "../lib/api.js";
import { BENCHMARKS, presetOf, runId, runKey } from "../lib/answers.js";
import { shortRun } from "../lib/ask-links.js";
import { useRun } from "../lib/data.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import {
  attention,
  backToBaseline,
  defaultReform,
  hrefFor,
  prefs,
  route,
  scenario,
  setPref,
  setReforms,
  toggleReform,
} from "../state/store.js";
import { Switch } from "./bits.js";
import { BillScore } from "./bill-score.js";
import { useComparison } from "./comparisons.js";
import { CurrentLawNote } from "./current-law.js";
import { ExtraSwitches, overlapReason, useCatalog } from "./extras.js";
import { Icon } from "./icons.js";
import { showYears } from "./map-shows.js";
import { yearView } from "./map-state.js";
import { EvidencePortal } from "./evidence-legend.js";
import { StateChooser } from "./state-chooser.js";
import { openTour, tabHref } from "./topbar.js";

/**
 * Static site: what it holds, in plain words. The line is on screen from the start, and every
 * switch whose press would make a mix this site does not hold is greyed out with this line as
 * its reason (`aria-describedby` on `STATIC_MIXES_ID`), so the reason never appears only on
 * focus and nothing changes under a screen reader.
 */
export const STATIC_MIXES_NOTE = "On this site: one reform, or all five. Other mixes run only in the local app, so their switches are greyed here.";
const STATIC_MIXES_ID = "static-mixes-why";

/** The folded panel's key words: "Baseline", "1 reform on", "3 reforms on". */
export function reformsOnWords(n) {
  return n ? `${n} ${n === 1 ? "reform" : "reforms"} on` : "Baseline";
}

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
 * Each benchmark reform's middle estimate alone in this state ("+4,570"), from the ranking
 * check. Empty while it loads or where this build has none, so a row never changes height.
 */
function useMiddles(state) {
  const st = useComparison(state, "ranking");
  const r = rankingStability(st.data);
  const ranges = r?.benchmark?.ranges || {};
  const notMeasured = new Map((r?.not_measured || []).map((m) => (typeof m === "string" ? [m, null] : [m?.key || m?.reform, m])));
  const out = {};
  for (const id of BENCHMARK_IDS) {
    // Not measured statewide (transit status): the hatched chip, never a numeral; the server's
    // status text is its tooltip. The switch itself stays switchable.
    if (notMeasured.has(id)) {
      const m = notMeasured.get(id);
      out[id] = { text: html`<span class="not-measured" data-testid="not-measured">Not measured</span>`, title: m?.text || m?.reason || m?.label || "" };
    }
    else if (ranges[id]?.shown?.p50) {
      const mid = ranges[id].shown.p50;
      out[id] = {
        text: /^0(\.0+)?$/.test(String(mid)) ? "0" : `+${mid}`,
        title: `Alone, middle estimate: ${mid} homes added (likely ${ranges[id].likely || "range not read"})`,
      };
    }
  }
  return out;
}

/** A section's title: a small grey number, then the name. */
function Head({ n, id, children, quick = null }) {
  return html`<div class="ctl-head">
    <h3 class="ctl-title" id=${id}>${n && html`<span class="ctl-n" aria-hidden="true">${n}</span>`}${children}</h3>
    ${quick && html`<span class="group-quick">${quick}</span>`}
  </div>`;
}

/** 1 Reforms: the five switches, with each one's middle estimate in the state in view. */
function ReformSwitches({ sc, catalog, unsaved }) {
  const offered = reformsFor(sc.state);
  const bench = offered.filter((r) => r.group === "benchmark");
  const allFive = BENCHMARK_IDS.every((id) => sc.reforms.includes(id)) && sc.reforms.length === BENCHMARK_IDS.length;
  const middles = useMiddles(sc.state);
  const card = useRef(null);
  const press = (id) => !unsaved.has(id) && toggleReform(id);
  // "Choose in Scenario" (the results' prompt): open the panel, flash the reforms, focus the first switch.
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
  const row = (r) => html`<div key=${r.id} data-unsaved=${IS_STATIC ? String(unsaved.has(r.id)) : undefined}>
    <${Switch} on=${sc.reforms.includes(r.id)} label=${r.name} caption=${r.hint || r.line} tip=${r.line}
      id=${r.id} onToggle=${() => press(r.id)} value=${middles[r.id]?.text || ""} valueTip=${middles[r.id]?.title || ""}
      reason=${(sc.reforms.includes(r.id) ? "" : overlapReason(catalog.blockers(r.id, sc.reforms))) || ""}
      reasonId=${unsaved.has(r.id) ? STATIC_MIXES_ID : ""} />
  </div>`;
  return html`<section class="ctl-sec ctl-reforms scenario-body" ref=${card} aria-labelledby="ctl-reforms" data-testid="ctl-reforms">
    <${Head} n="1" id="ctl-reforms" quick=${html`
      <button type="button" class="btn btn-ghost btn-xs" aria-label="All five reforms" title="Switch on all five benchmark reforms"
        onClick=${() => setReforms([...BENCHMARK_IDS])} disabled=${allFive}>All five</button>
      <button type="button" class="btn btn-ghost btn-xs" aria-label="Back to baseline" title="Switch every reform off (current law)"
        onClick=${backToBaseline} disabled=${sc.reforms.length === 0 && Object.keys(sc.overrides).length === 0}>
        <${Icon} name="reset" size=${13} /><span>Clear</span></button>`}>Reforms<//>
    ${IS_STATIC && html`<p class="static-mixes" id=${STATIC_MIXES_ID} data-testid="static-mixes">${STATIC_MIXES_NOTE}</p>`}
    <p class="ctl-hint">Homes added 2027–2031, each alone (middle estimate)</p>
    <div class="switches is-compact" role="group" aria-labelledby="ctl-reforms">${bench.map(row)}</div>
  </section>`;
}

/** The state's bills and the extra scenarios: one fold inside More, never the headline. */
function MoreScenarios({ sc, bills, catalog, unsaved }) {
  const n = bills.length + catalog.extras.length;
  if (!n) return null;
  const anyOn = [...bills, ...catalog.extras].some((x) => sc.reforms.includes(x.id));
  const row = (r) => html`<div key=${r.id} data-unsaved=${IS_STATIC ? String(unsaved.has(r.id)) : undefined}>
    <${Switch} on=${sc.reforms.includes(r.id)} label=${r.name} caption=${r.hint || r.line} tip=${r.line}
      id=${r.id} onToggle=${() => !unsaved.has(r.id) && toggleReform(r.id)}
      reason=${(sc.reforms.includes(r.id) ? "" : overlapReason(catalog.blockers(r.id, sc.reforms))) || ""}
      reasonId=${unsaved.has(r.id) ? STATIC_MIXES_ID : ""} />
  </div>`;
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

/** More: Current law, variants and bills, Score a bill. Open by itself while a variant is on. */
function MoreFold({ sc, catalog, unsaved }) {
  const offered = reformsFor(sc.state);
  const bills = offered.filter((r) => r.group === "bill");
  const anyOn = sc.reforms.some((id) => !BENCHMARK_IDS.includes(id));
  return html`<details class="ctl-more" data-testid="ctl-more" open=${anyOn}>
    <summary><span class="ctl-title">More</span><span class="ctl-more-tag">current law · bills · variants</span></summary>
    <div class="ctl-more-body">
      <${CurrentLawNote} state=${sc.state} />
      <${MoreScenarios} sc=${sc} bills=${bills} catalog=${catalog} unsaved=${unsaved} />
      <${BillScore} />
    </div>
  </details>`;
}

/** The rows of "Show", in order. `screen` is the route; `hint` the one grey line under the name. */
export const SHOW_ROWS = [
  { id: "answer", screen: "state", label: "The answer", hint: "State total and counties" },
  { id: "compare", screen: "compare", label: "Compare reforms", hint: "Which adds the most" },
  { id: "how", screen: "reform", label: "How it works", hint: "Funnel and assumptions" },
  { id: "place", screen: "place", label: "One place", hint: "A county's profile" },
  { id: "years", screen: "state", label: "Year by year", hint: "The map, 2027 to 2031" },
];

/** The Show row in view: the screen, and on the answer screen the Projection layer. */
export function showRowNow(name = route.value.name) {
  if (name === "state") return yearView.value.on ? "years" : "answer";
  return { compare: "compare", reform: "how", place: "place" }[name] || "";
}

function showHref(row, sc) {
  if (row.screen === "reform") {
    const first = sc.reforms.find((id) => BENCHMARK_IDS.includes(id)) || defaultReform();
    return hrefFor("reform", first);
  }
  if (row.screen === "place") return tabHref("place");
  return hrefFor(row.screen);
}

/** The Show row pressed with the focus on it: a new screen mounts a new panel, so it takes the focus back. */
let refocusShow = "";

/** 3 Show: plain links, one per view, the one in view marked. */
function ShowNav({ sc }) {
  const now = showRowNow();
  const nav = useRef(null);
  useLayoutEffect(() => {
    if (!refocusShow) return;
    const el = nav.current?.querySelector(`[data-show="${refocusShow}"]`);
    refocusShow = "";
    el?.focus({ preventScroll: true });
  }, [now]);
  return html`<section class="ctl-sec ctl-show" aria-labelledby="ctl-show">
    <${Head} n="3" id="ctl-show">Show<//>
    <nav class="show-nav" aria-label="Show" data-testid="show-nav" ref=${nav}>
      <ul class="show-rows">
        ${SHOW_ROWS.map((row) => {
          const on = row.id === now;
          return html`<li key=${row.id}>
            <a class=${`show-row ${on ? "is-now" : ""}`} href=${showHref(row, sc)} data-show=${row.id} data-screen=${row.screen}
                aria-label=${row.label} title=${row.hint} aria-current=${on ? "page" : undefined}
                onClick=${(e) => {
                  if (e.currentTarget.contains(document.activeElement)) refocusShow = row.id;
                  showYears(row.id === "years");
                }}>
              <span class="show-dot" aria-hidden="true"></span>
              <span class="show-text"><span class="show-label">${row.label}</span><span class="show-hint">${row.hint}</span></span>
            </a>
          </li>`;
        })}
      </ul>
    </nav>
  </section>`;
}

/** The scenario this screen's numbers are for: on Reform (How it works), the reform alone. */
function shownScenario(name, param, sc) {
  if (name === "reform") return { state: sc.state, reforms: reformById(param) ? [param] : [], overrides: sc.overrides, preset: sc.preset };
  return sc;
}

/** The run the screen reads (the same request the right panel makes; nothing runs twice). */
function useShownRun(sc) {
  const r = route.value;
  const shown = shownScenario(r.name, r.param, sc);
  return { shown, run: useRun(shown, { skip: r.name === "reform" && !shown.reforms.length }) };
}

/** The foot: frozen at <as-of> · run <id> (the run the screen reads), and the tour. */
function Foot({ shown, run }) {
  const data = run.data;
  const when = data ? asOf(data) : null;
  const id = data?.hashes ? runId(data, runKey(shown.reforms, shown.overrides || {}, BENCHMARKS, presetOf(shown))) : "";
  return html`<footer class="ctl-foot">
    <p class="ctl-prov" data-testid="provenance">
      ${when && html`<span data-testid="spine-asof">frozen at ${when}</span>`}
      ${id && html`<span data-testid="spine-run" title=${id}>run <code>${shortRun(id)}</code></span>`}
    </p>
    <button type="button" class="btn btn-ghost btn-xs tour-btn" aria-label="Take the tour" title="Take the guided tour" onClick=${openTour}>
      <${Icon} name="play" size=${12} /><span>Tour</span>
    </button>
  </footer>`;
}

/**
 * The whole left panel. `own` is the screen's own controls (or null); `find` the shell's county
 * search; `mapSection` the shell's "Map" section; `ownTitle` the title of the screen's own part; `mode` keys the screen's own part, so a new
 * screen's controls slide in while the rest stays put.
 */
export function Controls({ own = null, ownTitle = "", find = null, mapSection = null, mode = "" }) {
  const sc = scenario.value;
  const catalog = useCatalog(sc.state);
  const unsaved = useUnsaved(sc, reformsFor(sc.state).map((r) => r.id));
  const { shown, run } = useShownRun(sc);
  // The run's own evidence words for this state (older exports: none).
  const baseWords = run.data?.state === sc.state ? run.data?.evidence?.baseline?.range_words || "" : "";
  return html`<div class="controls" data-testid="controls">
    <${ReformSwitches} sc=${sc} catalog=${catalog} unsaved=${unsaved} />
    <section class="ctl-sec ctl-state" aria-labelledby="ctl-state">
      <${Head} n="2" id="ctl-state">State<//>
      <${StateChooser} state=${sc.state} words=${baseWords} />
      ${find}
    </section>
    <${ShowNav} sc=${sc} />
    ${own && html`<section class="ctl-sec ctl-own" key=${mode} aria-labelledby="ctl-own" data-testid="ctl-own">
      <${Head} id="ctl-own">${ownTitle || "Settings for this view"}<//>
      ${own}
    </section>`}
    ${mapSection}
    <${MoreFold} sc=${sc} catalog=${catalog} unsaved=${unsaved} />
    <${Foot} shown=${shown} run=${run} />
    <${EvidencePortal} run=${run.data} reforms=${shown.reforms} />
  </div>`;
}
