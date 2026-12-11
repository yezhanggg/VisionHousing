/**
 * Mode 2, Reform: one reform at a time, run alone against the baseline. The map shades the
 * counties by what this reform alone adds.
 *   left panel   the shared left panel (ui/controls.js; this screen is the Results panel's Why
 *                tab), with this screen's own part, "Why: <reform>, alone": the reform picker, "Add to scenario", the funnel stage
 *                stepper for the map (ui/map-funnel.js) and the assumptions (Range / Low /
 *                Central / High / Custom).
 *                What the map shows is picked in the panel's "Map" section (ui/map-shows.js).
 *   right panel  the results, short by default (`WhyParts`), with a row of jump links on top
 *                (Decision · Drivers and limits · Steps · Evidence · Full detail; never a second
 *                row of tabs). Header: Story, Share and export. The short view: Decision (the
 *                headline with homes added as its likely range, said once, and its evidence-grade
 *                chip; the decision as a few bullets; the biggest loss; "All counties (table)")
 *                and Drivers and limits (the tornado; what the model cannot tell you). "Expand"
 *                (ui/preview.js `LookMore`, the same as on Compare and a county on the Answer: the panel keeps its
 *                size, the rest shows in place, "Show less" puts the short view back) holds Steps
 *                (eligible lots to homes built, and the binding constraint), Evidence (drawn
 *                when it comes near) and Full detail: the numbers with their sources (formula,
 *                sources, assumption ids), the five-step briefing of ui/decision.js with the
 *                folded brief preview in its step 5, the paired readouts, the lever and
 *                plausibility cards, the Current law card of ui/current-law.js, the closed
 *                Variants section ("never the headline": Alternatives, the "How much reform?"
 *                policy dial, Budget and target for ADU, an extra scenario's records) and "What
 *                would narrow the range". A jump link to a part in Expand opens Expand first.
 *                A picked county opens in the right panel instead.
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
import { BENCHMARK_IDS, EXTRA_IDS, offeredIn, reformById, reformsFor } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { api, IS_STATIC, LOCAL_ONLY } from "../lib/api.js";
import { learn, numberOf, useJson, useRun } from "../lib/data.js";
import { withUnit } from "../lib/format.js";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, lookMore, prefs, route, scenario, setLookMore, setPref, toggleReform, updateScenario } from "../state/store.js";
import { Card, Empty, RangeBar, scaleOf, Status } from "../ui/bits.js";
import { Gap } from "../ui/gap.js";
import { BriefFold } from "../ui/brief.js";
import { About } from "../ui/charts.js";
import { BindingCard, decisionOf, DecisionView, HowSure, LeverFlag, Narrowing } from "../ui/decision.js";
import { LeverCard } from "../ui/lever.js";
import { PlausibilityCard } from "../ui/plausibility.js";
import { CountyPanel } from "../ui/county-panel.js";
import { CountyTable } from "../ui/county-table.js";
import { Icon } from "../ui/icons.js";
import { Dock, ResultActions, TableButton } from "../ui/dock.js";
import { dur, play, Ticker } from "../ui/motion.js";
import { MapFunnelSteps, previewStage, stageName, stageOfRow, stagesOf, unitWord, useFunnelPreview, useTractFunnel } from "../ui/map-funnel.js";
import { rampClass, TinyMap } from "../ui/tiny-map.js";
import "../../css/funnel.css";
import "../../css/look.css";
import { KeyPoints, LookMore, scrollInPanel, whyJump } from "../ui/preview.js";
import { LimitsFold } from "../ui/limits.js";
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

/**
 * The answer, short: what this reform alone adds as its likely range (the one place the short
 * view shows it), its middle (a number button: its formula, sources and assumption ids), and
 * the evidence-grade chip. The numbers with their sources (`WhyNumbers`) and the sentences that say the range again
 * wait in Expand.
 */
