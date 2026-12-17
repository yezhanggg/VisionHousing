/**
 * Short lines for the Answer (and Why) that bring a piece of the exported record up to where the
 * reader looks, one line each, with the detail one link away. Plain words; every figure is the
 * export's own text (`shown`, or a count the export states); nothing is worked out here.
 *
 *   `Chances`       in "4 How sure": the chance of at least N homes, one aligned row each (the
 *                   run's readouts, `explanation.readouts.<reform>.chances`: the engine's
 *                   threshold and share); `short` drops "Chance of" under a "Chances" heading
 *   `LawLine`       what the rule in force already allows, statewide: already allowed, allowed
 *                   with a changed condition, newly allowed, unknown (the law-changes reply's
 *                   `statewide` shares), with a tiny map of each county's answer. Where the
 *                   engine applies state law itself (`engine_rule`), the law and its share of
 *                   lots already allowed (the reply's text); where no county has a verified rule
 *                   and no state law applies, it says so plainly.
 *                   Drawn once it comes near the screen (the reply is large)
 *   `DataLine`      "Data in <State>: N inputs used · N assumed · N missing" (the data report
 *                   card's counts) and, where few inputs have state data, a thin-data note;
 *                   `row` draws it as a label and value row ("Inputs", then the counts)
 *   `BacktestLine`  next to the baseline: one short line (how many past cases the state range
 *                   caught, `validation.reliability.state_range`); the back-test's own sentences
 *                   (state, then the county ranges, labelled) behind "How"; `row` draws it as a
 *                   label and value row ("Past cases caught", "9 of 10")
 *   `PlausibilityLine`  is the reform's rate plausible: our likely rate beside the rates seen
 *                   elsewhere as a thin strip; the plausibility card's own sentence behind "Why"
 *   `WhenNear`      draw its children once the box comes near the screen
 */
import { api, plausibilityCard } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { stateName } from "../content/states.js";
import { reformById } from "../content/reforms.js";
import { hrefFor } from "../state/store.js";
import { Icon } from "./icons.js";
import { LAW_REFORMS, lawClassId, useLawChanges } from "./law-changes.js";
import { TinyMap } from "./tiny-map.js";
import { methodJump } from "./spine.js";

/** The shown text of a cited field ("99" for the share), or "". */
function cite(text, refEnd, field) {
  return (text?.cites || []).find((x) => x.ref.endsWith(refEnd) && x.field === field)?.shown || "";
}

/** The chances of one reform (the run's readouts): [{key, at, pct}], the export's own text. */
export function chanceRows(run, k) {
  return (run?.explanation?.readouts?.[k]?.chances || [])
    .map((c) => {
      const name = String(c.ref || "").split(".").pop();
      const at = cite(c.text, c.parameter, "central");
      const pct = cite(c.text, name, "value");
      return at && pct ? { key: c.ref, at, pct } : null;
    })
    .filter(Boolean);
}

/** The chance of at least N homes, for one reform (the run's readouts), one aligned row each. */
export function Chances({ run, k, short = false }) {
  const rows = chanceRows(run, k);
  if (!rows.length) return null;
  return html`<dl class="al-chances" data-testid="pv-chances">
    ${rows.map((r) => html`<div class="al-chance" key=${r.key}>
      <dt>${short ? "At least" : "Chance of at least"} ${r.at} homes</dt>
      <dd>${r.pct}%</dd>
    </div>`)}
  </dl>`;
}

/** Draw `children` once this box comes near the screen (the box keeps its place meanwhile). */
export function WhenNear({ children, margin = "400px" }) {
  const ref = useRef(null);
  const [near, setNear] = useState(typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (near || !ref.current) return undefined;
    const io = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && setNear(true), { rootMargin: `${margin} 0px` });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [near]);
  return html`<div ref=${ref} class="al-near">${near ? children : null}</div>`;
}

/** One line with a lead word and a link at its end. */
function Line({ lead, children, href = "", link = "", onLink = null, testid = "" }) {
  return html`<p class="al-line" data-testid=${testid || undefined}>
    ${lead && html`<strong>${lead}</strong> `}${children}
    ${href && html` <a class="al-link" href=${href} onClick=${onLink}>${link}<${Icon} name="chevronRight" size=${13} /></a>`}
  </p>`;
}

