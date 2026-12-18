/**
 * Mode 1, State (home). The map shades each county by the homes the scenario adds there.
 *   left panel   the shared left panel (ui/controls.js): 1 State (with, while a county is
 *                open, the pick of one of its census tracts), 2 Reforms (the five switches),
 *                3 Map, More (Current law, the state's bills and variants, Score a bill).
 *   right panel  "Results": with a reform on, on its first tab, named by the reforms on
 *                (ui/controls.js `ResultTabs`: "Accessory dwelling units" · Why); with none
 *                on, no tab row. One column with everything in view (no Expand; ui/dock.js).
 *                Its header holds Story (the results as a short story), "Compare with other
 *                reforms" while a reform is on (ui/compare-menu.js) and the Share and
 *                export menu, with a loading bar while the engine runs. Top to bottom
 *                (`StateResults`): the headline (the baseline's middle estimate, or homes
 *                added's likely range) with its range bar, a row of facts under it and its
 *                "How we got this" (ui/explain.js); then tall, labelled charts (permits by
 *                year beside the years ahead, or homes added each year; each reform alone
 *                with two or more on); the top counties as ranked bars with their values,
 *                and "All counties (table)" under them (the map's twin, every county); one
 *                reform's funnel (lots to homes); the few points that matter as bullets; and,
 *                with nothing on, the state's basics (homes, costs, people; background only).
 *                No line explains how to read the screen, and no link repeats a tab.
 *                A scored bill's card (ui/bill-score.js) heads the results, and the folded AI
 *                draft of the brief and story (ui/ai-brief.js, every number checked against
 *                the engine) sits below them; both only in the live app with the assistant on.
 *                A county picked (on the map, in a list, by "Find a county" or with the keys
 *                on the map) takes the results as the county section (screens/place.js
 *                `CountyAnswer`: its result, its key facts, then its full detail at once); the
 *                Results stay on this view and the state's results wait, hidden, until the
 *                county closes. The county is in the address (`c=`), so a reload or a shared
 *                link reopens it; "Back to <state>", the close button or Esc take it off. With no county
 *                open, the closed Background drawer ("Background facts (not in the
 *                estimate)", the state's context) ends the results.
 *                The deeper detail (drivers, assumptions, limits, verdicts) lives on the Why
 *                and Compare tabs and on the Methods & GitHub page.
 * Numbers move from their old to their new text when the scenario changes (ui/motion.js).
 *
 * Data: POST /run (the scenario, with its explanation), the map reply the shell loaded
 * (GET /states/{st}/map), the baseline card (its permit counts) and, with nothing on, the
 * state's context values. Every number is the engine's or the server's text, or an exported
 * count shown with `plain` (3 significant figures).
 */
import { BENCHMARK_IDS, reformById } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { api, baselineCard } from "../lib/api.js";
import { learn, runningText, useJson, useRun } from "../lib/data.js";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { useMemo } from "preact/hooks";
import { engage, lastCounty, scenario } from "../state/store.js";
import { Status } from "../ui/bits.js";
import { YearBars } from "../ui/charts.js";
import { StateBasics } from "../ui/context-card.js";
import { CountyTable } from "../ui/county-table.js";
import { EvidenceChip } from "../ui/spine.js";
import { HiddenRange, hiddenOne, hiddenView, notMeasuredMap, viewText } from "../ui/tod-status.js";
import { Dock, ResultActions, TableButton } from "../ui/dock.js";
import { BaselineCard, HearingButton, ScopeNote } from "../ui/baseline-card.js";
import {
  addedFacts, baselineFacts, Facts, KeyPoints, MiniFunnel, NextLink, PermitYears, splitFirst, TopRanked, yearRecords,
} from "../ui/preview.js";
import { tabLink } from "../ui/controls.js";
import { BacktestLine, chanceRows, Chances, DataLine, LawLine, PlausibilityLine } from "../ui/answer-lines.js";
import { Icon } from "../ui/icons.js";
import { EvidenceSlot, GrossNet, Headline, PackageSteps, ReformBars } from "../ui/infographics.js";
import { BaselineChain, Explainer, PackageChain, ReformChain } from "../ui/explain.js";
import { PanelHead, UnitLine } from "../ui/panel.js";
import { HowSureLink, SureGroup } from "../ui/how-sure.js";
import { useCatalog } from "../ui/extras.js";
import { BillCard } from "../ui/bill-score.js";
import { AiBrief } from "../ui/ai-brief.js";
import { ContextPanel } from "../ui/context-card.js";
import { Background, COUNTY_PRINT_ITEM, CountyAnswer } from "./place.js";

