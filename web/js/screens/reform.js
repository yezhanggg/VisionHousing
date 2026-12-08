/**
 * Mode 2, Reform: one reform at a time, run alone against the baseline. The map shades the
 * counties by what this reform alone adds.
 *   left panel   the shared left panel (ui/controls.js; "How it works" is marked under Show),
 *                with this screen's own part, "How it works: <reform>, alone": the reform picker, "Add to scenario", the funnel stage
 *                stepper for the map (ui/map-funnel.js) and the assumptions (Range / Low /
 *                Central / High / Custom).
 *                What the map shows is picked in the panel's "Map" section (ui/map-shows.js).
 *   right panel  the results. Header: Expand / Collapse, Present (the story), Share and
 *                export, County table. Preview (the default, narrow): homes added, the change,
 *                the verdict, the top counties, one line of why and one of limits
 *                (`ReformPreview`). Expanded (wide, in columns): tabs Decision (the headline
 *                with its evidence-grade chip, the five-step briefing of ui/decision.js with
 *                the folded brief preview in its step 5, the paired readouts, the lever and
 *                plausibility cards, the Current law card of ui/current-law.js (what this
 *                law changes, transit status, implementation, the bills as what-ifs), then
 *                the closed Variants section, "never the headline": Alternatives, the "How
 *                much reform?" policy dial (ui/dials.js, asked for only when opened), Budget
 *                and target for ADU, an extra scenario's records) · Funnel (eligible lots to homes built, and the binding
 *                constraint) · Why and limits (the tornado, "What would narrow the range", the
 *                limits) · Evidence. A picked county opens in the right panel instead.
 * What each part holds:
 *   - the headline: homes added and the change from the baseline, with the verdict;
 *   - the funnel (eligible lots → fit → feasible → built in five years);
 *   - the top drivers: the sensitivity tornado (each input moved alone from low to high);
 *   - what this cannot tell you;
 *   - the assumptions with Range / Low / Central / High / Custom (custom values need the
 *     local app; the static site shows its note instead);
 *   - the evidence: places where a similar rule was tried.
 *
 * Data: POST /run for the reform alone (with the scenario's assumption changes), then the
 * same run with `drivers: true` for the tornado (it reruns the reform once per input, so it
 * comes second); GET /reforms/{id} for the ledger entries; GET /evidence for the cards;
 * GET /states/ST/comparisons?part=dials for the policy dial (static: only when exported).
 */
import { BENCHMARK_IDS, EXTRA_IDS, reformById, reformsFor } from "../content/reforms.js";
import { api, IS_STATIC, LOCAL_ONLY } from "../lib/api.js";
import { learn, numberOf, useJson, useRun } from "../lib/data.js";
import { withUnit } from "../lib/format.js";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, panelWide, prefs, route, scenario, setPref, toggleReform, updateScenario } from "../state/store.js";
import { Card, Empty, RangeBar, scaleOf, Status } from "../ui/bits.js";
import { BriefFold } from "../ui/brief.js";
import { About } from "../ui/charts.js";
import { BindingCard, decisionOf, DecisionView, HowSure, LeverFlag, Narrowing } from "../ui/decision.js";
import { LeverCard } from "../ui/lever.js";
import { PlausibilityCard } from "../ui/plausibility.js";
import { CountyPanel } from "../ui/county-panel.js";
import { CountyTable } from "../ui/county-table.js";
import { Icon } from "../ui/icons.js";
import { Dock, ResultActions } from "../ui/dock.js";
import { ExpandHint, OneLine, PreviewCard, TopCounties } from "../ui/preview.js";
import { StoryStrip } from "../ui/story-strip.js";
import { dur, play, Ticker } from "../ui/motion.js";
import { MapFunnelSteps, previewStage, stageOfRow, stagesOf, unitWord, useFunnelPreview, useTractFunnel } from "../ui/map-funnel.js";
import "../../css/funnel.css";
import { PanelHead, panelProps, Tabs, UnitLine } from "../ui/panel.js";
import { HowSureLink } from "../ui/how-sure.js";
import { Explain, Num, Term } from "../ui/popover.js";
import { PolicyDial } from "../ui/dials.js";
import { ComparisonFold } from "../ui/comparisons.js";
import { OutsideCount, overlapReason, RecordsCard, useCatalog } from "../ui/extras.js";
import { LAW_REFORMS, LawCard, LawTable, lawView } from "../ui/law-changes.js";
import { CurrentLawCard } from "../ui/current-law.js";
import { EvidenceChip, SpineFold } from "../ui/spine.js";
import { budgetOpen } from "../ui/budget-target.js";
import { CycleChoice } from "../ui/cycle.js";
import { HiddenRange, hiddenView, measuredLine, PartialLabel, statusView, viewText } from "../ui/tod-status.js";
import { AlternativesButton } from "../ui/alternatives.js";

const CHOICES = [
  ["", "Range"],
  ["l", "Low"],
  ["c", "Central"],
  ["h", "High"],
];

