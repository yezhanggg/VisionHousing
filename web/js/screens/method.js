/**
 * The Methods & GitHub page (#/method; `MethodPage`): a plain scrolling page with no map and
 * no panels, edge to edge with the tool's side gutter. It opens with what we do, in plain
 * words, for an everyday reader: a title, one line, a "View the code on GitHub" button, then
 * four short parts (`ABOUT`: Data we use, Methods, Baseline, Model and techniques), each a few
 * bullets and one link to the full document in the repository. Nothing there is a number: the
 * words summarise the repository's documents, and every number is the engine's own, below.
 *
 * Under them, "The full detail" for the state in view: the contents as a row of pills, then a
 * grid of cards (3 columns wide, 2 on a tablet, 1 on a phone). How the numbers are made (one key
 * number; the bars behind "Details"), then "How sure" (ui/how-sure.js: the baseline back-test,
 * the richer forecasts tried, the facts behind the inputs and the kind of a reform's range, one
 * short row each, read from the saved files), then one card per part, in the order of answer 4,
 * "How sure" (`SECTIONS`): evidence grade (the confidence signals) → back-test (validation, the
 * baseline rule contest, error by kind of place, the baseline card) → what is judgement (the
 * Assumption Ledger, take-up beside the record, the data report card) → what would flip it (the
 * sparse-data test and the ADU take-up x cost grid from ui/comparisons.js, asked for only when
 * opened) → second opinions (the county model check, and the county atlas drawn once its part
 * is opened), then the sources, the glossary and downloads. No run strip and no steps bar sit on
 * top (the page is read, not worked), and no "Next question" pill at its end (the contents list
 * at the top is the way around); a grade chip in the tool
 * lands on the Evidence grade part (`methodJump`).
 * Each card shows a short heading, one plain line and at most three bullets; the full part
 * (tables, long text, source lists) is behind a "Details" fold, closed by default.
 * The in-page contents list uses buttons that scroll, not "#" links, because the address
 * hash holds the route and the scenario.
 *
 * Data: GET /report-card, /provenance, /ledger and /validation for the state, the export
 * links of the current scenario, and the site's `how-sure.json` (lib/api.js `howSure`);
 * GET /states/ST/comparisons?part=ablation and ?part=matrix once the folded section opens.
 * The validation reply's `by_place` part carries the back-test broken down by kind of place,
 * each county's median signed error with its map class, and the sentences written from them;
 * every figure on that part is the engine's own text (`error_text`, `caught_text` ...). Values the API sends without a text form (ledger
 * entries, backtest errors) are only rounded for display (lib/format.js).
 *
 * The cards (`Validation`, `Contest`, `Provenance`, `ReportCard`, `Ledger`, `Glossary`,
 * `Downloads`) and `SECTIONS`, `ABOUT`, `METHOD_LEAD` are exported for other screens.
 */
import "../../css/method-page.css";
import { Gap } from "../ui/gap.js";
import { glossaryList } from "../content/glossary.js";
import { stateName } from "../content/states.js";
import { api, API_BASE, baselineContest, contestView, baselineStress, baselineSurges, DATA_BASE, howSure, IS_STATIC } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { downloadCsv, openBrief } from "../lib/exports.js";
import { percent, plain, shortHash, withUnit } from "../lib/format.js";

/**
 * A report-card share as a whole percent, by the report card's own rule (share_text in
 * src/visionhousing/data/report_card.py): a share strictly between 0 and 1 never prints as 0% or
 * 100%; it gets one decimal instead, kept inside the range (1,647 of 1,649 is "99.9%").
 */
export function shareText(v) {
  const x = Number(v);
  if (v === null || v === undefined || !Number.isFinite(x)) return "—";
  const whole = `${Math.round(x * 100)}%`;
  if (!(x > 0 && x < 1) || (whole !== "0%" && whole !== "100%")) return whole;
  const one = `${(x * 100).toFixed(1)}%`;
  return one === "100.0%" ? "99.9%" : one === "0.0%" ? "0.1%" : one;
}
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { scenario } from "../state/store.js";
import { ConfidencePanel } from "../ui/confidence.js";
import { classCounts, classWords, EvidenceLegend, EvidenceMark, ledgerClass } from "../ui/evidence-legend.js";
import { Card, Empty, Status } from "../ui/bits.js";
import { About, HBars, RangeMini } from "../ui/charts.js";
import { GITHUB_HREF } from "../ui/topbar.js";
import { Icon } from "../ui/icons.js";
import { ERROR_COLOURS } from "../ui/map.js";
import { SourceLink, sourceLink, Term } from "../ui/popover.js";
import { AblationCard, ComparisonFold, TakeupCostMatrix } from "../ui/comparisons.js";
import { BaselineCard } from "../ui/baseline-card.js";
import { CountyModelCard } from "../ui/county-model-card.js";
import { TakeupCard } from "../ui/takeup-card.js";
import { methodJump } from "../ui/spine.js";
import { CountyAtlas } from "../ui/county-atlas.js";
import { HOW_SURE_ID, HowSureCard } from "../ui/how-sure.js";

/**
 * The parts of the Methods & GitHub page, in the order of answer 4, "How sure"
 * (PRODUCT_SPINE.md §3): evidence grade → back-test → what is judgement → what would flip it →
 * second opinions, then the sources and files. `group` is the step each part belongs to.
 * Each card shows a short heading (`label`) and one plain line (`line`); at most three short
 * bullets (`points`) open first in the card's closed "Details" fold, then the full part (tables,
 * long text, source lists) sits behind its closed "Details" fold. Words only here: every number
 * on the page is the engine's own, inside the parts.
 */