// The scenario switches moved to the shared left panel (ui/controls.js); kept here by name for
// the modules and tests that import them from this screen.
export { reformsOnWords, STATIC_MIXES_NOTE } from "../ui/controls.js";

/*
 * An address that names a scenario (`s=`, `r=` or `a=`), followed inside the page (the home
 * page's "Open the tool", a link pasted into the same tab), opens with its results, just as
 * it does on a fresh load (state/store.js `engaged`): the state it names is picked, so the
 * right panel never says "Pick a state on the left" while the left panel names that state.
 * The page's own address rewrites (history.replaceState) fire no hashchange, so they open
 * nothing.
 */
if (typeof window !== "undefined") {
  window.addEventListener("hashchange", () => {
    if (/[?&](s|r|a)=/.test(location.hash || "")) engage();
  });
}

/** The baseline card of a state (the permit counts and the gap year), read once per state. */
function useBaselineCard(state) {
  return useJson(`baseline-card:${state}`, () => baselineCard(state));
}

/**
 * "Little effect" and the engine's reason, for one reform (`explanation.verdicts`). With
 * several reforms on (`named`), each bullet leads with the reform's short name and keeps the
 * reason's first sentence only.
 */
function verdictPoint(run, id, named = false) {
  const v = run?.explanation?.verdicts?.[id];
  const off = hiddenView(run, id);
  const who = named ? `${reformById(id)?.short || reformById(id)?.name || id}: ` : "";
  if (off) return { key: `verdict-${id}`, lead: `${who}${off.hidden_word}.`, text: named ? splitFirst(viewText(off))[0] : viewText(off) };
  if (!v?.word || !v.why?.text) return null;
  return { key: `verdict-${id}`, lead: `${who}${v.word}.`, text: named ? splitFirst(v.why.text)[0] : v.why.text };
}

/** The first limit the engine lists for one reform, else the general one (under "Not counted"). */
function limitPoint(e, id = "") {
  const l = e?.limits || {};
  const text = (id ? l.reforms?.[id] : null)?.items?.[0]?.text || l.general?.items?.[0]?.text || "";
  return text ? { key: "limit", lead: "", text } : null;
}

/**
 * The State screen's results, one column, everything in view at once (no Expand):
 *
 *   nothing on   1 Statewide: the baseline's middle estimate and likely range, then three
 *                facts (the years, the middle a year, the last full year's permits) and the
 *                permits by year beside the years ahead (`PermitYears`); 2 Where: the top
 *                counties by baseline homes, all in view, and "All counties (table)"; then
 *                the state's basics (homes, costs, people; ui/context-card.js `StateBasics`).
 *   reforms on   1 Statewide: homes added (likely range, middle), three facts (the change
 *                from the baseline, the baseline, the years); with two or more on, each reform
 *                alone as bars and how they add up (ui/infographics.js); homes removed where a
 *                reform removes any; homes added each year as tall columns; 2 Where: the top
 *                counties by homes added and "All counties (table)"; 3 Why: one reform's
 *                funnel (lots to homes), the verdict as a bullet and "See every step" (the Why
 *                tab); 4 How sure, in small groups under sub-headings (ui/how-sure.js
 *                `SureGroup`): Chances (one reform: the chance of at least N homes, one
 *                aligned row each), Evidence (the evidence strip, ui/evidence-legend.js: one
 *                reform's classes as aligned rows, several as one compact table; the data
 *                report card's counts as one row) and Not counted (the first limit as a
 *                bullet), then the link to what has been checked. A reform that removes homes
 *                adds its homes permitted / after homes removed strip.
 *                The last line opens the two-page hearing brief (or says why it cannot here).
 *
 * The headline card shows its label, the number, its range, the range bar and its few key
 * rows, then "Details" (ui/explain.js `Explainer`, closed by default). Details holds the rest:
 * what the number counts (the unit line) and its evidence grade (reforms on), how the engine got
 * it, and the checks: the back-test ("Checked against the past"), one reform's plausibility
 * strip and the folded baseline card ("What the baseline is built from", with its tags: a
 * nowcast "Warning", the reconciliation; the full card is on the Methods page).
 *
 * Every number is the engine's text, the map reply's text or the baseline card's count (shown
 * with `plain`, 3 significant figures). While a reply is on its way the cards keep their
 * outlines (no layout shift).
 */