function ReformPicker({ current, state, catalog }) {
  // A state bill's pill says what the bill is ("ADU bill"); its full name and line are its tooltip.
  const pill = (r) => html`<a class="pill" href=${hrefFor("reform", r.id)} data-reform=${r.id}
    title=${`${r.name}: ${r.line}`}
    aria-current=${r.id === current ? "page" : undefined}>${r.short}${r.group === "bill" && html`<span class="pill-sub"> · ADU bill</span>`}</a>`;
  const extras = catalog.extras;
  return html`<nav class="pills" aria-label="Choose a reform">
    ${reformsFor(state).map(pill)}
  </nav>
  ${extras.length > 0 &&
  html`<details class="extra-group extra-pills" data-testid="extra-scenarios" open=${extras.some((x) => x.id === current)}>
    <summary><span>Extra scenarios</span><span class="limit-count">${extras.length}</span></summary>
    <nav class="pills" aria-label="Choose an extra scenario">${extras.map(pill)}</nav>
  </details>`}`;
}

function Headline({ run, id, map = null }) {
  const e = run.data?.explanation;
  // The reform runs alone, so the headline's "added" and "change" are this reform's own
  // numbers; their text matches the sentence above them.
  const head = Object.fromEntries((e?.headline?.numbers || []).map((x) => [x.key, x.shown]));
  const withText = (n, sh) => (n && sh ? { ...n, shown: sh } : n);
  const added = withText(numberOf(run.data, `reform_results.${id}.added`), head.added);
  const pct = withText(numberOf(run.data, `reform_results.${id}.pct_change`), head.pct_change);
  const verdict = e?.verdicts?.[id];
  // The transit status: a hidden statewide range shows the status instead (api/status_view.py).
  const hidden = hiddenView(run.data, id);
  if (hidden) {
    return html`<${Card} id="headline" title="What it adds, alone"
        sub=${html`Against the <${Term} id="baseline">baseline<//>, over ${e?.span || "the next five years"}.`}>
      <${HiddenRange} view=${hidden} />
      <p class="sentence" data-testid="tod-status-text">${viewText(hidden)}</p>
      <dl class="reform-numbers">
        <div><dt>Homes added</dt><dd><strong>${hidden.not_shown}</strong>
          ${measuredLine(hidden) && html`<span class="headline-sub">${measuredLine(hidden)}</span>`}</dd></div>
        <div><dt>Change from baseline</dt><dd><strong>${hidden.not_shown}</strong></dd></div>
      </dl>
    <//>`;
  }
  return html`<${Card} id="headline" title="What it adds, alone"
      sub=${html`Against the <${Term} id="baseline">baseline<//>, over ${e?.span || "the next five years"}.`}>
    <${Status} state=${run} what="the results">Running the engine… A large state can take a minute.<//>
    ${added &&
    html`<div class="lead"><p class="lead-label">Homes added, likely range</p>
      <p class="lead-number"><${Ticker} text=${`${added.shown.p10} to ${added.shown.p90}`} live=${true} /></p>
      <${EvidenceChip} map=${map} /></div>`}
    <${PartialLabel} view=${statusView(run.data, id)} />
    ${run.data && html`<${LeverFlag} run=${run} id=${id} />`}
    ${e && html`<p class="sentence">${e.headline.sentence.text}</p>`}
    <${OutsideCount} run=${run.data} id=${id} />
    ${e &&
    html`<dl class="reform-numbers">
      <div><dt>Homes added</dt><dd><${Num} of="Homes added" n=${added} size="lg"
        text=${added && `${added.shown.p10} to ${added.shown.p90}`} /><span class="headline-sub">middle ${added?.shown.p50}</span></dd></div>
      <div><dt>Change from baseline</dt><dd><${Num} of="Change from baseline" n=${pct} size="lg"
        text=${pct && `${pct.shown.p10} to ${pct.shown.p90}`} /><span class="headline-sub">middle ${pct?.shown.p50}</span></dd></div>
      ${verdict && html`<div><dt>Verdict</dt><dd><strong class="verdict-word">${verdict.word}</strong>
        <span class="headline-sub">${verdict.why.text}</span></dd></div>`}
    </dl>`}
  <//>`;
}

/**
 * The funnel row the engine names as the binding constraint: the decision block's binding
 * stage ends at a step ("to_label", or "step" for a one-lever reform), matched by the step's
 * own name in the run (the name without its scope in brackets). -1 when none matches.
 */
function bindingRow(run, id, steps, binding) {
  const want = String(binding?.to_label || binding?.step || "").toLowerCase();
  if (!want) return -1;
  const raw = run?.reform_results?.[id]?.steps || [];
  return steps.findIndex((s) => {
    const k = Number(String(s.ref || "").split(".steps.")[1]);
    const name = Number.isInteger(k) ? raw[k]?.name?.split(" (")[0] : "";
    return String(name || s.label?.text || "").toLowerCase() === want;
  });
}