export const SECTIONS = [
  { id: "confidence", group: "Evidence grade", label: "Evidence grade", line: "How much evidence backs each number: the grade beside every headline links here.",
    points: ["Each county's evidence coverage: Good, Partial or Thin.", "How much outside evidence backs each reform.", "How well the baseline did in the back-test."] },
  { id: "validation", group: "Back-test", label: "Back-test", line: "Each baseline rule is scored on past years it did not see.",
    points: ["A rule fixed in advance picks it: first by how often its ranges caught the real total, then by its miss.", "Real past permits are the answer key.", "Past reforms are not replayed yet."] },
  { id: "contest", group: "Back-test", label: "Baseline rule contest", line: "Simple rules compete on the same past years; a rule fixed in advance picks the winner.",
    points: ["Ranges for slump-only and boom-only years.", "Notes any surge year."] },
  { id: "place-errors", group: "Back-test", label: "Error by place", line: "Where the baseline ran high or low, by kind of county.",
    points: ["The same back-test, split by place.", "Small groups are marked, not hidden.", "A county error map."] },
  { id: "baseline-card", group: "Back-test", label: "Baseline card", line: "How the baseline (current law, no change) is built for this state, step by step.",
    points: ["Starts from the permit record.", "Each step shows its formula and source.", "Checked against the state's own total."] },
  { id: "ledger", group: "What is judgement", label: "Assumption Ledger", line: "Every assumption with its low, central and high value.",
    points: ["Each has a source and a reason."] },
  { id: "takeup", group: "What is judgement", label: "Take-up beside the record", line: "The ADU take-up the model assumes, beside what places really permitted.",
    points: ["Fitted on places with a known ADU record.", "Shows where the assumption sits in that record."] },
  { id: "report-card", group: "What is judgement", label: "Data report card", line: "What is measured, used or assumed, input by input.",
    points: ["Data tier, edition and coverage of each input."] },
  { id: "stress-tests", group: "What would flip it", label: "Sparse-data test", line: "The method rerun with less data, and ADU take-up against building cost.",
    points: ["Shows how much the answer leans on local data.", "Worked out when opened: the first time can take about a minute."] },
  { id: "county-model", group: "Second opinions", label: "County model check", line: "A separate national county model checks the baseline from outside.",
    points: ["It never feeds the estimate.", "Its rules were fixed before scoring.", "Both ranges side by side."] },
  { id: "provenance", group: "Sources and files", label: "Sources", line: "Where every dataset comes from.",
    points: ["Version, date read and licence.", "How each was cleaned, and its limits."] },
  { id: "glossary", group: "Sources and files", label: "Glossary", line: "Plain words for every technical term." },
  { id: "downloads", group: "Sources and files", label: "Downloads", line: "The results table, the brief and the raw files.",
    points: ["Each file is stamped with the code, data and assumption fingerprints."] },
];

/**
 * What we do, in four short parts for an everyday reader (the top of the page). Words only,
 * summarised from the repository's documents; `doc` is the one document that holds the detail
 * (path in the repository, opened on GitHub in a new tab). Keep each part to a few short
 * bullets, one idea per line, and no numbers (the engine's numbers are in the full detail).
 */
export const ABOUT = [
  {
    id: "data",
    title: "Data we use",
    icon: "layers",
    points: [
      "Only public data, almost all downloaded by script from the publisher.",
      "Building permits for every county and year, from the U.S. Census Bureau. These are what we count.",
      "Homes, rents, home values and incomes by neighbourhood, from the Census Bureau's survey.",
      "Maps, home prices, mortgage rates, rent levels, transit stops and walking streets.",
      "State laws and town zoning rules, read by a person and cited.",
    ],
    doc: { label: "Every dataset, its publisher and licence", path: "DATA_PROVENANCE.md" },
  },
  {
    id: "methods",
    title: "Methods",
    icon: "funnel",
    points: [
      "We count new homes approved by building permits from 2027 to 2031.",
      "First, the baseline: the homes current law would bring.",
      "Then the homes each reform would add, place by place.",
      "With several reforms on, no home is counted twice.",
      "Thousands of runs with different reasonable inputs give a low, middle and high value.",
    ],
    doc: { label: "Model and Assumptions Overview", path: "docs/MODEL_AND_ASSUMPTIONS.md" },
  },
  {
    id: "baseline",
    title: "Baseline",
    icon: "chart",
    points: [
      "What would be permitted under current law, with no reform.",
      "Each county's recent permits are carried forward with a simple rule.",
      "Seven simple rules were tested on past years they had not seen.",
      "The rule for picking the winner was set before scoring; later changes are on record.",
      "Its range comes from how far the rule missed in the past.",
      "In those tests the ranges caught the real total less often than hoped. We say so.",
    ],
    doc: { label: "How the baseline is built", path: "docs/TECHNICAL_APPENDIX.md#b-the-baseline-in-full" },
  },
  {
    id: "model",
    title: "Model and techniques",
    icon: "code",
    points: [
      "New permission: lots where a reform makes a home legal, then the share that fit and pay off.",
      "Lower cost: when fees or rules cost less, some homes start to pay off.",
      "How many owners act is the biggest unknown, so its range is wide on purpose.",
      "Every value the data cannot give sits in one public list, with a low, middle and high value.",
      "Monte Carlo (many random draws) turns those ranges into a likely range.",
      "Plain rules in open code: nothing is trained as you use it, and no AI makes a number.",
    ],
    doc: { label: "Technical appendix", path: "docs/TECHNICAL_APPENDIX.md" },
  },
];

/** A document in the public repository, on GitHub. */
const docHref = (path) => `${GITHUB_HREF}/blob/main/${path}`;