function StateResults({ run, map, sc, onPick, table }) {
  const e = run.data?.explanation;
  const card = useBaselineCard(sc.state);
  // The back-test, read ahead so the headline's Details opens with it (it waits there, folded).
  const val = useJson(`validation:${sc.state}`, () => api.validation(sc.state));
  // The map reply (the top counties) or, with nothing on, the baseline card (the permit
  // counts) still on their way on a first load: the cards wait for them, so nothing pushes the
  // others down under the reader (no load shift).
  const held = (Boolean(map?.loading) && !map?.data) || (!sc.reforms.length && card.loading && !card.data);
  if (!run.data || run.error || held) {
    const st = held && run.data && !run.error ? { ...run, data: null, loading: true } : run;
    // While it loads: the section head and two card outlines where the cards will land.
    return st.loading
      ? html`<div class="pv is-ghost"><${PanelHead} of="answer" /><${Status} state=${st} what="the results" ghost=${2}>${runningText(sc)}<//></div>`
      : html`<${Status} state=${st} what="the results" lines=${3}>${runningText(sc)}<//>
        ${st.error && html`<div class="pv-card-foot" data-testid="pv-hearing"><${HearingButton} sc=${sc} onlyIfReady=${true} /></div>`}`;
  }
  if (!e) return html`<p class="status-line is-error">The engine sent numbers but no explanation (${run.data.explanation_status}).</p>`;
  const items = e.headline?.numbers || [];
  const rec = (k) => items.find((x) => x.key === k);
  const hidden = sc.reforms.length === 1 ? hiddenView(run.data, sc.reforms[0]) : null;
  const tableButton = html`<div class="pv-card-foot"><${TableButton} ...${table} /></div>`;
  const name = stateName(sc.state);
  // The checks, at the end of the headline's Details: the back-test, one reform's plausibility
  // strip and the folded baseline card with its tags.
  const checks = (reform = "") => html`<div class="xp-checks" data-testid="lead-checks">
    <${BacktestLine} state=${sc.state} data=${val.data || undefined} />
    ${reform && html`<${PlausibilityLine} state=${sc.state} reform=${reform} />`}
    <${BaselineCard} state=${sc.state} compact=${true} />
  </div>`;
  if (!sc.reforms.length) {
    const base = rec("baseline");
    return html`<div class="pv pv-results" data-view="baseline">
      <${PanelHead} of="answer" />
      ${base && html`<${Headline} lead=${base} state=${sc.state} span=${e.span} card=${true}>
        <${Facts} items=${baselineFacts(run.data, card.data)} testid="pv-facts" />
        <${Explainer} id="baseline" title="Baseline homes" label="Details" render=${() => html`
          <${BaselineChain} run=${run.data} state=${sc.state} />${checks()}`} /><//>`}
      <${PermitYears} run=${run.data} card=${card.data} />
      ${map.data?.rankings?.length > 0 && html`<${PanelHead} of="where" />`}
      <${TopRanked} map=${map.data} onPick=${onPick} foot=${tableButton} state=${sc.state} />
      <${DataLine} state=${sc.state} />
      <${StateBasics} state=${sc.state} name=${name} />
      <div class="pv-card-foot" data-testid="pv-hearing"><${HearingButton} sc=${sc} /></div>
    </div>`;
  }
  const one = sc.reforms.length === 1 ? sc.reforms[0] : "";
  const lead = rec("added");
  const added = lead?.shown;
  // How the lead number was got: one reform's own funnel, or how several add up.
  const leadChain = () =>
    one ? html`<${ReformChain} run=${run.data} k=${one} state=${sc.state} />` : html`<${PackageChain} run=${run.data} />`;
  const leadTitle = one ? reformById(one)?.name || one : "All reforms together";
  // The headline's Details: what the number counts and its evidence grade, how it was got, then
  // the checks (the back-test, one reform's plausibility, the baseline card).
  const leadDetails = () => html`${!hidden && html`<div class="xp-defs" data-testid="lead-defs">
      <${UnitLine} label=${lead?.label?.text} span=${e.span} />
      <span class="ig-chip"><${EvidenceChip} map=${map} reforms=${sc.reforms} /></span>
    </div>`}
    ${leadChain()}${checks(one)}`;
  const years = yearRecords(run.data, "package");
  return html`<div class="pv pv-results" data-view="reforms">
    <${PanelHead} of="answer" />
    ${hidden
      ? html`<${HiddenRange} view=${hidden} />
        <${Explainer} id="lead" title=${leadTitle} label="Details" render=${leadDetails} />`
      : added && html`<${Headline} lead=${lead} state=${sc.state} span=${e.span} card=${true} unit=${false}>
          <${Facts} items=${addedFacts(run.data)} testid="pv-facts" />
          <${Explainer} id="lead" title=${leadTitle} label="Details" render=${leadDetails} /><//>`}
    ${sc.reforms.length > 1 && html`<${ReformBars} run=${run.data} reforms=${sc.reforms} state=${sc.state} />`}
    ${sc.reforms.length > 1 && html`<div class="pv-card pv-chart"><${PackageSteps} run=${run.data} /></div>`}
    <${GrossNet} run=${run.data} reforms=${sc.reforms} />
    ${!hidden && years.length > 1 &&
    html`<section class="pv-card pv-chart" data-testid="pv-years" data-part="years">
      <${YearBars} title="Homes added each year, middle" items=${years.map((x) => ({ ...x, label: x.year }))} />
    </section>`}
    ${map.data?.counties?.length > 0 && html`<${PanelHead} of="where" />`}
    <${TopRanked} map=${map.data} onPick=${onPick} foot=${tableButton} state=${sc.state} />
    <${PanelHead} of="why" />
    ${one && !hidden && html`<${MiniFunnel} run=${run.data} k=${one} />`}
    ${sc.reforms.map((id) => html`<${ScopeNote} key=${`scope-${id}`} run=${run.data} id=${id} />`)}
    <${KeyPoints} testid="pv-why" items=${[
      ...sc.reforms.map((id) => verdictPoint(run.data, id, sc.reforms.length > 1)),
    ]} />
    ${one && html`<${LawLine} state=${sc.state} reform=${one} why=${tabLink("why", sc)} />`}
    <${NextLink} href=${tabLink("why", sc)} testid="next-why">See every step<//>
    <${PanelHead} of="sure" />
    <div class="sure" data-testid="pv-sure">
      ${one && !hidden && chanceRows(run.data, one).length > 0 &&
      html`<${SureGroup} id="chances" title="Chances"><${Chances} run=${run.data} k=${one} short=${true} /><//>`}
      <${SureGroup} id="evidence" title="Evidence">
        <${EvidenceSlot} />
        <${DataLine} state=${sc.state} row=${true} />
      <//>
      ${limitPoint(e, one) && html`<${SureGroup} id="limits" title="Not counted">
        <${KeyPoints} testid="pv-limits" items=${[limitPoint(e, one)]} />
      <//>`}
      <${HowSureLink} />
    </div>
    <div class="pv-card-foot" data-testid="pv-hearing"><${HearingButton} sc=${sc} /></div>
  </div>`;
}

/**
 * The state's background facts (ui/context-card.js at the state level: migration, jobs at
 * large firms, housing costs, buyers, growth rank, sun and shade, the patterns), in the closed
 * Background drawer at the end of the Answer while no county is open: off the default path,
 * never in the estimate. A county open on the Answer has its own, in its full profile.
 */
function StateBackground({ state, map }) {
  const [open, setOpen] = useState(false);
  const names = useMemo(() => Object.fromEntries((map?.counties || []).map((c) => [c.fips, c.name])), [map]);
  return html`<div class="state-background" data-testid="state-background">
    <${Background} open=${open} onToggle=${setOpen}>
      <${ContextPanel} state=${state} level="state" names=${names} /><//>
  </div>`;
}

/** The run's period last read ("2027–2031"), kept while the next run loads. */
let lastSpan = "";

/**
 * The State mode: the scenario on the left, the results on the right, headed by the open
 * county (`picked`: the address's `c=`, a county or a tract) when there is one.
 */
export function StateMode({ map: given, picked, pick, close, table, setTable, toggleTable }) {
  const sc = scenario.value;
  const run = useRun(sc);
  // One reform on whose statewide range is not measured (transit status): every county figure
  // in this panel (top counties, rankings, table, county page, decision view) reads "Not
  // measured", never a zero. The map's own shading is the shell's.
  const off = hiddenOne(run.data, sc.reforms);
  const masked = useMemo(() => (off && given.data ? notMeasuredMap(given.data, off) : null), [given.data, off]);
  const map = masked ? { ...given, data: masked } : given;
  useEffect(() => learn(run.data), [run.data]);
  // The county open here is the one the reform's tab opens on again from Compare or Why
  // (ui/controls.js `tabLink`); closing it here lets it go.
  const wasPicked = useRef("");
  const bgState = useRef("");
  useEffect(() => {
    if (picked) lastCounty.value = { state: sc.state, fips: picked };
    else if (wasPicked.current) lastCounty.value = { state: "", fips: "" };
    wasPicked.current = picked;
  }, [picked, sc.state]);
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
  const row = picked ? map.data?.counties.find((c) => c.fips === picked.slice(0, 5)) : null;
  const chip = off ? off.not_shown : added ? `${added.shown.p10} to ${added.shown.p90}` : e ? "No reform on" : "";
  // The header's period stays while the next run loads (it is the same five years), so the
  // line under "Results" does not flip to "five years" and back.
  if (e?.span) lastSpan = e.span;
  const span = e?.span || lastSpan || "five years";
  let right;
  if (table && map.data) {
    right = html`<${CountyTable} map=${map.data} onOpen=${pick} selected=${picked} />
      <div class="dock-foot"><button type="button" class="btn btn-quiet btn-xs" onClick=${() => setTable(false)}>
        <${Icon} name="chevronLeft" size=${15} /><span>Back to the results</span></button></div>`;
  } else {
    right = html`<${StateResults} run=${run} map=${map} sc=${sc} onPick=${pick}
      table=${{ open: table, onToggle: toggleTable, ready: Boolean(map.data) }} />`;
  }
  // A scored bill's scenario (ui/bill-score.js): its confirmed levers and quotes head the
  // results; the AI draft of the brief (ui/ai-brief.js) sits below them, beside the fixed-rule
  // brief. Both are absent when the assistant setting is off.
  // The Background drawer stays once shown for this state, also while the next run loads, so
  // the page under it does not jump when a run starts (the layout-shift budget, test_load_shift).
  // It first shows with the results themselves (the run in, the map reply no longer awaited), never under
  // the loading outlines, which the results then push it down from (a load shift).
  if (run.data && !(map.loading && !map.data)) bgState.current = sc.state;
  const showBg = !picked && bgState.current === sc.state;
  if (!table) right = html`<${BillCard} sc=${sc} />${right}<${AiBrief} sc=${sc} />
    ${showBg && html`<${StateBackground} state=${sc.state} map=${map.data} />`}`;
  // The open county takes the Answer: the state's results wait, hidden, until it closes
  // ("Back to <state>", the close button or Esc). They stay drawn in the same slot, so opening
  // a county never redraws them, and closing it gives the keyboard back to the control that
  // opened it (a top county's row, say).
  const countyOpen = Boolean(picked) && !table;
  right = html`${countyOpen && html`<${CountyAnswer} map=${map} sc=${sc} geoid=${picked} run=${run.data} onClose=${close} />`}
    <div class="state-answer" data-testid="state-answer" hidden=${countyOpen}>${right}</div>`;
  const countyWord = countyOpen ? row?.name || "County" : "";
  return html`<${Dock} side="left" mode="state" title="Controls" label=${onWords} />
    <${Dock} side="right" mode=${table ? "table" : "state"} title="Results" icon="chart"
      sub=${countyOpen ? `${countyWord} · ${stateName(sc.state)} · ${span}` : `${stateName(sc.state)} · ${span}`} chip=${chip}
      busy=${run.loading || map.loading} actions=${html`<${ResultActions} more=${countyOpen ? [COUNTY_PRINT_ITEM] : []} />`}>
      ${right}
    <//>`;
}