function Headline({ run, id, map = null }) {
  const e = run.data?.explanation;
  // The reform runs alone, so the headline's "added" and "change" are this reform's own
  // numbers; their text matches the sentence above them.
  const head = Object.fromEntries((e?.headline?.numbers || []).map((x) => [x.key, x.shown]));
  const withText = (n, sh) => (n && sh ? { ...n, shown: sh } : n);
  const added = withText(numberOf(run.data, `reform_results.${id}.added`), head.added);
  // The transit status: a hidden statewide range shows the status instead (api/status_view.py).
  const hidden = hiddenView(run.data, id);
  if (hidden) {
    return html`<${Card} id="headline" title="What it adds, alone"
        sub=${html`Against the <${Term} id="baseline">baseline<//>, over ${e?.span || "the next five years"}.`}>
      <${HiddenRange} view=${hidden} />
      <p class="sentence" data-testid="tod-status-text">${viewText(hidden)}</p>
    <//>`;
  }
  return html`<${Card} id="headline" title="What it adds, alone"
      sub=${html`Against the <${Term} id="baseline">baseline<//>, over ${e?.span || "the next five years"}.`}>
    <${Status} state=${run} what="the results">Running the engine… A large state can take a minute.<//>
    ${added &&
    html`<div class="lead" data-testid="why-range"><p class="lead-label">Homes added, likely range</p>
      <p class="lead-number"><${Ticker} text=${`${added.shown.p10} to ${added.shown.p90}`} live=${true} /></p>
      <${EvidenceChip} map=${map} />
      <p class="headline-sub" data-testid="why-middle">Middle estimate:
        <${Num} of="Homes added, middle" n=${added} text=${added.shown.p50} /> homes.</p></div>`}
    <${PartialLabel} view=${statusView(run.data, id)} />
    ${run.data && html`<${LeverFlag} run=${run} id=${id} />`}
    <${OutsideCount} run=${run.data} id=${id} />
  <//>`;
}

/**
 * The decision in a few bullets, each the engine's or the map reply's own words: the verdict and
 * why, a state law already in force, the county that gains most, and what to ask next. No
 * sentence here says the likely range again (the headline above holds it once).
 */
function DecisionPoints({ run, id, map }) {
  const e = run.data?.explanation;
  const verdict = e?.verdicts?.[id];
  const d = decisionOf(map, id);
  const hidden = hiddenView(run.data, id);
  const b = d?.binding?.binding;
  const items = [
    verdict && { key: "verdict", lead: verdict.word, text: verdict.why.text },
    d?.state_law && { key: "law", lead: "State law:", text: d.state_law },
    d?.top_county && !hidden && { key: "county", lead: "Most in", text: `${d.top_county.name}: ${d.top_county.added.shown.p50}, middle.` },
    b?.question && { key: "ask", lead: "Ask next:", text: b.question },
  ];
  return html`<${KeyPoints} items=${items} testid="why-decision" />`;
}

/**
 * The numbers with their sources (in Expand): homes added and the change from the baseline as
 * likely ranges, each number opening its formula, sources and assumption ids (`Num`), the
 * verdict, and the engine's sentence. Never left out: this is where the short view's range
 * shows where it comes from.
 */