/** "Open all details", kept for this browser tab (sessionStorage), like the tool's panel choices. */
const DETAILS_KEY = "visionhousing.method.details";
function detailsKept() {
  try {
    return window.sessionStorage.getItem(DETAILS_KEY) === "1";
  } catch {
    return false;
  }
}
function keepDetails(on) {
  try {
    window.sessionStorage.setItem(DETAILS_KEY, on ? "1" : "0");
  } catch {
    /* storage off: the choice lasts for this page only */
  }
}

/** Scroll to a part's card; its "Details" fold opens so the full part is in view. */
function jump(id) {
  const el = document.getElementById(`mp-${id}`) || document.getElementById(id);
  if (!el) return;
  const fold = el.querySelector(":scope > details.mp-more");
  if (fold) fold.open = true;
  const inner = document.getElementById(id);
  if (inner && inner.tagName === "DETAILS") inner.open = true;
  const h = el.querySelector("h2");
  h?.setAttribute("tabindex", "-1");
  h?.focus({ preventScroll: true });
  // After the opened card has taken its full-row place in the grid. An instant jump: the
  // opened part grows while it draws, which would cut a smooth scroll short.
  requestAnimationFrame(() => el.scrollIntoView({ block: "start", behavior: "instant" }));
}

export function ReportCard({ state }) {
  const card = useJson(`report-card:${state}`, () => api.reportCard(state));
  const c = card.data;
  return html`<${Card} id="report-card" title="Data report card"
      sub=${html`What is measured, used and assumed, by <${Term} id="tier">data tier<//>.`}>
    <${Status} state=${card} what="the report card" />
    ${c &&
    html`<p class="card-sub">${Object.entries(c.counts).map(([k, v]) => `${v} ${k}`).join(" · ")}${c.pack_hash ? ` · pack ${shortHash(c.pack_hash)}` : ""}</p>
    <div class="table-wrap">
      <table class="table report-table" data-testid="report-table">
        <caption class="visually-hidden">Model inputs and their data status</caption>
        <thead><tr><th scope="col">Input</th><th scope="col">Status</th><th scope="col">Tier</th>
          <th scope="col">Edition</th><th scope="col" class="num">Coverage</th><th scope="col">Limits</th></tr></thead>
        <tbody>
          ${c.inputs.map((i) => {
            const limits = `${(i.limits || []).join(" ")}${i.assumed_by?.length ? ` Assumed by ${i.assumed_by.join(", ")}.` : ""}`.trim();
            return html`<tr>
              <th scope="row">${i.label}</th>
              <td class="rc-status"><span class=${`tag tag-${i.status}`}>${i.status}</span></td>
              <td data-label="Tier">${i.tier ?? "—"}</td>
              <td data-label="Edition">${i.vintage || "—"}</td>
              <td data-label="Coverage">${shareText(i.coverage)}</td>
              <td class="rc-limits">${limits}</td>
            </tr>`;
          })}
        </tbody>
      </table>
    </div>`}
  <//>`;
}

export function Provenance({ state }) {
  const prov = useJson(`provenance:${state}`, () => api.provenance(state));
  const rows = prov.data?.sources || [];
  return html`<${Card} id="provenance" title="Sources" sub="Source, version, access date, licence, cleaning and limits.">
    <${Status} state=${prov} what="the sources" />
    ${prov.data?.pack && html`<p class="card-sub">Data pack ${shortHash(prov.data.pack.pack_hash)} · code ${prov.data.pack.code_version || "—"}</p>`}
    ${rows.length > 0 &&
    html`<div class="table-wrap table-tall">
      <table class="table table-wrapcells">
        <caption class="visually-hidden">Where every dataset comes from</caption>
        <thead><tr><th scope="col">Source</th><th scope="col">Version</th><th scope="col">Read on</th>
          <th scope="col">Licence</th><th scope="col">Cleaning</th><th scope="col">Limits</th></tr></thead>
        <tbody>
          ${rows.map(
            (r) => html`<tr>
              <th scope="row">${r.source}<code class="param-id">${r.id}</code></th>
              <td>${r.version}</td><td>${r.access_date}</td>
              <td>${r.licence}${r.terms && html`<br /><${SourceLink} url=${r.terms}>Publisher's terms<//>`}</td>
              <td>${r.cleaning}</td><td>${r.limits}</td>
            </tr>`,
          )}
        </tbody>
      </table>
    </div>`}
  <//>`;
}

/**
 * The Assumption Ledger card. `query` / `onQuery` (optional) let the search box live elsewhere
 * (the Method screen puts it in the left panel, with the other controls); without them the
 * card has its own box (the home page).
 */
export function Ledger({ state, query: given = null }) {
  const [own, setQuery] = useState("");
  const query = given ?? own;
  const [q, setQ] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setQ(query.trim()), 250);
    return () => clearTimeout(t);
  }, [query]);
  const led = useJson(`ledger:${state}:${q}`, () => api.ledger({ q, state }));
  // The whole state ledger (the same request when nothing is searched): its class counts.
  const whole = useJson(`ledger:${state}:`, () => api.ledger({ q: "", state }));
  const all = whole.data?.parameters || [];
  const counts = classCounts(all);
  const words = classWords(all);
  const cls = counts ? ledgerClass.value : "";
  const found = led.data?.parameters || [];
  const rows = cls ? found.filter((p) => p.evidence_class === cls) : found;
  return html`<${Card} id="ledger" title="Assumption Ledger"
      sub="Every assumption, with its low, central and high value, source and reason.">
    ${given === null && html`<${SearchBox} label="Search the ledger" value=${query} max=${100} onInput=${setQuery} />`}
    ${counts &&
    html`<div class="ev-ledger-head" data-testid="ledger-classes">
      <p class="ev-legend-line">What each assumption rests on in ${stateName(state)} (press one to filter)</p>
      <${EvidenceLegend} words=${words} counts=${counts} active=${cls} onPick=${(c) => (ledgerClass.value = c)} testid="ledger-legend" />
    </div>`}
    ${led.data && html`<p class="card-sub" role="status">${cls ? rows.length : led.data.count} of ${led.data.total} assumptions${cls ? ` · ${words[cls].label}` : ""} · ledger ${shortHash(led.data.hash)}</p>`}
    <${Status} state=${led} what="the ledger" />
    ${led.data && rows.length === 0 && html`<${Empty} kind="not_applicable">No assumption matches${q ? ` "${q}"` : ""}${cls ? ` in ${words[cls].label}` : ""}.<//>`}
    ${rows.length > 0 &&
    html`<div class="table-wrap table-tall">
      <table class="table table-wrapcells">
        <caption class="visually-hidden">Assumption Ledger entries</caption>
        <thead><tr><th scope="col">Assumption</th><th scope="col" class="num">Low</th><th scope="col" class="num">Central</th>
          <th scope="col" class="num">High</th>${counts && html`<th scope="col">Evidence</th>`}<th scope="col">Status</th><th scope="col">Source and reason</th></tr></thead>
        <tbody>
          ${rows.slice(0, 200).map(
            (p) => html`<tr>
              <th scope="row">${p.label}<code class="param-id">${p.id}</code></th>
              <td class="num">${withUnit(p.low, p.unit)}</td>
              <td class="num">${withUnit(p.central, p.unit)}</td>
              <td class="num">${withUnit(p.high, p.unit)}</td>
              ${counts && html`<td data-class=${p.evidence_class || ""} data-testid="ledger-class"><span class="ev-cell" title=${p.evidence_words?.meaning || undefined}>
                <${EvidenceMark} cls=${p.evidence_class} />${p.evidence_words?.label || ""}</span></td>`}
              <td><span class="tag">${p.status}</span></td>
              <td>${(p.source || []).map((s, i) => [i > 0 ? "; " : "", sourceLink(s.url, s.citation)])}${p.rationale ? ` ${p.rationale}` : ""}</td>
            </tr>`,
          )}
        </tbody>
      </table>
    </div>`}
    ${rows.length > 200 && html`<p class="card-sub">Showing the first 200. Search to narrow the list.</p>`}
  <//>`;
}

