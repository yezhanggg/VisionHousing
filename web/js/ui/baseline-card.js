/**
 * Three small pieces that show records the server already wrote, word for word:
 *
 *   `BaselineCard`   what the baseline is built from: the historical years, the permit columns
 *                    (the Building Permits Survey's estimated-units columns), the data release
 *                    and its date, the information cutoff, the projected years and the 2026 gap,
 *                    the 2026 nowcast (diagnostic only), Pennsylvania's window sensitivity
 *                    (disclosed, never subtracted) and the state reconciliation ("matched" only
 *                    when the server found the rule's state total equal to the baseline middle
 *                    value). Rows come from `baseline_card.view` (src/visionhousing/api/
 *                    baseline_view.py); each opens to its formula, source ids and assumption ids.
 *                    `compact` folds it (State screen); the Method screen shows it open.
 *                    A row of kind `warning` (the 2026 nowcast check, when the carried level
 *                    falls outside the nowcast range) carries a "Warning" tag, and the folded
 *                    summary shows the same tag so the warning is seen before opening.
 *   `ScopeNote`      what a reform's headline counts (outcome accounting): the server's scope
 *                    words (`accounting.headline.scope_label`, for ADUs by default "counted by
 *                    the permit survey (detached ADUs)") in one line, with the other scopes'
 *                    ranges behind a closed fold ("Other counts"; `accounting.headline.
 *                    companions`, each read from its own record). Shown
 *                    only for a reform with a headline-scope setting (`accounting.headline.
 *                    setting`, today ADUs); the other reforms' scope words stay in the title text
 *                    and the brief, so five reforms on do not push the results down.
 *   `HearingButton`  opens the two-page hearing brief of the scenario (GET /export/hearing, or
 *                    the exported file); disabled, with the reason in words, when this build
 *                    cannot give it.
 *
 * Nothing here computes a number: every figure is the server's text.
 */
import "../../css/baseline-card.css";
import { baselineCard, hearingBrief } from "../lib/api.js";
import { numberOf, useJson } from "../lib/data.js";
import { html, useEffect, useState } from "../lib/html.js";
import { Empty, Status } from "./bits.js";
import { Icon } from "./icons.js";

const TAGS = {
  warning: "Warning",
  diagnostic: "Diagnostic only",
  sensitivity: "Disclosed sensitivity",
  check: "Check",
};

function Ids({ label, ids }) {
  if (!ids?.length) return null;
  return html`<p class="bc-ids"><span>${label}:</span> ${ids.map((id, i) => html`${i ? ", " : ""}<code>${id}</code>`)}</p>`;
}

function Row({ row }) {
  // A boolean: `sources.length` of 0 would otherwise be rendered as the text "0".
  const more = Boolean(row.formula || row.sources?.length || row.assumption_ids?.length);
  return html`<div class=${`bc-row is-${row.kind}`} data-row=${row.id}>
    <dt class="bc-label">${row.label}
      ${TAGS[row.kind] && html`<span class=${`bc-tag is-${row.kind}`} data-testid=${`bc-tag-${row.kind}`}
        title=${row.kind === "warning" ? row.status || "" : undefined}>${row.kind === "warning" ? TAGS.warning : row.status || TAGS[row.kind]}</span>`}</dt>
    <dd class="bc-text">
      <span data-testid="bc-text">${row.text}</span>
      ${more &&
      html`<details class="bc-more">
        <summary>How it is worked out</summary>
        ${row.formula && html`<p class="bc-formula">${row.formula}</p>`}
        <${Ids} label="Sources" ids=${row.sources} />
        <${Ids} label="Assumptions" ids=${row.assumption_ids} />
      </details>`}
    </dd>
  </div>`;
}