function WhyNumbers({ run, id }) {
  const e = run.data?.explanation;
  if (!e) return null;
  const head = Object.fromEntries((e?.headline?.numbers || []).map((x) => [x.key, x.shown]));
  const withText = (n, sh) => (n && sh ? { ...n, shown: sh } : n);
  const added = withText(numberOf(run.data, `reform_results.${id}.added`), head.added);
  const pct = withText(numberOf(run.data, `reform_results.${id}.pct_change`), head.pct_change);
  const verdict = e?.verdicts?.[id];
  const hidden = hiddenView(run.data, id);
  return html`<section class="card why-numbers" data-testid="why-numbers" aria-labelledby="why-numbers-title">
    <header class="card-head"><div>
      <h2 class="card-title" id="why-numbers-title">The numbers, with their sources</h2>
      <p class="card-sub">Open a number for its formula, its sources and the assumptions it uses.</p>
    </div></header>
    <div class="card-body">
      ${hidden
        ? html`<dl class="reform-numbers">
          <div><dt>Homes added</dt><dd><strong>${hidden.not_shown}</strong>
            ${measuredLine(hidden) && html`<span class="headline-sub">${measuredLine(hidden)}</span>`}</dd></div>
          <div><dt>Change from baseline</dt><dd><strong>${hidden.not_shown}</strong></dd></div>
        </dl>`
        : html`<p class="sentence">${e.headline.sentence.text}</p>
        <dl class="reform-numbers">
          <div><dt>Homes added</dt><dd><${Num} of="Homes added" n=${added} size="lg"
            text=${added && `${added.shown.p10} to ${added.shown.p90}`} /><span class="headline-sub">middle ${added?.shown.p50}</span></dd></div>
          <div><dt>Change from baseline</dt><dd><${Num} of="Change from baseline" n=${pct} size="lg"
            text=${pct && `${pct.shown.p10} to ${pct.shown.p90}`} /><span class="headline-sub">middle ${pct?.shown.p50}</span></dd></div>
          ${verdict && html`<div><dt>Verdict</dt><dd><strong class="verdict-word">${verdict.word}</strong>
            <span class="headline-sub">${verdict.why.text}</span></dd></div>`}
        </dl>`}
    </div>
  </section>`;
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

/**
 * What the model cannot tell you, short by default (ui/limits.js `LimitsFold`): the reform's
 * own limits lead, then the model's general ones, then the notes on this reform; the first
 * three as one-line bullets, and "Show all limits (N)" opens every one in full, in place.
 */
function Limits({ run, id }) {
  const e = run.data?.explanation;
  const mine = e?.limits?.reforms?.[id];
  const general = e?.limits?.general;
  const notes = e?.reform_notes?.[id] || [];
  const groups = [
    mine && { key: "reform", title: "", items: mine.items },
    general && { key: "general", title: general.title, items: general.items },
    notes.length > 0 && { key: "notes", title: "Notes on this reform", items: notes },
  ];
  return html`<${Card} id="limits" title="What the model cannot tell you">
    ${!e && html`<${Status} state=${run} what="the limits" />`}
    ${e && html`<${LimitsFold} groups=${groups} testid="why-limits" label="Every limit of this reform and of the model" />`}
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

/**
 * Where an assumption's range comes from (the ledger's `kind`), in the documents' words
 * (docs/MODEL_AND_ASSUMPTIONS.md section 2). Two of them are also evidence labels
 * (assumptions/evidence_classes.yaml) and use the same words: "Set by the Challenge", "Judgement".
 */
const KIND_WORDS = {
  sourced: "Sourced",
  calibrated: "Calibrated",
  benchmark: "Set by the Challenge",
  judgement: "Judgement",
};

/**
 * Where a group's ranges come from, and how many are still to be checked, as one plain line
 * (the counts of the group's own rows), so the same two chips are not repeated on every row.
 * Returns the line and the group's most common kind and status: a row shows a chip only where
 * it differs from them.
 */
function groupStatus(list) {
  const count = (key) => list.reduce((m, p) => m.set(p[key], (m.get(p[key]) || 0) + 1), new Map());
  const kinds = [...count("kind").entries()].sort((x, y) => y[1] - x[1]);
  const drafts = list.filter((p) => p.status === "draft").length;
  const from = kinds.map(([k, n]) => `${(KIND_WORDS[k] || k).toLowerCase()} (${n})`).join(", ");
  const check = drafts === 0 ? "All checked against a source." : drafts === list.length ? "All still to be checked." : `${drafts} of ${list.length} still to be checked.`;
  return { line: `Where the ranges come from: ${from}. ${check}`, kind: kinds[0]?.[0], draftMost: drafts * 2 >= list.length };
}

/**
 * One group of assumptions as a table that reads as a list of small rows in the narrow left
 * panel: the assumption's name (its ledger id under it, shown on hover or focus), then its low,
 * central and high values on one line, each with its own small label, then (live app) the
 * reader's choice. Where the ranges come from is one line for the group (`groupStatus`); a row
 * carries a chip only where it differs. The table keeps its roles (set explicitly, since the
 * rows are laid out as blocks) so a screen reader still reads it as a table.
 */
function AssumptionTable({ kind, title, note, list, family, shown, overrides }) {
  const cap = `as-cap-${kind}`;
  const st = groupStatus(list);
  // The ranged group is open; the fixed values (read less often) wait in a closed fold.
  return html`<details class="as-group" data-group=${kind} open=${kind === "ranged"}>
    <summary><span class="as-group-title" id=${cap}>${title} (${list.length})<span class="as-group-note">${note}</span></span></summary>
    <p class="as-status" data-testid="as-status">${st.line}</p>
    <table class="table as-table" role="table" aria-labelledby=${cap}>
      <caption class="visually-hidden">${title}: assumptions of ${family}, with low, central and high values</caption>
      <thead class="visually-hidden" role="rowgroup"><tr role="row">
        <th scope="col" role="columnheader">Assumption</th><th scope="col" role="columnheader" class="num">Low</th>
        <th scope="col" role="columnheader" class="num">Central</th><th scope="col" role="columnheader" class="num">High</th>
        <th scope="col" role="columnheader">Your choice</th><th scope="col" role="columnheader">Tag</th>
      </tr></thead>
      <tbody role="rowgroup">
        ${list.map((p) => {
          const sh = shown[p.id]?.shown;
          const mine = overrides[p.id] !== undefined;
          const draft = p.status === "draft";
          return html`<tr class=${`as-row ${mine ? "is-yours" : ""}`} role="row">
            <th scope="row" role="rowheader" class="as-name"><span class="param-label">${p.label}</span>
              <code class="param-id">${p.id}</code>
              ${mine && html`<span class="tag tag-yours">Yours</span>`}</th>
            <td class="num as-val" role="cell" data-label="Low">${sh?.low || withUnit(p.low, p.unit)}</td>
            <td class="num as-val is-central" role="cell" data-label="Central">${sh?.central || withUnit(p.central, p.unit)}</td>
            <td class="num as-val" role="cell" data-label="High">${sh?.high || withUnit(p.high, p.unit)}</td>
            <td class="as-choice" role="cell"><${ChoiceCell} key=${p.id} p=${p} /></td>
            <td class="as-tag" role="cell">
              <span class=${`tag ${p.kind === st.kind ? "visually-hidden" : ""}`} data-kind=${p.kind}>${KIND_WORDS[p.kind] || p.kind}</span>
              ${draft && html` <span class=${`tag ${st.draftMost ? "visually-hidden" : ""}`} data-status="draft">Draft, to be checked</span>`}
              ${!draft && st.draftMost && html` <span class="tag" data-status="checked">Checked against a source</span>`}</td>
          </tr>`;
        })}
      </tbody>
    </table>
  </details>`;
}

/**
 * The short view: the assumptions that move this reform's result most, in the engine's own
 * driver order (`explanation.drivers.<reform>.items`, each moved alone from low to high), each
 * as its name and a small low – central – high range. Empty when the run has no drivers.
 */
function TopAssumptions({ id, run, params, shown, overrides }) {
  const items = run.data?.explanation?.drivers?.[id]?.items || [];
  const byId = new Map(params.map((p) => [p.id, p]));
  const top = items.map((x) => byId.get(x.parameter)).filter(Boolean);
  if (!top.length) return null;
  return html`<section class="as-top" aria-labelledby="as-top-title" data-testid="assumptions-top">
    <p class="as-group-title" id="as-top-title">What moves this result most (${top.length})<span class="as-group-note">each moved alone from low to high</span></p>
    <ol class="as-top-list">
      ${top.map((p, k) => {
        const sh = shown[p.id]?.shown;
        const lo = sh?.low || withUnit(p.low, p.unit);
        const mid = sh?.central || withUnit(p.central, p.unit);
        const hi = sh?.high || withUnit(p.high, p.unit);
        const span = p.high - p.low;
        const t = span ? Math.min(1, Math.max(0, (p.central - p.low) / span)) : 0.5;
        return html`<li class=${`as-top-row ${overrides[p.id] !== undefined ? "is-yours" : ""}`} key=${p.id}>
          <span class="as-top-name"><span class="as-top-n" aria-hidden="true">${k + 1}</span>${p.label}</span>
          <span class="as-mini" aria-label=${`low ${lo}, central ${mid}, high ${hi}`}>
            <span class="as-mini-lo" aria-hidden="true">${lo}</span>
            <span class="as-mini-track" aria-hidden="true"><span class="as-mini-dot" style=${`--t: ${t.toFixed(3)}`}></span></span>
            <span class="as-mini-hi" aria-hidden="true">${hi}</span>
            <span class="as-mini-mid" aria-hidden="true">central ${mid}</span>
          </span>
        </li>`;
      })}
    </ol>
  </section>`;
}

function Assumptions({ id, run }) {
  const family = reformById(id)?.family || id;
  const detail = useJson(`reform:${id}`, () => api.reform(id));
  const shown = run.data?.explanation?.assumptions || {};
  const overrides = scenario.value.overrides;
  const params = detail.data?.parameters || [];
  const ranged = params.filter((p) => p.low !== p.high);
  const yours = Object.keys(overrides).length;
  const hasTop = (run.data?.explanation?.drivers?.[id]?.items || []).length > 0;
  return html`<${Card} id="assumptions" title="Assumptions"
      sub=${html`Each has a low, central and high value in the <${Term} id="ledger">Assumption Ledger<//>.`}
      action=${yours > 0 &&
      html`<button type="button" class="btn btn-quiet" onClick=${() => updateScenario({ overrides: {} })}>Reset all (${yours})</button>`}>
    ${IS_STATIC &&
    (yours > 0 || (scenario.value.preset || "central") !== "central"
      ? html`<p class="static-inline" role="note" data-testid="assumptions-static-custom">${LOCAL_ONLY} This link changes the assumptions or the housing cycle, so this site shows no result for it; the table below lists the default ranges only.</p>`
      : html`<p class="static-inline" role="note">${LOCAL_ONLY} This site shows the default assumptions.</p>`)}
    <${CycleChoice} />
    <${Status} state=${detail} what="the assumptions" />
    <${TopAssumptions} id=${id} run=${run} params=${params} shown=${shown} overrides=${overrides} />
    ${params.length > 0 &&
    html`<details class="as-all" data-testid="assumptions-all" open=${!hasTop || yours > 0}>
      <summary><span class="as-all-title">All assumptions (${params.length})</span><span class="as-all-note">names, values and where each comes from</span></summary>
      <p class="card-sub as-about">The tag says where a range comes from: sourced (read from a cited publication), calibrated (fitted by a validation job), set by the Challenge, or judgement (the team's documented choice, with a wide range). By default the model draws each across its range.</p>
      ${detail.data?.definition &&
      html`<div class="definition">
        <p>${detail.data.definition.handbook_text || detail.data.definition.description}</p>
        ${detail.data.definition.handbook_text && html`<p class="card-sub">${detail.data.definition.description}</p>`}
      </div>`}
      <div class="as-groups">
        ${[
          ["ranged", "Drawn across a range", "the model draws a value between low and high", ranged],
          ["fixed", "Fixed values", "one value, the same in every draw", params.filter((p) => p.low === p.high)],
        ].map(([key, title, note, list]) => list.length > 0 && html`<${AssumptionTable} key=${key} kind=${key} title=${title}
            note=${note} list=${list} family=${family} shown=${shown} overrides=${overrides} />`)}
      </div>
    </details>`}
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
 * The parts of the right panel, in reading order; the row of jump links at the top names them
 * (no second row of tabs). The short view holds the first two; Expand (`LookMore`) holds the
 * rest (`more`): the steps, the evidence and the full detail.
 */
const WHY_PARTS = [
  { id: "decision", label: "Decision" },
  { id: "why", label: "Drivers and limits" },
  { id: "funnel", label: "Steps", more: true },
  { id: "evidence", label: "Evidence", more: true },
  { id: "detail", label: "Full detail", more: true },
];

/** The id of Why's Expand region (`LookMore`). */
const WHY_FULL = "why-full";

/** True when a part sits in Expand. */
function inExpand(part) {
  return Boolean(WHY_PARTS.find((t) => t.id === part)?.more);
}

/**
 * Bring a part of the right panel into view and put the keyboard on its first heading. A part
 * in Expand opens Expand first (the part is drawn on the next frame, so this waits for it).
 */
function jumpTo(part) {
  if (inExpand(part) && !lookMore.peek()) setLookMore(true);
  let tries = 0;
  const go = () => {
    const el = document.getElementById(`reform-side-panel-${part}`);
    if (!el) {
      if (tries++ < 60) requestAnimationFrame(go);
      return;
    }
    // Under the sticky row of jump links (on a phone, under the sheet's tab row); kept there
    // while the parts above it finish drawing.
    scrollInPanel(el, { offset: 56, follow: true });
    const head = el.querySelector("h2, h3");
    head?.setAttribute("tabindex", "-1");
    head?.focus({ preventScroll: true });
  };
  go();
}

/**
 * The biggest loss, in one line at the top of Why: the stage the decision block names as the
 * binding constraint, the share lost there and who can act on it (the map reply's own words),
 * with links to the steps and to what would move it (the Variants).
 */
function BiggestLoss({ map, id }) {
  const bc = decisionOf(map, id)?.binding;
  const b = bc?.binding;
  if (!b?.name) return null;
  const stage = (bc.stages || []).find((s) => s.name === b.name) || null;
  const lost = stage?.lost_text || "";
  const actor = stage?.actor_word || "";
  // The Variants sit in Expand's full detail: open Expand, then the fold once it is drawn.
  const openVariants = (e) => {
    e.preventDefault();
    if (!lookMore.peek()) setLookMore(true);
    let tries = 0;
    const go = () => {
      const fold = document.getElementById("spine-variants");
      if (!fold) {
        if (tries++ < 60) requestAnimationFrame(go);
        return;
      }
      if ("open" in fold) fold.open = true;
      scrollInPanel(fold, { offset: 56 });
    };
    go();
  };
  return html`<p class="why-loss" data-testid="why-loss">
    <strong>Biggest loss:</strong> ${b.name}${lost ? ` (${lost} lost)` : ""}${actor ? ` · who can act: ${actor}` : ""}.
    <a class="al-link" href="#reform-side-panel-funnel" onClick=${(e) => {
      e.preventDefault();
      jumpTo("funnel");
    }}>See the steps</a>
    <a class="al-link" href="#spine-variants" onClick=${openVariants}>What would move it</a>
  </p>`;
}

/**
 * Where each step keeps its lots: one tiny map per stage of the reform's funnel, each county
 * shaded by its value at that stage on a four-step ramp of the stage's own largest value (the
 * tract-funnel reply's county values; drawing only, the values are in the steps below and in
 * the map's own funnel mode). Only for a reform that works tract by tract; drawn when near.
 */
function StageMaps({ sc, id }) {
  const reply = useTractFunnel(sc.state, id, sc.overrides).data;
  const steps = stagesOf(reply, id);
  const fips = reply?.counties || [];
  if (steps.length < 2 || !fips.length) return null;
  return html`<section class="why-stages" data-testid="why-stage-maps" aria-label="Where each step keeps its lots">
    <p class="look-kicker">Where each step keeps lots</p>
    <ol class="why-stage-list">
      ${steps.map((st, i) => {
        const vals = st.counties?.p50 || [];
        const top = Math.max(0, ...vals.filter(Number.isFinite));
        const classes = Object.fromEntries(fips.map((f, k) => [f, rampClass(vals[k], top)]));
        const name = stageName(st);
        return html`<li key=${i}><${TinyMap} state=${sc.state} classes=${classes} w=${70} testid="tiny-map-stage"
          caption=${`${i + 1} ${name}`} label=${`Step ${i + 1}, ${name}: each county shaded by its ${unitWord(st.unit)} at this step, darker is more`} /></li>`;
      })}
    </ol>
    <p class="why-stage-key">Darker: more at that step, in each map's own scale.</p>
  </section>`;
}

/**
 * The row of jump links over the parts: plain links, one line, sticky under the summary. A part
 * in Expand is marked while Expand is closed (`data-in-expand`); picking it opens Expand.
 */
function WhyJump() {
  const open = lookMore.value;
  return html`<nav class="why-jump" aria-label="Parts of this view" data-testid="why-jump">
    ${WHY_PARTS.map((t) => {
      const shut = t.more && !open;
      return html`<a class=${`why-jump-link ${shut ? "is-in-expand" : ""}`} href=${`#reform-side-panel-${t.id}`} data-part=${t.id}
          data-in-expand=${shut ? "true" : undefined} aria-controls=${shut ? WHY_FULL : undefined}
          title=${shut ? `${t.label}: opens Expand` : undefined}
          onClick=${(e) => {
            e.preventDefault();
            jumpTo(t.id);
          }}>${t.label}</a>`;
    })}
  </nav>`;
}

/**
 * Draw `children` once the section comes near the screen (the evidence cards ask for their own
 * reply), so opening the view asks only for what is in sight. The section keeps its place.
 */
function WhenNear({ children }) {
  const ref = useRef(null);
  const [near, setNear] = useState(typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (near || !ref.current) return undefined;
    const io = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && setNear(true), { rootMargin: "400px 0px" });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [near]);
  return html`<div ref=${ref}>${near ? children : null}</div>`;
}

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
 * The right panel, short by default: a row of jump links on top (`WhyJump`), then Decision (the
 * headline with the likely range, said once; the decision as a few bullets; the biggest loss;
 * the county table button) and Drivers and limits (the top drivers, what the model cannot tell
 * you). "Expand" (ui/preview.js `LookMore`, the same as on Compare and a county on the Answer) shows the rest in
 * place: Steps (from eligible sites to homes built, and the binding constraint), Evidence (drawn
 * when it comes near, `WhenNear`) and the full detail (the numbers with their sources, the
 * five-step decision view with the brief, how sure, the lever and plausibility cards, the
 * current law, the variants, what would narrow the range).
 */
function WhyParts({ run, withDrivers, best, id, map, lawOn = false, tableButton = null }) {
  const bestRun = { ...run, data: best };
  // Arriving from an Answer link ("What moves this number"): bring its part into view once the
  // parts above it are drawn.
  useEffect(() => {
    const part = whyJump.peek();
    if (!part || !best) return undefined;
    whyJump.value = "";
    const t = setTimeout(() => jumpTo(part), 120);
    return () => clearTimeout(t);
  }, [Boolean(best)]);
  const hidden = hiddenView(best, id);
  const sc = scenario.value;
  const openTab = (to) => (to === "assumptions" ? goToAssumptions() : jumpTo(to));
  const part = (key) => ({ id: `reform-side-panel-${key}`, class: "why-part", "data-part": key, "aria-labelledby": `reform-side-head-${key}` });
  const head = (key) => html`<h2 class="why-part-head" id=${`reform-side-head-${key}`}>${WHY_PARTS.find((t) => t.id === key).label}</h2>`;
  return html`<div class="side-tabs why-parts" data-testid="why-parts">
    <${WhyJump} />
    <section ...${part("decision")}>
      ${head("decision")}
      <${Headline} run=${bestRun} id=${id} map=${map} />
      ${!best && html`<${Status} state=${run} what="the decision">Running the engine… A large state can take a minute.<//>`}
      ${best && html`<${DecisionPoints} run=${bestRun} id=${id} map=${map} />`}
      <${BiggestLoss} map=${map} id=${id} />
      ${tableButton}
    </section>
    <section ...${part("why")}>
      ${head("why")}
      <${Drivers} run=${withDrivers} id=${id} />
      <${Limits} run=${bestRun} id=${id} />
    </section>
    <${LookMore} id=${WHY_FULL} label="Steps, evidence and full detail"
        what="The steps from lots to homes, the evidence, and every number with its sources">
      <section ...${part("funnel")}>
        ${head("funnel")}
        <${StageMaps} sc=${sc} id=${id} />
        <${Funnel} run=${bestRun} id=${id} sc=${sc} map=${map} />
        <${BindingCard} map=${map} id=${id} />
      </section>
      <section ...${part("evidence")}>
        ${head("evidence")}
        <${WhenNear}><${Evidence} id=${id} /><//>
      </section>
      <section ...${part("detail")}>
        ${head("detail")}
        <${WhyNumbers} run=${bestRun} id=${id} />
        <${DecisionView} run=${bestRun} map=${map} id=${id} onTab=${openTab} compact=${true}
          use=${html`<${BriefFold} run=${withDrivers.data ? withDrivers : bestRun} />`} />
        ${!hidden && html`<${HowSure} run=${bestRun} id=${id} />`}
        ${hidden && html`<p class="tod-package-note" role="note" data-testid="tod-hidden-cards-note">${hidden.hidden_word}. ${hidden.rule}</p>`}
        ${BENCHMARK_IDS.includes(id) && !hidden && html`<${LeverCard} state=${sc.state} reform=${id} h=${3} />
          <${PlausibilityCard} state=${sc.state} reform=${id} h=${3} />`}
        <${CurrentLawCard} state=${sc.state} id=${id} run=${best} lawOn=${lawOn}
          names=${Object.fromEntries((map.data?.counties || []).map((c) => [c.fips, c.name]))} />
        <${Variants} run=${best} id=${id} hidden=${hidden} />
        <${Narrowing} run=${bestRun} id=${id} />
      </section>
    <//>
  </div>`;
}

/**
 * A state bill opened in a state that does not offer it (a link, or another state picked while
 * it was open): the engine refuses it there (HTTP 400, `reform_not_available`), so nothing is
 * run and no server message shows. One plain line, and a link back to the state's results.
 */
function NotOffered({ reform, state }) {
  const place = stateName(state);
  return html`<${Gap} block=${true} kind="not_applicable" title=${reform.name} testid="bill-not-offered">
    This is a Pennsylvania bill; it is not available in ${place}.${" "}
    <a href=${hrefFor("state")} data-testid="bill-not-offered-back">Back to the results for ${place}</a><//>`;
}

export function ReformMode({ map, mapScenario, picked, pick, close, table, setTable, toggleTable }) {
  const id = route.value.param;
  const sc = scenario.value;
  const reform = reformById(id);
  // Offered in this state (a state bill only in its own state); otherwise nothing is run.
  const here = Boolean(reform) && offeredIn(reform.id, sc.state);
  const catalog = useCatalog(sc.state);
  const body = { state: sc.state, reforms: here ? [reform.id] : [], overrides: sc.overrides, preset: sc.preset };
  const run = useRun(body, { skip: !here });
  const withDrivers = useRun(body, { drivers: true, skip: !here || !run.data });
  useEffect(() => learn(run.data), [run.data]);
  // "What this law changes" stays on across reforms and switches off when the screen closes.
  useEffect(() => () => (lawView.value = { ...lawView.peek(), on: false }), []);
  const lawOn = lawView.value.on && LAW_REFORMS.includes(id);
  const actions = html`<${ResultActions} />`;
  // The county table opens from the results ("All counties (table)"), not from the header.
  const tableButton = reform && html`<div class="pv-card-foot pv-table-foot"><${TableButton} open=${table} onToggle=${toggleTable}
    ready=${Boolean(map.data) || lawView.value.on} /></div>`;
  if (!reform) {
    return html`<${Dock} side="left" mode="reform" title="Controls" ownTitle="We do not know that reform: pick one below">
        <${ReformPicker} current="" state=${sc.state} catalog=${catalog} />
      <//>
      <${Dock} side="right" mode="reform" title="Details" icon="chart" actions=${actions}>
        <${Empty} kind="none_picked">Pick a reform on the left.<//>
      <//>`;
  }
  if (!here) {
    return html`<${Dock} side="left" mode="reform" title="Controls" ownTitle=${`Not available in ${stateName(sc.state)}: pick a reform below`}>
        <${ReformPicker} current="" state=${sc.state} catalog=${catalog} />
      <//>
      <${Dock} side="right" mode="reform" title="Results" icon="chart" sub=${`${reform.short || reform.name} · ${stateName(sc.state)}`}>
        <${NotOffered} reform=${reform} state=${sc.state} />
      <//>`;
  }
  const on = sc.reforms.includes(reform.id);
  // A reform that reaches the same lots as one in the scenario cannot join it (the back end
  // refuses that package); the button says why instead.
  const why = on ? "" : overlapReason(catalog.blockers(reform.id, sc.reforms));
  const best = withDrivers.data || run.data;
  const row = map.data?.counties.find((c) => c.fips === picked);
  return html`<${Dock} side="left" mode=${`reform-${reform.id}`} title="Controls" busy=${run.loading}
      ownTitle=${`Why: ${reform.short || reform.name}, alone`}>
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
    <${Dock} side="right" mode=${picked ? "county" : table ? "table" : "reform"} title="Results" icon="chart"
      sub=${picked ? `${row?.name || "County"} · ${reform.name}, alone` : `Decision, and how sure · ${reform.short || reform.name}, alone`}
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
          : html`<${WhyParts} run=${run} withDrivers=${withDrivers} best=${best} id=${reform.id} map=${map} lawOn=${lawOn}
              tableButton=${tableButton} />`}
    <//>`;
}