const VALIDATION_COLS = [
  ["rule", (v) => v],
  ["complexity", (v) => plain(v)],
  ["cases", (v) => plain(v)],
  ["mape", (v) => percent(v)],
  ["median_abs_log_ratio", (v) => plain(v)],
  ["coverage_80", (v) => percent(v)],
  ["coverage_cases", (v) => plain(v)],
];

export function Validation({ state }) {
  const val = useJson(`validation:${state}`, () => api.validation(state));
  const v = val.data;
  return html`<${Card} id="validation" title="Validation"
      sub="The baseline backtest: each simple projection rule is scored on past years it did not see.">
    <${Status} state=${val} what="the validation" />
    ${v &&
    html`<p class="card-sub">The baseline uses the rule <strong>${contestView(v)?.usedName || v.chosen_rule}</strong> (<code>${v.chosen_rule}</code>), chosen by the lowest ${v.columns[v.metric]}.
      ${v.synthetic ? " Testland is synthetic: these scores describe no real place." : ""}</p>
    <div class="table-wrap">
      <table class="table">
        <caption class="visually-hidden">Baseline backtest by projection rule</caption>
        <thead><tr>${VALIDATION_COLS.map(([k]) => html`<th scope="col" class=${k === "rule" ? "" : "num"} title=${v.columns[k]}>${v.columns[k]}</th>`)}</tr></thead>
        <tbody>
          ${v.rows.map(
            (r) => html`<tr class=${r.chosen ? "is-picked" : ""}>
              ${VALIDATION_COLS.map(([k, f], i) =>
                i === 0
                  ? html`<th scope="row">${contestView(v)?.rules.find((x) => x.rule === r.rule)?.name || f(r[k])}${r.chosen ? " (used)" : ""}<code class="param-id">${r.rule}</code></th>`
                  : html`<td class="num">${f(r[k])}</td>`,
              )}
            </tr>`,
          )}
        </tbody>
      </table>
    </div>
    <p class="card-sub">Hindcasts of past reforms are not in the engine yet; the evidence cards on each Reform page show what happened where similar rules were tried.</p>`}
  <//>`;
}

/**
 * The baseline rule contest: every rule's error, coverage and range width on the same cases,
 * the pre-stated choosing rule and the winner; then the stress ranges (slump and boom
 * origins only) and the surge-year note. The validation reply carries no text form for these
 * scores, so they are only rounded for display (lib/format.js).
 */
/** A rule's typical miss: the server's text when it sent one, else the raw share rounded. */
function missText(validation, r) {
  return contestView(validation)?.rules.find((x) => x.rule === r.rule)?.text || percent(r.abs_pct);
}