/**
 * Flash an element once (opacity, `--dur-flash`) when `key` changes, after `delay` ms and only
 * once it is in view (a hidden tab flashes when it opens). Reduced motion: nothing runs.
 */
function useFlash(ref, key, delay = 0) {
  useEffect(() => {
    const el = ref.current;
    if (!el || !key) return undefined;
    let anim = null;
    const go = () => {
      anim = play(el, [{ opacity: 0 }, { opacity: 1, offset: 0.35 }, { opacity: 0 }],
        { duration: dur("--dur-flash", 600), delay, easing: "ease-in-out" }, "opacity");
    };
    if (typeof IntersectionObserver === "undefined") {
      go();
      return () => anim?.cancel();
    }
    const io = new IntersectionObserver((entries) => {
      if (entries.some((x) => x.isIntersecting)) {
        io.disconnect();
        go();
      }
    });
    io.observe(el);
    return () => {
      io.disconnect();
      anim?.cancel();
    };
  }, [key]);
}

/** The decorative flash layer of the binding row. */
function FlashLayer({ flashKey, delay }) {
  const ref = useRef(null);
  useFlash(ref, flashKey, delay);
  return html`<span class="funnel-flash" ref=${ref} aria-hidden="true"></span>`;
}

function Funnel({ run, id, sc, map = null }) {
  const f = run.data?.explanation?.funnels?.[id];
  const steps = f?.steps || [];
  // Pointing at a row previews its stage on the map (the other rows dim).
  const stages = stagesOf(useTractFunnel(sc.state, id, sc.overrides).data, id).length;
  const preview = useFunnelPreview(id);
  // Bars compare steps of the same unit only (lots with lots, homes with homes); the first
  // bar of each unit says which scale it is on.
  const scales = {};
  for (const u of new Set(steps.map((x) => x.unit))) {
    scales[u] = scaleOf(steps.filter((x) => x.unit === u && x.kind === "range"));
  }
  const firstOfUnit = {};
  steps.forEach((x, i) => {
    if (x.kind === "range" && !(x.unit in firstOfUnit)) firstOfUnit[x.unit] = i;
  });
  const units = Object.keys(firstOfUnit).sort((a, b) => firstOfUnit[a] - firstOfUnit[b]);
  const scaleNote = (u) => {
    const at = units.indexOf(u);
    if (at < 0 || units.length < 2) return null;
    return at === 0
      ? html`<p class="funnel-scale" data-testid="funnel-scale">Scale: ${unitWord(u)}</p>`
      : html`<p class="funnel-scale is-switch" data-testid="funnel-scale">Scale changes: now ${unitWord(u)}, not ${unitWord(units[at - 1])}.</p>`;
  };
  const binding = decisionOf(map, id)?.binding?.binding || null;
  const bound = bindingRow(run.data, id, steps, binding);
  // The flash starts once the bars have built (the last one's delay and its own length).
  const built = dur("--dur-funnel-stagger", 90) * Math.min(steps.length, 8) + dur("--dur-slow", 320);
  return html`<${Card} id="funnel" title="From eligible sites to homes built"
      sub=${html`Each step keeps part of the one before. See <${Term} id="funnel">funnel<//>.`}>
    ${!run.data && html`<${Status} state=${run} what="the funnel" />`}
    ${run.data && !f && html`<${Empty} kind="not_applicable">This reform has no funnel in the engine's reply.<//>`}
    ${f?.central_only && html`<p class="card-sub">Steps show the central assumption values only.</p>`}
    ${statusView(run.data, id)?.partial && html`<p class="tod-partial" data-testid="tod-funnel-label">
      <span class="tod-badge">${statusView(run.data, id).badge}</span> ${statusView(run.data, id).label}</p>`}
    <ol class=${`funnel ${preview >= 0 ? "has-preview" : ""}`} onMouseLeave=${() => previewStage(id, -1)}>
      ${steps.map((step, i) => {
        const n = numberOf(run.data, step.ref) || step;
        const text = step.shown?.p10 !== undefined ? `${step.shown.p10} to ${step.shown.p90}` : step.shown?.value;
        const stage = stageOfRow(i, stages);
        const lit = preview >= 0 && stage === preview;
        const isBinding = i === bound;
        const head = step.headline === true;
        return html`<li class=${`funnel-step ${lit ? "is-preview" : ""} ${isBinding ? "is-binding" : ""} ${head ? "is-headline" : ""}`}
            style=${`--i: ${i}`} data-ref=${step.ref} data-unit=${step.unit}
            onMouseEnter=${() => stages && previewStage(id, stage)} onFocusIn=${() => stages && previewStage(id, stage)}
            onFocusOut=${() => previewStage(id, -1)}>
          ${isBinding && html`<${FlashLayer} flashKey=${`${sc.state}:${id}:${i}`} delay=${built} />`}
          <span class="funnel-num" aria-hidden="true">${i + 1}</span>
          <div class="funnel-text">
            <p class="funnel-label">${step.label.text}</p>
            <p class="funnel-help">${step.meaning.text}</p>
            ${(head || isBinding) &&
            html`<p class="funnel-tags">
              ${head && html`<span class="funnel-tag is-headline" data-testid="funnel-headline-mark">Headline</span>`}
              ${isBinding && html`<span class="funnel-tag is-binding" data-testid="funnel-binding-mark" title=${binding.sentence}>Binding constraint: ${binding.name}</span>`}
            </p>`}
          </div>
          <div class="funnel-value">
            ${step.kind === "range" && firstOfUnit[step.unit] === i && scaleNote(step.unit)}
            <${Num} of=${step.label.text} n=${{ ...n, shown: step.shown }} text=${text} />
            ${step.kind === "range" &&
            html`<${RangeBar} label=${step.label.text} n=${step} lo=${scales[step.unit][0]} hi=${scales[step.unit][1]} />`}
          </div>
          <${Explain} of=${step.label.text} n=${{ ...n, shown: step.shown, walk_note: i === 0 ? statusView(run.data, id)?.walk_note : undefined }} />
        </li>`;
      })}
    </ol>
  <//>`;
}