/** The law-changes reply's statewide answer of one reform, in one line. */
function LawLineOn({ state, reform, why }) {
  const law = useLawChanges(state, reform);
  const d = law.data;
  if (!d) return law.loading ? html`<p class="al-line is-wait">Reading the rules in force…</p>` : null;
  const sw = d.statewide || {};
  const share = (id) => sw.classes?.[id]?.share?.shown || "";
  const unknown = sw.unresolved_share;
  const lots = d.denominator?.label || "lots";
  const who = reformById(reform)?.short || reform;
  // A state where the engine applies state law tract by tract (the reply's `engine_rule`): say
  // what the run did, in the reply's own words and figures; town rules are not read there.
  const rule = d.engine_rule;
  if (rule) {
    const sh = rule.already_legal_share?.shown;
    const law = rule.law || "State law";
    return html`<${Line} lead="Current law:" testid="law-line" href=${why} link="Details">
      <span title=${rule.text || undefined}>${law} ${sh?.low && sh?.high
        ? `already allows the benchmark on ${sh.low} to ${sh.high} of the lots in scope`
        : "applies where it reaches"}; town rules are not read.</span><//>`;
  }
  // No verified rule anywhere: say so plainly (the fallback is an assumption, not a reading).
  if (unknown && Number(unknown.value) >= 0.9995 && !d.state_law) {
    return html`<${Line} lead="Current law:" testid="law-line" href=${why} link="Details">
      ${stateName(state)}'s local rules for ${who} are not read yet: every county is unresolved, so the
      model uses its statewide range instead.<//>`;
  }
  const parts = [
    share("already_allowed") && `already allowed on ${share("already_allowed")} of ${lots}`,
    share("changed_condition") && `allowed with a changed condition on ${share("changed_condition")}`,
    share("newly_allowed") && `newly allowed on ${share("newly_allowed")}`,
    unknown?.shown && `unknown on ${unknown.shown}`,
  ].filter(Boolean);
  if (!parts.length) return null;
  // The same answers by county, as a tiny map (the reply's own answer for each county).
  const classes = Object.fromEntries((d.counties || []).map((c) => [c.fips, lawClassId(c.answer)]));
  return html`<div class="al-law">
    <${Line} lead="Current law:" testid="law-line" href=${why} link="Details">${parts.join(" · ")}.<//>
    <${TinyMap} state=${state} classes=${classes} w=${92} testid="tiny-map-law" caption="Darker: newly allowed"
      label=${`Each county by what its rule in force already allows for ${who}: lighter where it is already allowed, darker where the reform newly allows it, grey where unknown`} />
  </div>`;
}

/** What the rule in force already allows for one reform, statewide (drawn when near). */
export function LawLine({ state, reform, why = "" }) {
  if (!LAW_REFORMS.includes(reform)) return null;
  return html`<${WhenNear}><${LawLineOn} state=${state} reform=${reform} why=${why || hrefFor("reform", reform)} /><//>`;
}

/** The data report card's counts for the state, in one line, and a thin-data note. */
export function DataLine({ state, row = false }) {
  const card = useJson(`report-card:${state}`, () => api.reportCard(state));
  const n = card.data?.counts;
  if (!n) return null;
  const thin = Number.isFinite(n.available) && Number.isFinite(n.used) && n.available < n.used;
  if (row) {
    return html`<div class="al-row" data-testid="data-line">
      <span class="al-row-label" title=${`Data in ${stateName(state)}`}>Inputs</span>
      <span class="al-row-value">${n.used} used · ${n.assumed} assumed · ${n.missing} missing
        <a class="al-link" href=${hrefFor("method")} onClick=${() => (methodJump.value = "report-card")}>Details<${Icon} name="chevronRight" size=${13} /></a></span>
      ${thin && html`<span class="al-thin al-row-note" data-testid="thin-data">Thin data: ${n.available} of the ${n.used} inputs have data for this state.</span>`}
    </div>`;
  }
  return html`<${Line} lead=${`Data in ${stateName(state)}:`} testid="data-line" href=${hrefFor("method")} link="Details"
      onLink=${() => (methodJump.value = "report-card")}>
    ${n.used} inputs used · ${n.assumed} assumed · ${n.missing} missing.
    ${thin && html` <span class="al-thin" data-testid="thin-data">Thin data: ${n.available} of the ${n.used} inputs have data for this state.</span>`}<//>`;
}

/**
 * One short line with its detail behind a closed fold: the lead, a few words and "How" (or
 * `link`) as the fold's summary; the longer text (and its links) inside.
 */
function FoldLine({ lead, short, link = "How", testid = "", children }) {
  return html`<details class="al-fold" data-testid=${testid || undefined}>
    <summary class="al-line"><strong>${lead}</strong> ${short} <span class="al-link">${link}<${Icon} name="chevronDown" size=${13} /></span></summary>
    <div class="al-fold-body">${children}</div>
  </details>`;
}

/**
 * The back-test next to the baseline, in one short line: how many past cases the state range
 * caught (`validation.reliability.state_range`; the county ranges' record only when the state's
 * is missing, and then labelled as county). The export's own sentences (state first, then the
 * county ranges, labelled) and the link to the Methods page sit behind "How".
 */
