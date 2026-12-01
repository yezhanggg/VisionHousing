/**
 * "Take-up: judgement beside the record": the two take-up rates that are team judgement, set
 * beside what real places did, on the Method & data screen and in the home page's
 * "Validation (back-test)" part.
 *
 * What it prints, all from the server (`takeup_fit` in the /validation reply, written by
 * src/visionhousing/api/takeup_card.py from the study file assumptions/calibration/takeup_fit.yaml):
 *   - the lead sentence;
 *   - one block per fit (ADUs, missing middle) with three labelled lines: what was measured,
 *     what was bounded, and the result; the ADU block carries the server's tag (`tag`, the same
 *     words as the Alternatives sheet: "upper reference, fitted to California"), because its
 *     range is shown with the ADU alternatives as an upper reference;
 *   - what a pooled effect of about zero means (the study's own sentences), then the one line
 *     that puts the benchmark's pace in the record's own units;
 *   - the rules fixed before the fit (two fingerprints) and where the numbers come from.
 * The browser does no arithmetic and adds no number. An older reply without the block shows
 * nothing. The blocks are a description list: one column in a narrow place, three side by side
 * where the block is wide enough for all three (never two and one), with no sideways scroll on
 * a phone and no layout shift once loaded.
 *
 * `TakeupCard({ state })`.
 */
import "../../css/takeup-card.css";
import { api } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html } from "../lib/html.js";
import { Card, Status } from "./bits.js";

const WORDS = {
  fitted: "upper reference, fitted to California",
  from: "Study",
};

export function TakeupCard({ state }) {
  const val = useJson(`validation:${state}`, () => api.validation(state));
  const c = val.data?.takeup_fit;
  if (!val.loading && !val.error && !c) return null;
  return html`<${Card} id="takeup" className="tu-card" title=${c?.title || "Take-up: judgement beside the record"} sub=${c?.lead}>
    <${Status} state=${val} what="the take-up study" />
    ${c &&
    html`<div class="tu-rows" data-testid="tu-rows">
        ${c.rows.map(
          (r) => html`<section class="tu-row" data-row=${r.id} aria-labelledby=${`tu-${r.id}`}>
            <h3 class="tu-name" id=${`tu-${r.id}`}>${r.name}
              ${r.fitted && html` <span class="tu-tag" data-testid="tu-tag">${c.tag || WORDS.fitted}</span>`}</h3>
            <dl class="tu-cells">
              <div class="tu-cell"><dt>${c.columns.measured}</dt><dd>${r.measured}</dd></div>
              <div class="tu-cell"><dt>${c.columns.bounded}</dt><dd>${r.bounded}</dd></div>
              <div class="tu-cell"><dt>${c.columns.result}</dt><dd>${r.result}<span class="tu-use">${r.use}</span></dd></div>
            </dl>
          </section>`,
        )}
      </div>
      ${c.reasons?.length > 0 &&
      html`<h3 class="tu-sub">${c.reasons_title}</h3>
        <ul class="tu-reasons" data-testid="tu-reasons">${c.reasons.map((t) => html`<li>${t}</li>`)}</ul>`}
      ${c.outcome && html`<p class="tu-outcome" data-testid="tu-outcome">${c.outcome}</p>`}
      <p class="tu-foot" data-testid="tu-foot">${c.note}${c.prereg?.length > 0
          ? html`: ${c.prereg.map((p, i) => html`${i ? ", " : ""}<code>${p.sha12}</code>`)}.`
          : "."}
        ${" "}${WORDS.from}: <code>${c.source}</code>${c.method ? html`, <code>${c.method}</code>` : ""}.
        ${" "}<span class="tu-ids">${c.assumption_ids.map((id, i) => html`${i ? " " : ""}<code class="param-id">${id}</code>`)}</span></p>`}
  <//>`;
}