/** The shown text of a cited field in a drivers sentence ("about 29 homes" -> "29"). */
function cited(item, field) {
  return item.text?.cites?.find((c) => c.field === field)?.shown;
}

function Drivers({ run, id }) {
  const off = hiddenView(run.data, id);
  const d = off ? null : run.data?.explanation?.drivers?.[id];
  const items = d?.items || [];
  const vals = items.flatMap((x) => [x.total_low, x.total_high]).concat(d ? [d.central_total] : []);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(0, ...vals);
  // Percent of the track; bands are placed with transform (see RangeBar in ui/bits.js).
  const pc = (v) => ((100 * (v - lo)) / (hi - lo || 1)).toFixed(3);
  const [hot, setHot] = useState(-1);
  return html`<${Card} id="drivers" title="Top drivers" sub="Which inputs move the result most, each moved alone from low to high.">
    ${!run.data && html`<${Status} state=${run} what="the drivers">Ranking the drivers… This reruns the reform once per input; a large state can take a few minutes.<//>`}
    ${off && html`<${HiddenRange} view=${off} testid="tod-hidden-drivers" />`}
    ${run.data && !off && !items.length && html`<${Empty} kind="unknown">No drivers in the engine's reply for this reform.<//>`}
    ${d && html`<${About} label="About this chart"><p>${d.lead.text}</p><p>Point at or focus a row to compare it.</p><//>`}
    ${items.length > 0 &&
    html`<ol class=${`tornado ${hot >= 0 ? "has-hot" : ""}`} onMouseLeave=${() => setHot(-1)}>
      ${items.map((x, i) => {
        const a = Math.min(x.total_low, x.total_high);
        const b = Math.max(x.total_low, x.total_high);
        return html`<li class=${`tornado-row ${hot === i ? "is-hot" : ""}`} tabindex="0" style=${`--i: ${i}`}
            onMouseEnter=${() => setHot(i)} onFocus=${() => setHot(i)} onBlur=${() => setHot(-1)}>
          <p class="tornado-label">${x.rank}. ${x.label}</p>
          <div class="tornado-bar" role="img" aria-label=${x.text.text}>
            <span class="tornado-grow" aria-hidden="true" style=${`--c: ${pc(d.central_total)}`}>
              <span class="tornado-band is-tf" style=${`--l: ${pc(a)}; --w: ${Math.max(1.5, pc(b) - pc(a))}`}></span>
            </span>
            <span class="tornado-mid is-tf" style=${`--x: ${pc(d.central_total)}`}></span>
          </div>
          <p class="tornado-ends"><span>At its low value: ${cited(x, "total_low")} homes</span><span>At its high value: ${cited(x, "total_high")} homes</span></p>
          <p class="funnel-help">${x.text.text}</p>
        </li>`;
      })}
    </ol>`}
  <//>`;
}

function Limits({ run, id }) {
  const e = run.data?.explanation;
  const mine = e?.limits?.reforms?.[id];
  const general = e?.limits?.general;
  const notes = e?.reform_notes?.[id] || [];
  return html`<${Card} id="limits" title="What the model cannot tell you">
    ${!e && html`<${Status} state=${run} what="the limits" />`}
    ${mine && html`<ul class="limits-list">${mine.items.map((t) => html`<li>${t.text}</li>`)}</ul>`}
    ${general && html`<p class="field-label">${general.title}</p>
      <ul class="limits-list">${general.items.map((t) => html`<li>${t.text}</li>`)}</ul>`}
    ${notes.length > 0 && html`<p class="field-label">Notes on this reform</p>
      <ul class="limits-list">${notes.map((t) => html`<li>${t.text}</li>`)}</ul>`}
    <p class="method-link"><a href=${hrefFor("method")}>How the method works: Methods & GitHub</a></p>
  <//>`;
}