export function Contest({ state }) {
  const val = useJson(`validation:${state}`, () => api.validation(state));
  const c = baselineContest(val.data);
  const stress = baselineStress(val.data);
  const surge = baselineSurges(val.data);
  if (val.data && !c) return null;
  const vals = stress.flatMap((x) => [x.state?.p10, x.state?.p90]).filter(Number.isFinite);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(0, ...vals);
  return html`<${Card} id="contest" title="Baseline rule contest"
      sub="Each simple rule projected past years it did not see; the rule fixed in advance picks the winner.">
    <${Status} state=${val} what="the rule contest" />
    ${c &&
    html`<p class="decision-sentence" data-testid="contest-winner">Winner: <strong>${c.winnerName}</strong> (${c.winnerReason}).</p>
    <div class="table-wrap">
      <table class="table contest-table" data-testid="contest-table">
        <caption class="visually-hidden">Baseline rules by error, coverage and range width</caption>
        <thead><tr>
          <th scope="col">Rule</th>
          <th scope="col" class="num" title=${c.columns.median_abs_log_ratio}>Miss</th>
          <th scope="col" class="num" title=${c.columns.median_signed_log_error}>Error</th>
          <th scope="col" class="num" title=${c.columns.coverage_80}>Caught</th>
          <th scope="col" class="num" title=${c.columns.range_width}>Width</th>
        </tr></thead>
        <tbody>
          ${c.rules.map(
            (r) => html`<tr class=${r.chosen ? "is-picked" : ""} data-rule=${r.rule}>
              <th scope="row" title=${r.describe}>${r.name}${r.chosen ? html` <span class="tag">winner</span>` : ""}${r.eligible ? "" : html` <span class="tag" title=${c.columns.eligible}>out of band</span>`}</th>
              <td class="num">${missText(val.data, r)}</td>
              <td class="num">${percent(r.typical_pct)}</td>
              <td class="num">${percent(r.coverage_80)}</td>
              <td class="num">${plain(r.range_width)}</td>
            </tr>`,
          )}
        </tbody>
      </table>
    </div>
    <${About} label="The choosing rule (fixed before scoring)">
      <p>${c.choosingRule}</p>
      <p>Miss: ${c.columns.median_abs_log_ratio}. Error: ${c.columns.median_signed_log_error}. Caught: ${c.columns.coverage_80}. Width: ${c.columns.range_width}.</p>
      <ul class="findings">${c.findings.map((f) => html`<li>${f}</li>`)}</ul>
    <//>`}
    ${stress.length > 0 &&
    html`<h3 class="card-h3">Stress ranges</h3>
    <ul class="stress-list" data-testid="stress">
      ${stress.map(
        (x) => html`<li class="stress-row">
          <span class="stress-kind">${x.kind === "slump" ? "Slump years only" : x.kind === "boom" ? "Boom years only" : x.kind}</span>
          <${RangeMini} n=${x.state} lo=${lo} hi=${hi} label=${x.kind} />
          <span class="decision-hint">${x.sentence}</span>
        </li>`,
      )}
    </ul>`}
    ${surge &&
    html`<h3 class="card-h3">Surge years</h3>
    <div data-testid="surge">
      ${surge.sentences?.length
        ? html`<ul class="findings">${surge.sentences.map((t) => html`<li>${t}</li>`)}</ul>`
        : html`<p class="decision-hint">No surge year (more than ${plain(surge.factor)} times the usual) falls in the baseline window.</p>`}
      ${(surge.named || []).map(
        (n) => html`<p class="decision-hint">${n.name}: typically ${percent(Math.abs(n.all?.typical_pct ?? NaN))} ${(n.all?.typical_pct ?? 0) > 0 ? "high" : "low"}
          over ${plain(n.all?.cases)} cases; ${n.with_surge?.cases ? `${plain(n.with_surge.cases)} cases include a surge year` : "none includes a surge year"}.</p>`,
      )}
    </div>`}
  <//>`;
}

function PlaceTable({ bp }) {
  return html`<div class="table-wrap">
    <table class="table table-wrapcells">
      <caption class="visually-hidden">Baseline back-test error and range coverage by kind of place</caption>
      <thead><tr>
        <th scope="col">Grouping</th><th scope="col">Group</th>
        <th scope="col" class="num">Counties</th><th scope="col" class="num">Cases</th>
        <th scope="col" class="num" title=${bp.measure.typical_pct}>Typical error (median)</th>
        <th scope="col" class="num" title=${bp.measure.median_abs}>Typical miss (either way)</th>
        <th scope="col" class="num" title=${bp.measure.coverage}>Range caught the real total</th>
      </tr></thead>
      <tbody>
        ${bp.groups.map(
          (g) => html`<tr class=${g.small ? "is-small-group" : ""}>
            <td>${g.title}</td>
            <th scope="row">${g.group}${g.small ? html` <span class="tag" title="Few counties or cases: a few places, not a pattern">few cases</span>` : ""}</th>
            <td class="num">${plain(g.counties)}</td>
            <td class="num">${plain(g.cases, 6)}</td>
            <td class="num">${g.error_text}</td>
            <td class="num">${g.abs_text}</td>
            <td class="num">${g.caught_text}</td>
          </tr>`,
        )}
      </tbody>
    </table>
  </div>`;
}