export function BacktestLine({ state, data = undefined, row = false }) {
  // The caller may hand the reply in (it waits for it, so the line never lands late).
  const v = useJson(data === undefined ? `validation:${state}` : "", () => api.validation(state));
  const reply = data === undefined ? v.data : data;
  const st = reply?.reliability?.state_range;
  const co = reply?.reliability?.county_ranges;
  const lead = st?.sentence ? st : co?.sentence ? co : null;
  if (!lead) return null;
  const n = (x) => Number(x).toLocaleString("en-US");
  const has = (r) => Number.isFinite(Number(r?.covered)) && Number(r?.cases) > 0;
  const isCounty = lead === co;
  const short = has(lead) ? `${isCounty ? "county ranges caught" : "state range caught"} ${n(lead.covered)} of ${n(lead.cases)} past cases.` : "";
  const methods = html`<a class="al-link" href=${hrefFor("method")} onClick=${() => (methodJump.value = "validation")}>Methods<${Icon} name="chevronRight" size=${13} /></a>`;
  if (row && has(lead)) {
    return html`<details class="al-fold al-row-fold" data-testid="backtest-line">
      <summary class="al-row"><span class="al-row-label">Past cases caught</span>
        <span class="al-row-value">${isCounty ? "County ranges: " : ""}${n(lead.covered)} of ${n(lead.cases)}
          <span class="al-link">How<${Icon} name="chevronDown" size=${13} /></span></span></summary>
      <div class="al-fold-body">
        <p class="al-line">${isCounty ? "County ranges: " : ""}${lead.sentence}</p>
        ${!isCounty && co?.sentence && html`<p class="al-line" data-testid="backtest-county">County ranges: ${co.sentence}</p>`}
        <p class="al-line">${methods}</p>
      </div>
    </details>`;
  }
  if (!short) {
    return html`<${Line} lead="Checked against the past:" testid="backtest-line" href=${hrefFor("method")} link="How"
        onLink=${() => (methodJump.value = "validation")}>${isCounty ? "County ranges: " : ""}${lead.sentence}<//>`;
  }
  return html`<${FoldLine} lead="Checked against the past:" short=${short} testid="backtest-line">
    <p class="al-line">${isCounty ? "County ranges: " : ""}${lead.sentence}</p>
    ${!isCounty && co?.sentence && html`<p class="al-line" data-testid="backtest-county">County ranges: ${co.sentence}</p>`}
    <p class="al-line">${methods}</p><//>`;
}

/** A value's place on the plausibility axis, 0 to 1 (log when the axis says so); drawing only. */
function along(v, axis) {
  const f = axis?.log ? (x) => Math.log(Math.max(x, 1e-12)) : (x) => x;
  const lo = f(axis.lo);
  const hi = f(axis.hi);
  return Math.min(1, Math.max(0, hi > lo ? (f(v) - lo) / (hi - lo) : 0.5));
}

/**
 * Is the rate plausible? One reform's first plausibility measure (the plausibility card's
 * export): our likely rate beside the rates observed elsewhere as a thin strip (our range in
 * the accent, the observed span in grey, on the card's own axis); the card's sentence (its
 * "Why") sits behind a closed fold. Drawn when it comes near.
 */
function PlausibilityOn({ state, reform }) {
  const card = useJson(`plausibility:${state}:${reform}`, () => plausibilityCard(state, reform));
  const r = card.data?.reforms?.[reform];
  const m = r?.measures?.[0];
  if (!m?.model?.shown || !m.axis) return r?.note ? html`<${Line} lead="Is the rate plausible?" testid="plausibility-line">${r.note}<//>` : null;
  const a = m.axis;
  const pos = (v) => `${(100 * along(v, a)).toFixed(2)}%`;
  const band = m.band;
  return html`<div class="al-plaus" data-testid="plausibility-line">
    <${FoldLine} lead="Is the rate plausible?" short="" link="Why"><p class="al-line">${m.sentence}</p><//>
    <div class="al-strip" role="img" aria-label=${`Our likely rate ${m.model.shown.p10} to ${m.model.shown.p90} ${m.label}; observed elsewhere ${band?.shown ? `${band.shown.low} to ${band.shown.high}` : ""}`}>
      ${band?.shown && html`<span class="al-strip-band" style=${`left: ${pos(band.low)}; width: calc(${pos(band.high)} - ${pos(band.low)})`}></span>`}
      <span class="al-strip-ours" style=${`left: ${pos(m.model.p10)}; width: calc(${pos(m.model.p90)} - ${pos(m.model.p10)})`}></span>
      <span class="al-strip-mid" style=${`left: ${pos(m.model.p50)}`}></span>
    </div>
    <p class="al-strip-key" aria-hidden="true"><span class="is-ours">Ours ${m.model.shown.p10} to ${m.model.shown.p90}</span>
      ${band?.shown && html`<span class="is-band">Elsewhere ${band.shown.low} to ${band.shown.high}</span>`}<span>${m.label}</span></p>
  </div>`;
}

/** The plausibility line of one reform (drawn when it comes near). */
export function PlausibilityLine({ state, reform }) {
  return html`<${WhenNear}><${PlausibilityOn} state=${state} reform=${reform} /><//>`;
}