function setOverride(pid, value) {
  const next = { ...scenario.value.overrides };
  if (value === "" || value === null) delete next[pid];
  else next[pid] = value;
  updateScenario({ overrides: next });
}

function ChoiceCell({ p }) {
  const mine = scenario.value.overrides[p.id];
  const [custom, setCustom] = useState(mine && !"lch".includes(mine) ? mine : "");
  const fixed = p.low === p.high;
  if (fixed) return html`<span class="tag">Fixed</span>`;
  if (IS_STATIC) return html`<span class="tag">Range</span>`;
  const isCustom = mine !== undefined && !["l", "c", "h"].includes(mine);
  return html`<div class="choice" role="group" aria-label=${`Value for ${p.label}`}>
    ${CHOICES.map(
      ([v, label]) => html`<button type="button" class="seg" aria-pressed=${(mine || "") === v && !isCustom ? "true" : "false"}
        onClick=${() => setOverride(p.id, v)}>${label}</button>`,
    )}
    <form class="custom" onSubmit=${(e) => {
      e.preventDefault();
      if (/^-?\d{1,9}(\.\d{1,6})?$/.test(custom.trim())) setOverride(p.id, String(Number(custom.trim())));
    }}>
      <label class="visually-hidden" for=${`custom-${p.id}`}>Custom value for ${p.label}, in ${p.unit}</label>
      <input id=${`custom-${p.id}`} class="input input-xs" inputmode="decimal" placeholder="Custom"
        value=${custom} onInput=${(e) => setCustom(e.currentTarget.value.slice(0, 16))} />
      <button type="submit" class=${`seg ${isCustom ? "is-on" : ""}`} aria-pressed=${isCustom ? "true" : "false"}>Set custom</button>
    </form>
  </div>`;
}

/** Where an assumption's range comes from (the ledger's `kind`), in words. */
const KIND_WORDS = {
  sourced: "Published source",
  calibrated: "Calibrated to data",
  benchmark: "Handbook benchmark",
  judgement: "Team judgement, no direct source",
};

function Assumptions({ id, run }) {
  const family = reformById(id)?.family || id;
  const detail = useJson(`reform:${id}`, () => api.reform(id));
  const shown = run.data?.explanation?.assumptions || {};
  const overrides = scenario.value.overrides;
  const params = detail.data?.parameters || [];
  const ranged = params.filter((p) => p.low !== p.high);
  const yours = Object.keys(overrides).length;
  return html`<${Card} id="assumptions" title="Assumptions"
      sub=${html`Each comes from the <${Term} id="ledger">Assumption Ledger<//> with a low, central and high value; the tag says where the range comes from (a published source, a calibration to data, the handbook, or team judgement with no direct source). By default the model draws each across its range.`}
      action=${yours > 0 &&
      html`<button type="button" class="btn btn-quiet" onClick=${() => updateScenario({ overrides: {} })}>Reset all (${yours})</button>`}>
    ${IS_STATIC &&
    (yours > 0 || (scenario.value.preset || "central") !== "central"
      ? html`<p class="static-inline" role="note" data-testid="assumptions-static-custom">${LOCAL_ONLY} This link changes the assumptions or the housing cycle, so this site shows no result for it; the table below lists the default ranges only.</p>`
      : html`<p class="static-inline" role="note">${LOCAL_ONLY} This site shows the default assumptions.</p>`)}
    <${CycleChoice} />
    <${Status} state=${detail} what="the assumptions" />
    ${detail.data?.definition &&
    html`<div class="definition">
      <p>${detail.data.definition.handbook_text || detail.data.definition.description}</p>
      ${detail.data.definition.handbook_text && html`<p class="card-sub">${detail.data.definition.description}</p>`}
    </div>`}
    ${params.length > 0 &&
    html`<div class="table-wrap">
      <table class="table table-wrapcells">
        <caption class="visually-hidden">Assumptions of ${family}, with low, central and high values</caption>
        <thead><tr>
          <th scope="col">Assumption</th><th scope="col" class="num">Low</th><th scope="col" class="num">Central</th>
          <th scope="col" class="num">High</th><th scope="col">Your choice</th><th scope="col">Tag</th>
        </tr></thead>
        <tbody>
          ${[...ranged, ...params.filter((p) => p.low === p.high)].map((p) => {
            const sh = shown[p.id]?.shown;
            const mine = overrides[p.id] !== undefined;
            return html`<tr class=${mine ? "is-yours" : ""}>
              <th scope="row"><span class="param-label">${p.label}</span>
                <code class="param-id">${p.id}</code>
                ${mine && html`<span class="tag tag-yours">Yours</span>`}</th>
              <td class="num">${sh?.low || withUnit(p.low, p.unit)}</td>
              <td class="num">${sh?.central || withUnit(p.central, p.unit)}</td>
              <td class="num">${sh?.high || withUnit(p.high, p.unit)}</td>
              <td><${ChoiceCell} key=${p.id} p=${p} /></td>
              <td><span class="tag" data-kind=${p.kind} title=${p.kind}>${KIND_WORDS[p.kind] || p.kind}</span>
                ${p.status === "draft" && html` <span class="tag" data-status="draft">Draft, to be checked</span>`}</td>
            </tr>`;
          })}
        </tbody>
      </table>
    </div>`}
  <//>`;
}