function ErrorMap({ bp }) {
  const [showTable, setShowTable] = useState(false);
  return html`<div class="error-map">
    <h3 class="card-h3">County error map</h3>
    <p class="card-sub">Each county's median error over its back-test cases (rule <strong>${bp.rule}</strong>), in
      the table below. Red: the baseline projected more than was permitted. Blue: less.</p>
    <ol class="key-ramp key-ramp-5" aria-label="Legend">
      ${bp.map_classes.map(
        (c) => html`<li class="key-step"><span class="key-swatch" style=${`background: var(${ERROR_COLOURS[c.id]})`}></span>
          <span class="key-label">${c.label}</span></li>`,
      )}
    </ol>
    <ul class="key-grey"><li><${Gap} kind="unknown" testid="key-gap">no back-test case<//></li></ul>
    <button type="button" class="btn btn-quiet btn-xs" aria-expanded=${showTable ? "true" : "false"}
      aria-controls="error-map-table" onClick=${() => setShowTable(!showTable)}>
      ${showTable ? "Hide the county error table" : "Show the county error table"}</button>
    <div id="error-map-table" class="table-wrap table-tall" hidden=${!showTable}>
      <table class="table">
        <caption class="visually-hidden">Baseline back-test error by county (the map's values)</caption>
        <thead><tr><th scope="col">County</th><th scope="col" class="num">Cases</th>
          <th scope="col" class="num">Typical error (median)</th><th scope="col" class="num">Typical miss</th>
          <th scope="col" class="num">Range caught the real total</th><th scope="col">Map class</th></tr></thead>
        <tbody>
          ${bp.counties.map(
            (c) => html`<tr>
              <th scope="row">${c.name}</th>
              <td class="num">${plain(c.cases, 6)}</td>
              <td class="num">${c.error_text}</td>
              <td class="num">${c.abs_text}</td>
              <td class="num">${c.caught_text}</td>
              <td><span class="key-swatch" style=${`background: var(${ERROR_COLOURS[c.cls]})`}></span>
                ${bp.map_classes.find((k) => k.id === c.cls)?.label || "no back-test case"}</td>
            </tr>`,
          )}
        </tbody>
      </table>
    </div>
  </div>`;
}

function PlaceErrors({ state }) {
  const val = useJson(`validation:${state}`, () => api.validation(state));
  const bp = val.data?.by_place;
  const missing = (bp?.dimensions || []).filter((d) => !d.available);
  return html`<${Card} id="place-errors" title="Error by kind of place"
      sub="Where the baseline has been right or wrong: the same back-test, split by kind of county.">
    <${Status} state=${val} what="the back-test by place" />
    ${val.data && !bp && html`<${Empty} kind="not_applicable">No back-test by place for this state.<//>`}
    ${bp &&
    html`${val.data.synthetic && html`<p class="card-sub">Testland is synthetic: these errors describe no real place.</p>`}
    <ul class="findings">${bp.findings.map((f) => html`<li>${f}</li>`)}</ul>
    <${About} label="How to read this table"><p>Typical error: the median of log(projected / actual), shown as a percent; "high" means the
      baseline projected more than was permitted. Typical miss: the same, either way. A range is built only from
      other counties' past errors, so "caught" is an out-of-sample check of the likely range.
      Groups marked "few cases" are shown, not hidden: read them as a few places, not a pattern.</p><//>
    <${PlaceTable} bp=${bp} />
    ${missing.length > 0 &&
    html`<p class="card-sub">Not available for this state: ${missing.map((d) => `${d.title} (${d.reason})`).join("; ")}.</p>`}
    <${ErrorMap} bp=${bp} />`}
  <//>`;
}

export function Downloads({ state }) {
  const sc = scenario.value;
  const base = IS_STATIC ? DATA_BASE : API_BASE;
  const files = IS_STATIC
    ? [
        ["Assumption Ledger (JSON)", `${base}/${state}/ledger.json`],
        ["Sources (JSON)", `${base}/${state}/provenance.json`],
        ["Data report card (JSON)", `${base}/${state}/report-card.json`],
        ["Backtest (JSON)", `${base}/${state}/validation.json`],
      ]
    : [
        ["Assumption Ledger (JSON)", `${base}/ledger?state=${state}`],
        ["Sources (JSON)", `${base}/provenance?state=${state}`],
        ["Data report card (JSON)", `${base}/report-card?state=${state}`],
        ["Backtest (JSON)", `${base}/validation?state=${state}`],
      ];
  return html`<${Card} id="downloads" title="Downloads"
      sub="Each run file is stamped with the code version, data and assumption fingerprints.">
    <div class="download-row">
      <button type="button" class="btn btn-primary" onClick=${() => downloadCsv(sc)}>
        <${Icon} name="download" /><span>Results table (CSV)</span></button>
      <button type="button" class="btn btn-quiet" onClick=${() => openBrief(sc)}>
        <${Icon} name="page" /><span>Brief (HTML)</span></button>
    </div>
    <p class="card-sub">Both are made from the current scenario: ${sc.reforms.length ? sc.reforms.join(", ") : "the baseline"}.</p>
    <ul class="download-list">
      ${files.map(([label, href]) => html`<li><a href=${href} download="">${label}</a></li>`)}
    </ul>
  <//>`;
}

/** The one-line lead of the Methods & GitHub page, under its title. */
export const METHOD_LEAD =
  "Every number comes from public data and open code. Estimates, not a forecast.";

/**
 * The button to the project's public code on GitHub (new tab), the slide deck and the two
 * written documents (the PDFs the repository holds, copied beside the built pages) and one
 * quiet line. The top bar's
 * "Methods & GitHub" link opens this page, so the method and the code sit together.
 */
function GitHubButton() {
  return html`<div class="mp-gh" data-testid="code-card">
    <a class="btn btn-primary mp-gh-btn" href=${GITHUB_HREF} target="_blank" rel="noopener noreferrer" data-testid="github-button">
      <${Icon} name="code" size=${16} /><span>View the code on GitHub</span><span class="visually-hidden"> (opens in a new tab)</span>
    </a>
    <a class="btn mp-deck-btn" href="/VisionHousing_deck.pdf" target="_blank" rel="noopener noreferrer" data-testid="deck-button">
      <${Icon} name="slides" size=${16} /><span>Slide deck (PDF)</span><span class="visually-hidden"> (opens in a new tab)</span>
    </a>
    <a class="btn mp-deck-btn" href="/VisionHousing_Model_and_Assumptions_Overview.pdf" target="_blank" rel="noopener noreferrer" data-testid="overview-button">
      <${Icon} name="page" size=${16} /><span>Model and Assumptions (PDF)</span><span class="visually-hidden"> (opens in a new tab)</span>
    </a>
    <a class="btn mp-deck-btn" href="/VisionHousing_Policy_Scenario_Comparison.pdf" target="_blank" rel="noopener noreferrer" data-testid="comparison-button">
      <${Icon} name="page" size=${16} /><span>Scenario Comparison (PDF)</span><span class="visually-hidden"> (opens in a new tab)</span>
    </a>
    <p class="mp-gh-note">The code, the tests and every document are public.</p>
  </div>`;
}