/** The baseline card of a state. */
export function BaselineCard({ state, compact = false, h = 2 }) {
  const reply = useJson(`baseline-card:${state}`, () => baselineCard(state));
  const view = reply.data?.view;
  const recon = view?.rows?.find((r) => r.id === "reconciliation");
  const warned = view?.rows?.some((r) => r.kind === "warning");
  const Heading = `h${h}`;
  const body = html`
    ${(reply.loading || reply.error) && html`<${Status} state=${reply} what="the baseline card" lines=${2} />`}
    ${!reply.loading && !reply.error && !view &&
    html`<${Empty} kind="not_applicable" title="No baseline card for this state">The synthetic test state has no Census permit history, so there is nothing to reconcile.<//>`}
    ${view &&
    html`<dl class="bc-rows">${view.rows.map((r) => html`<${Row} key=${r.id} row=${r} />`)}</dl>
      <p class="bc-source">From <code>${view.source || reply.data.source}</code>; the hearing brief prints the same rows.</p>`}`;
  if (compact) {
    return html`<details class="bc bc-fold" data-testid="baseline-card">
      <summary><span class="bc-sum-title">What the baseline is built from</span>
        ${warned && html`<span class="bc-tag is-warning" data-testid="bc-fold-warning">Warning</span>`}
        ${recon && html`<span class=${`bc-tag is-check is-${recon.status.replace(/\s+/g, "-")}`}>Reconciliation: ${recon.status}</span>`}</summary>
      ${body}
    </details>`;
  }
  return html`<section class="card bc" id="baseline-card" aria-labelledby="baseline-card-title" data-testid="baseline-card">
    <header class="card-head"><div>
      <${Heading} class="card-title" id="baseline-card-title">Baseline card<//>
      <p class="card-sub">What the baseline (current law, no change) is built from, the 2026 gap, and the checks on it. None of the diagnostics changes an estimate.</p>
    </div></header>
    <div class="card-body">${body}</div>
  </section>`;
}

/** What one reform's headline counts, with the other scopes' ranges beside it. */
export function ScopeNote({ run, id }) {
  const acc = run?.reform_results?.[id]?.accounting;
  const head = acc?.headline;
  if (!head?.scope || !head.setting) return null;
  // `scope` is an id since the one-scope change; older exports wrote the words there.
  const words = head.scope_label || head.scope;
  const name = run.reform_results[id].title || id;
  const comps = (head.companions || [])
    .map((c) => ({ c, rec: numberOf(run, `reform_results.${id}.accounting.records.${c.record}`) }))
    .filter((x) => x.rec?.shown);
  const comp = !comps.length && head.is_comparable === false ? numberOf(run, `reform_results.${id}.accounting.records.comparable`) : null;
  // One line (what the headline counts); the other counts' ranges sit behind a closed fold.
  const more = comps.length > 0 || Boolean(comp?.shown);
  const key = html`<span class="scope-key">${name}: headline counts ${words}</span>`;
  if (!more) return html`<p class="scope-note" data-testid="scope-note" data-reform=${id} title=${head.text || ""}>${key}</p>`;
  return html`<details class="scope-note is-fold" data-testid="scope-note" data-reform=${id} title=${head.text || ""}>
    <summary>${key} <span class="scope-more">Other counts</span></summary>
    <div class="scope-comps">
      ${comps.map(({ c, rec }) => html`<span class="scope-comp" data-scope=${c.scope}>${c.label}: <strong>${rec.shown.p10} to ${rec.shown.p90}</strong> (middle ${rec.shown.p50})</span>`)}
      ${comp?.shown &&
      html`<span class="scope-comp">Census-comparable: <strong>${comp.shown.p10} to ${comp.shown.p90}</strong> (middle ${comp.shown.p50})</span>`}
    </div>
  </details>`;
}

/** Open the hearing brief of a scenario in a new tab (`onlyIfReady`: nothing until it can open). */
export function HearingButton({ sc, compact = true, onlyIfReady = false }) {
  const key = `${sc.state}|${sc.reforms.join(",")}|${JSON.stringify(sc.overrides)}|${sc.preset || "central"}`;
  const [brief, setBrief] = useState({ key: "", url: "", reason: "" });
  useEffect(() => {
    let live = true;
    hearingBrief(sc).then((b) => live && setBrief({ key, ...b }));
    return () => {
      live = false;
    };
  }, [key]);
  const ready = brief.key === key && brief.url;
  const reason = brief.key === key ? brief.reason : "";
  // Under a result that could not be shown, a brief that cannot open either is left out: the
  // status line above already says why.
  if (onlyIfReady && !ready) return null;
  return html`<span class="hearing">
    <a class=${`btn btn-quiet ${compact ? "btn-xs" : ""} ${ready ? "" : "is-disabled"}`} data-testid="hearing-brief"
      href=${ready ? brief.url : undefined} target="_blank" rel="noopener" role=${ready ? undefined : "link"}
      aria-disabled=${ready ? undefined : "true"} aria-describedby=${reason ? "hearing-why" : undefined}>
      <${Icon} name="print" size=${15} /><span>Hearing brief</span></a>
    ${reason && html`<span class="hearing-why" id="hearing-why">${reason}</span>`}
  </span>`;
}