function Evidence({ id }) {
  const family = reformById(id)?.family || id;
  const ev = useJson(`evidence:${family}`, () => api.evidence(family));
  const cards = (ev.data?.entries || []).filter((e) => e.used_for.includes("evidence_card") || e.entry_type === "outcome");
  const figures = (list, title) =>
    list.length > 0 &&
    html`<div><p class="field-label">${title}</p><ul class="ev-figures">
      ${list.map((o) => html`<li>${o.measure}: <strong>${withUnit(o.value, o.unit)}</strong> (${o.period})</li>`)}
    </ul></div>`;
  return html`<${Card} id="evidence" title="Evidence" sub="Places where a similar rule was tried, and what was permitted before and after.">
    <${Status} state=${ev} what="the evidence" />
    ${ev.data && !cards.length && html`<${Empty} kind="unknown">No evidence entries for this reform yet.<//>`}
    <div class="ev-grid">
      ${cards.map(
        (c) => html`<article class="ev-card">
          <p class="kicker">${c.date_of_change} · ${c.entry_type.replace("_", " ")}</p>
          <h3 class="ev-title">${c.place}</h3>
          <p class="ev-text">${c.what_changed}</p>
          ${figures(c.before, "Before")}
          ${figures(c.after, "After")}
          ${figures(c.findings, "Findings")}
          ${c.rule_summary && html`<p class="ev-text">${c.rule_summary}</p>`}
          <p class="card-sub"><strong>How far it carries over:</strong> ${c.comparability}</p>
          <p class="card-sub">Checked: ${c.verification.replace("_", " ")}. Sources:
            ${c.sources.map((s, i) => html`${i ? "; " : " "}<a href=${s.url} rel="noopener noreferrer" target="_blank">${s.citation}</a>`)}</p>
        </article>`,
      )}
    </div>
  <//>`;
}

/**
 * Four tabs (were six): Drivers and Limits are one tab, "Why and limits"; the brief preview
 * moved under the Decision view's step 5 "Use it". Nothing was removed.
 */
const SIDE_TABS = [
  { id: "decision", label: "Decision" },
  { id: "funnel", label: "Funnel" },
  { id: "why", label: "Why and limits" },
  { id: "evidence", label: "Evidence" },
];

/** The assumptions are controls: they sit in the left panel. Open it and go to them. */
function goToAssumptions() {
  if (prefs.peek().leftMin) setPref({ leftMin: false });
  requestAnimationFrame(() => {
    const el = document.querySelector('[data-zone="left"] #assumptions');
    el?.scrollIntoView({ block: "start" });
    el?.querySelector("h2")?.setAttribute("tabindex", "-1");
    el?.querySelector("h2")?.focus({ preventScroll: true });
  });
}

/**
 * Variants (answer 2's side roads, never the headline): one closed section under the answer
 * with the Alternatives sheet, the "How much reform?" policy dial, Budget and target (ADU)
 * and, for an extra scenario, its records. Each part is the existing component, moved here.
 */
function Variants({ run, id, hidden }) {
  const sc = scenario.value;
  const bench = BENCHMARK_IDS.includes(id);
  const extra = EXTRA_IDS.includes(id);
  if (!bench && !extra) return null;
  return html`<${SpineFold} id="variants" title="Variants" tag="never the headline">
    ${bench && html`<${AlternativesButton} state=${sc.state} reform=${id} title=${run?.reform_results?.[id]?.title || id} />`}
    ${bench && !hidden && html`<${ComparisonFold} key=${`dial-${id}`} id="how-much" title="How much reform?"
        sub="Move the policy dial: homes added at each level the engine ran. Computed when opened; the first time can take about a minute.">
      <${PolicyDial} state=${sc.state} reform=${id} h=${3} />
    <//>`}
    ${id === "adu" &&
    html`<p class="bt-link" data-testid="budget-link"><a class="btn btn-quiet btn-xs" href=${hrefFor("compare")}
      onClick=${() => (budgetOpen.value = true)}>Budget and target: which tested option reaches a target within a budget →</a></p>`}
    ${extra && html`<${RecordsCard} run=${run} id=${id} />`}
  <//>`;
}

/**
 * The right panel's full detail (Expanded). Tabs: Decision (the headline, the transit status
 * table, the decision view), Funnel (from eligible sites to homes built, and the binding
 * constraint), Why and limits (the drivers, what would narrow the range, the limits) and
 * Evidence. Funnel and Why and limits stay in the page when hidden (printing shows them all);
 * the evidence is drawn when its tab is open, the brief preview when its fold is opened.
 */