/** The four short parts at the top (`ABOUT`), each with one link to its full document. */
function WhatWeDo() {
  return html`<div class="mp-about" data-testid="mp-about">
    ${ABOUT.map(
      (a) => html`<section class="mp-about-card" key=${a.id} id=${`about-${a.id}`} aria-labelledby=${`about-${a.id}-h`} data-about=${a.id}>
        <h2 class="mp-about-h" id=${`about-${a.id}-h`}><span class="mp-about-icon" aria-hidden="true"><${Icon} name=${a.icon} size=${18} /></span>${a.title}</h2>
        <ul class="mp-about-points">${a.points.map((t) => html`<li>${t}</li>`)}</ul>
        <a class="mp-about-doc" href=${docHref(a.doc.path)} target="_blank" rel="noopener noreferrer" data-testid="mp-doc">
          <span>${a.doc.label}</span><span class="visually-hidden"> (opens in a new tab)</span><${Icon} name="chevronRight" size=${14} />
        </a>
      </section>`,
    )}
  </div>`;
}

/**
 * Draws its children only once the "Details" fold around it is open, and keeps them drawn
 * after: the county atlas asks for its map and its reply only when someone opens its part.
 */
function WhenOpen({ children }) {
  const ref = useRef(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const fold = ref.current?.closest("details");
    if (!fold || fold.open) {
      setOpen(true);
      return undefined;
    }
    const on = () => fold.open && setOpen(true);
    fold.addEventListener("toggle", on);
    return () => fold.removeEventListener("toggle", on);
  }, []);
  return html`<div class="mp-atlas" ref=${ref}>${open ? children : null}</div>`;
}

/** A search box with its visually hidden label (the ledger's and the glossary's). */
function SearchBox({ label, value, max, onInput }) {
  return html`<label class="field field-search">
    <span class="visually-hidden">${label}</span>
    <${Icon} name="search" />
    <input class="input" type="search" placeholder=${label} value=${value}
      onInput=${(e) => onInput(e.currentTarget.value.slice(0, max))} />
  </label>`;
}

/** The glossary card: plain words for every technical term, with a filter. */
export function Glossary({ query: given = null } = {}) {
  const [own, setQuery] = useState("");
  const query = given ?? own;
  const terms = glossaryList().filter(
    (t) => !query || `${t.term} ${t.text}`.toLowerCase().includes(query.toLowerCase()),
  );
  return html`<${Card} id="glossary" title="Glossary" sub="Plain words for every technical term.">
    ${given === null && html`<${SearchBox} label="Filter the glossary" value=${query} max=${60} onInput=${setQuery} />`}
    ${terms.length === 0
      ? html`<${Empty} kind="not_applicable">No term matches "${query}".<//>`
      : html`<dl class="glossary">
          ${terms.map((t) => html`<div class="glossary-row"><dt>${t.term}</dt><dd>${t.text}</dd></div>`)}
        </dl>`}
  <//>`;
}

/**
 * One part of the page as a card: short heading and one plain line; its few bullets (at most
 * three) and the full part sit behind a "Details" fold (closed unless the reader opened all details). An open
 * card spans the whole row, so its tables keep their width.
 */
function Part({ sec, open, children }) {
  return html`<section class="mp-card" id=${`mp-${sec.id}`} aria-labelledby=${`mp-${sec.id}-h`} data-part=${sec.id}>
    ${sec.group && html`<p class="mp-group" data-testid=${`mp-group-${sec.id}`}>${sec.group}</p>`}
    <h2 class="mp-h2" id=${`mp-${sec.id}-h`}>${sec.label}</h2>
    <p class="mp-line">${sec.line}</p>
    <details class="mp-more" open=${open} data-testid=${`mp-more-${sec.id}`}>
      <summary class="mp-more-head">Details</summary>
      <div class="mp-more-body">
        ${sec.points?.length > 0 && html`<ul class="mp-points">${sec.points.slice(0, 3).map((t) => html`<li>${t}</li>`)}</ul>`}
        ${children}</div>
    </details>
  </section>`;
}

/**
 * The Methods & GitHub page (#/method): a plain scrolling page, no map and no panels, edge to
 * edge with the tool's side gutter. On top: the title, one line, the GitHub button and the four
 * short parts (`ABOUT`). Then "The full detail" for the state in view: the contents as a row of
 * pills (with "Open all details") and a grid of cards (3 columns wide, 2 on a tablet, 1 on a
 * phone): how the numbers are made (the baseline rule's back-test miss as one key number; the
 * bars behind "Details"), then one card per part (`SECTIONS`). Each card is a heading, one line
 * and up to three bullets; the full part (tables, long text, source lists) is behind its closed
 * "Details" fold.
 *
 * "How sure" needs two replies (the state's validation and how-sure.json). It and every card
 * after it are drawn once both have answered, in one go, so the card
 * never grows and pushes the page while the reader looks (layout shift). From then on they
 * stay drawn (a state change refreshes them in place). A jump that arrives before that
 * (a grade chip, the right panel's "How sure" link) waits for them.
 */
export function MethodPage() {
  const state = scenario.value.state;
  const val = useJson(`validation:${state}`, () => api.validation(state));
  const hs = useJson("how-sure", howSure);
  const drawn = useRef(false);
  if (!val.loading && !hs.loading) drawn.current = true;
  const ready = drawn.current;
  const [pending, setPending] = useState("");
  const v = val.data;
  const view = contestView(v);
  const [all, setAll] = useState(detailsKept);
  const bars = (view?.rules || []).map((r) => ({
    key: r.rule,
    label: `${r.name}${r.used ? " (used)" : ""}`,
    value: r.value,
    text: r.text || percent(r.value),
  }));
  const usedRow = view?.rules.find((r) => r.used);
  useEffect(() => {
    document.body.classList.add("is-method-page");
    window.scrollTo(0, 0);
    // Arrived from a grade chip: open the Evidence grade part.
    const to = methodJump.peek();
    if (to) {
      methodJump.value = "";
      setPending(to);
    }
    return () => document.body.classList.remove("is-method-page");
  }, []);
  useEffect(() => {
    if (!pending || !ready) return;
    setPending("");
    requestAnimationFrame(() => jump(pending));
  }, [pending, ready]);
  const toggleAll = () => {
    const on = !all;
    keepDetails(on);
    setAll(on);
    document.querySelectorAll(".method-page details.mp-more").forEach((d) => (d.open = on));
  };
  const parts = {
    validation: html`<${Validation} state=${state} />`,
    "baseline-card": html`<${BaselineCard} state=${state} />`,
    "county-model": html`<${CountyModelCard} state=${state} />
      <${WhenOpen}><${CountyAtlas} st=${state} simple=${true} /><//>`,
    takeup: html`<${TakeupCard} state=${state} />`,
    confidence: html`<${ConfidencePanel} state=${state} reform=${scenario.value.reforms.length === 1 ? scenario.value.reforms[0] : ""} />`,
    "stress-tests": html`<${ComparisonFold} id="stress-tests" title="Sparse-data test and ADU sensitivity"
        sub="Tiers 2, 1 and 0; ADU take-up with building cost. The first opening can take about a minute.">
      <${AblationCard} state=${state} h=${3} />
      <${TakeupCostMatrix} state=${state} h=${3} />
    <//>`,
    contest: html`<${Contest} state=${state} />`,
    "place-errors": html`<${PlaceErrors} state=${state} />`,
    provenance: html`<${Provenance} state=${state} />`,
    "report-card": html`<${ReportCard} state=${state} />`,
    ledger: html`<${Ledger} state=${state} />`,
    glossary: html`<${Glossary} />`,
    downloads: html`<${Downloads} state=${state} />`,
  };
  return html`<main id="main" class="screen method-page" tabindex="-1" data-testid="method-page">
    <header class="mp-head">
      <h1 class="mp-title">Methods & GitHub</h1>
      <p class="mp-lede">${METHOD_LEAD}</p>
      <${GitHubButton} />
    </header>
    <${WhatWeDo} />
    <section class="mp-detail" aria-labelledby="mp-detail-title">
      <div class="mp-detail-head">
        <h2 class="mp-detail-title" id="mp-detail-title">The full detail</h2>
        <p class="mp-detail-line">${stateName(state)}: the tests, tables and files behind every number.</p>
      </div>
      <nav class="mp-toc" aria-label="On this page">
        <ul>
          <li><button type="button" class="toc-link" onClick=${() => jump("method-brief")}>How the numbers are made</button></li>
          <li><button type="button" class="toc-link" onClick=${() => jump(HOW_SURE_ID)}>How sure</button></li>
          ${SECTIONS.map((sec) => html`<li key=${sec.id}><button type="button" class="toc-link" onClick=${() => jump(sec.id)}>${sec.label}</button></li>`)}
          <li><button type="button" class="toc-link toc-all" aria-pressed=${all ? "true" : "false"} data-testid="mp-open-all"
            onClick=${toggleAll}>${all ? "Close all details" : "Open all details"}</button></li>
        </ul>
      </nav>
      <div class="mp-grid">
        <section class="mp-card mp-brief" id="method-brief" aria-labelledby="method-brief-title">
          <h2 class="mp-h2" id="method-brief-title">How the numbers are made</h2>
          <p class="mp-line">One engine run makes every number; the baseline rule is picked by how often its back-test ranges caught the real total.</p>
          <${Status} state=${val} what="the back-test" />
          ${usedRow &&
          html`<div class="lead" data-testid="method-lead"><p class="lead-label">Baseline rule (${view.usedName}): ${view.measure.toLowerCase()} in the back-test</p>
            <p class="lead-number">${usedRow.text || percent(usedRow.value)}</p></div>`}
          ${(bars.length > 1 || view?.note) &&
          html`<details class="mp-more" open=${all} data-testid="mp-more-method-brief">
            <summary class="mp-more-head">Details</summary>
            <div class="mp-more-body">
              ${bars.length > 1 &&
              html`<${HBars} title=${`Each projection rule's ${view.measure.toLowerCase()} in the back-test (lower is better)`} items=${bars}
                note=${`${view.measure}: ${view.measureHelp}. The same measure as "Miss" in the rule contest.`} />`}
              ${view?.note && html`<p class="decision-hint" data-testid="method-rule-note">${view.note}</p>`}
            </div>
          </details>`}
        </section>
        ${ready && html`<${HowSureCard} validation=${val} file=${hs} onJump=${jump} />`}
        ${ready && SECTIONS.map((sec) => html`<${Part} key=${sec.id} sec=${sec} open=${all}>${parts[sec.id]}<//>`)}
      </div>
    </section>
  </main>`;
}