function SideTabs({ run, withDrivers, best, id, map, lawOn = false }) {
  const [tab, setTab] = useState("decision");
  const bestRun = { ...run, data: best };
  const hidden = hiddenView(best, id);
  const sc = scenario.value;
  const openTab = (to) => (to === "assumptions" ? goToAssumptions() : setTab(to));
  return html`<div class="side-tabs">
    <${Tabs} group="reform-side" label="Reform details" tabs=${SIDE_TABS} current=${tab} onChange=${setTab} />
    <div ...${panelProps("reform-side", "decision", tab)}>
      <${Headline} run=${bestRun} id=${id} map=${map} />
      ${!best && html`<${Status} state=${run} what="the decision view">Running the engine… A large state can take a minute.<//>`}
      <${DecisionView} run=${bestRun} map=${map} id=${id} onTab=${openTab}
        use=${html`<${BriefFold} run=${withDrivers.data ? withDrivers : bestRun} />`} />
      ${!hidden && html`<${HowSure} run=${bestRun} id=${id} />`}
      ${hidden && html`<p class="tod-package-note" role="note" data-testid="tod-hidden-cards-note">${hidden.hidden_word}. ${hidden.rule}</p>`}
      ${BENCHMARK_IDS.includes(id) && !hidden && html`<${LeverCard} state=${scenario.value.state} reform=${id} h=${3} />
        <${PlausibilityCard} state=${scenario.value.state} reform=${id} h=${3} />`}
      <${CurrentLawCard} state=${sc.state} id=${id} run=${best} lawOn=${lawOn}
        names=${Object.fromEntries((map.data?.counties || []).map((c) => [c.fips, c.name]))} />
      <${Variants} run=${best} id=${id} hidden=${hidden} />
    </div>
    <div ...${panelProps("reform-side", "funnel", tab)}>
      <${Funnel} run=${bestRun} id=${id} sc=${sc} map=${map} />
      <${BindingCard} map=${map} id=${id} />
    </div>
    <div ...${panelProps("reform-side", "why", tab)}>
      <${Drivers} run=${withDrivers} id=${id} />
      <${Narrowing} run=${bestRun} id=${id} />
      <${Limits} run=${{ ...run, data: best }} id=${id} />
    </div>
    <div ...${panelProps("reform-side", "evidence", tab)}>${tab === "evidence" && html`<${Evidence} id=${id} />`}</div>
  </div>`;
}

/**
 * The right panel's Preview on Reform: homes added and the change from the baseline (or the
 * transit status), the verdict, the top counties, one line of why and one of limits.
 */
function ReformPreview({ run, best, id, map, onPick }) {
  const e = best?.explanation;
  // The cards wait for the map reply too (the top counties), so nothing moves under the reader.
  const held = Boolean(map?.loading) && !map?.data;
  if (!best || held) return html`<${Status} state=${held && best ? { ...run, data: null, loading: true } : run} what="the results" lines=${3}>Running the engine… A large state can take a minute.<//>`;
  const head = Object.fromEntries((e?.headline?.numbers || []).map((x) => [x.key, x.shown]));
  const added = head.added || numberOf(best, `reform_results.${id}.added`)?.shown;
  const pct = head.pct_change || numberOf(best, `reform_results.${id}.pct_change`)?.shown;
  const hidden = hiddenView(best, id);
  const verdict = e?.verdicts?.[id];
  const limit = e?.limits?.reforms?.[id]?.items?.[0]?.text || e?.limits?.general?.items?.[0]?.text || "";
  const lead = (e?.headline?.numbers || []).find((x) => x.key === "added");
  return html`<div class="pv">
    <${PanelHead} of="answer" />
    ${hidden
      ? html`<${HiddenRange} view=${hidden} />`
      : added && html`<${PreviewCard} label="Homes added alone, likely range" text=${`${added.p10} to ${added.p90}`} sub=${`middle ${added.p50}`} live=${true} testid="pv-lead">
          <${UnitLine} label=${lead?.label?.text} span=${e?.span} /><${EvidenceChip} map=${map} /><//>`}
    ${!hidden && pct && html`<${PreviewCard} label="Change vs baseline" text=${`${pct.p10} to ${pct.p90}`} sub=${`middle ${pct.p50}`} testid="pv-change" />`}
    ${verdict && !hidden && html`<${PreviewCard} label="Verdict" text=${verdict.word} sub=${verdict.why.text} testid="pv-verdict" />`}
    ${map.data?.counties?.length > 0 && html`<${PanelHead} of="where" />`}
    <${TopCounties} map=${map.data} onPick=${onPick} />
    <${PanelHead} of="why" />
    <${OneLine} label="" text=${hidden ? hidden.text : e?.headline?.sentence?.text} testid="pv-why" />
    <${PanelHead} of="sure" />
    <${OneLine} label="Limits" text=${limit} testid="pv-limits" />
    <${HowSureLink} />
    <${StoryStrip} />
    <${ExpandHint} />
  </div>`;
}

export function ReformMode({ map, mapScenario, picked, pick, close, table, setTable, toggleTable }) {
  const id = route.value.param;
  const sc = scenario.value;
  const reform = reformById(id);
  const catalog = useCatalog(sc.state);
  const body = { state: sc.state, reforms: reform ? [reform.id] : [], overrides: sc.overrides, preset: sc.preset };
  const run = useRun(body, { skip: !reform });
  const withDrivers = useRun(body, { drivers: true, skip: !reform || !run.data });
  useEffect(() => learn(run.data), [run.data]);
  // "What this law changes" stays on across reforms and switches off when the screen closes.
  useEffect(() => () => (lawView.value = { ...lawView.peek(), on: false }), []);
  const lawOn = lawView.value.on && LAW_REFORMS.includes(id);
  const actions = html`<${ResultActions} table=${reform ? { open: table, onToggle: toggleTable, ready: Boolean(map.data) || lawView.value.on } : null} />`;
  if (!reform) {
    return html`<${Dock} side="left" mode="reform" title="Scenario" ownTitle="We do not know that reform: pick one below">
        <${ReformPicker} current="" state=${sc.state} catalog=${catalog} />
      <//>
      <${Dock} side="right" mode="reform" title="Details" icon="chart" actions=${actions}>
        <${Empty} kind="none_picked">Pick a reform on the left.<//>
      <//>`;
  }
  const on = sc.reforms.includes(reform.id);
  // A reform that reaches the same lots as one in the scenario cannot join it (the back end
  // refuses that package); the button says why instead.
  const why = on ? "" : overlapReason(catalog.blockers(reform.id, sc.reforms));
  const best = withDrivers.data || run.data;
  const row = map.data?.counties.find((c) => c.fips === picked);
  return html`<${Dock} side="left" mode=${`reform-${reform.id}`} title="Scenario" busy=${run.loading}
      ownTitle=${`How it works: ${reform.short || reform.name}, alone`}>
      <${ReformPicker} current=${reform.id} state=${sc.state} catalog=${catalog} />
      <p class="page-lead">${(reform.group === "extra" && catalog.description(reform.id)) || reform.line}</p>
      <button type="button" class=${`btn btn-xs ${on || why ? "btn-quiet" : "btn-primary"}`}
        aria-pressed=${on ? "true" : "false"} aria-disabled=${why ? "true" : undefined}
        aria-describedby=${why ? "add-why" : undefined} data-testid="add-to-scenario"
        onClick=${why ? undefined : () => toggleReform(reform.id)}>
        ${on ? "In the scenario" : "Add to scenario"}
      </button>
      ${why && html`<p class="switch-why" id="add-why">${why}</p>`}
      <${MapFunnelSteps} state=${sc.state} reform=${reform.id} overrides=${sc.overrides} fips=${picked}
        countyName=${row?.name || ""} />
      <${Assumptions} id=${reform.id} run=${{ ...run, data: best }} />
    <//>
    <${Dock} side="right" mode=${picked ? "county" : table ? "table" : "reform"} title=${picked ? "County" : "Decision, and how sure"} icon="chart"
      sub=${picked ? `${reform.name}, alone` : "Answer, why, drivers and limits"}
      chip=${withDrivers.data ? "Drivers ready" : "Drivers"} busy=${withDrivers.loading} actions=${actions}>
      ${picked && lawOn
        ? html`<${LawCard} key=${`law-${picked}`} state=${sc.state} reform=${reform.id} fips=${picked} onClose=${close} />`
        : table && lawOn
          ? html`<${LawTable} state=${sc.state} reform=${reform.id} onOpen=${pick} selected=${picked} />
            <div class="dock-foot"><button type="button" class="btn btn-quiet btn-xs" onClick=${() => setTable(false)}>
              <${Icon} name="chevronLeft" size=${15} /><span>Back to the decision view</span></button></div>`
        : picked
        ? html`<${CountyPanel} key=${picked} sc=${mapScenario} fips=${picked} row=${row} ids=${map.data?.ids}
            run=${run.data} onClose=${close} funnel=${false} />`
        : table && map.data
          ? html`<${CountyTable} map=${map.data} onOpen=${pick} selected=${picked} />
            <div class="dock-foot"><button type="button" class="btn btn-quiet btn-xs" onClick=${() => setTable(false)}>
              <${Icon} name="chevronLeft" size=${15} /><span>Back to the decision view</span></button></div>`
          : panelWide.value
            ? html`<${SideTabs} run=${run} withDrivers=${withDrivers} best=${best} id=${reform.id} map=${map} lawOn=${lawOn} />`
            : html`<${ReformPreview} run=${run} best=${best} id=${reform.id} map=${map} onPick=${pick} />`}
    <//>`;
}
