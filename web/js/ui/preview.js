/**
 * The right panel's Preview: a narrow column of summary cards (the default form of the right
 * panel; "Expand" opens the full detail, ui/dock.js). Each screen builds its Preview from
 * these parts:
 *
 *   `PreviewCard`   one card: a short label, the engine's text in large type (one line), and at
 *                   most one short line under it (a long one shows its first sentence, two
 *                   lines at most; the whole of it is the card's tooltip and is in Expanded)
 *   `TopCounties`   the three counties with the most homes added (the map reply's own text);
 *                   pressing one opens it, as a click on the map does (all of them: Expanded)
 *   `OneLine`       one sentence with a small label ("Why", "Limits"): the first sentence of
 *                   the engine's text, at most three lines; "More" shows the rest in place
 *   `ExpandHint`    "Show the full detail": the same switch as the header's Expand button
 *
 * Every number here is the engine's text, read from the run or the map reply; nothing is
 * computed or rounded here. Shortening only cuts the engine's words at a sentence end (never
 * inside a number: a full stop counts only before a space and a capital letter).
 */
import { html, useState } from "../lib/html.js";
import { setPanelWide } from "../state/store.js";
import { Icon } from "./icons.js";
import { Ticker } from "./motion.js";

/**
 * The first sentence of a text and the rest: a sentence ends at ".", "!" or "?" followed by a
 * space and a capital letter or a digit-free opening (so "0.52" or "U.S." mid-sentence never
 * cut it). Returns [first, rest]; rest is "" when the text is one sentence.
 */
export function splitFirst(text) {
  const t = String(text || "").trim();
  const m = /[.!?](?=\s+[A-Z(“"])/.exec(t);
  if (!m) return [t, ""];
  const at = m.index + 1;
  return [t.slice(0, at), t.slice(at).trim()];
}

export function PreviewCard({ label, text, sub = "", testid = "", live = false, children = null }) {
  const [first] = splitFirst(sub);
  return html`<section class="pv-card" data-testid=${testid || undefined}>
    <p class="pv-label">${label}</p>
    ${text && html`<p class="pv-value">${live ? html`<${Ticker} text=${text} live=${true} />` : text}</p>`}
    ${sub && html`<p class="pv-sub" title=${first !== sub ? sub : undefined}>${first}</p>`}
    ${children}
  </section>`;
}

/**
 * The top counties by homes added (middle estimate), with the map reply's likely-range text.
 * `plain`: rows as text, not buttons (the wide panel's Results tab, beside its Counties tab).
 */
export function TopCounties({ map, onPick, n = 3, plain = false }) {
  const rows = (map?.counties || []).filter((c) => c.added?.shown);
  if (!(map?.reforms?.length > 0) || !rows.length) return null;
  // A reform alone that is not measured statewide (tod-status.js notMeasuredMap): no county
  // has a figure, so none is ranked; the card says so in the view's word.
  if (map.not_measured) {
    return html`<section class="pv-card" data-testid="pv-top-counties" data-hidden="true">
      <p class="pv-label">Top counties</p>
      <p class="pv-value" data-testid="pv-counties-not-measured">${map.not_measured.word}</p>
      <p class="pv-sub">No county is ranked: ${map.not_measured.title} has no figure where it is not measured.</p>
    </section>`;
  }
  const top = [...rows].sort((a, b) => (b.added.p50 ?? -1) - (a.added.p50 ?? -1)).slice(0, n);
  return html`<section class="pv-card" data-testid="pv-top-counties">
    <p class="pv-label">Top counties</p>
    <ol class="pv-list">
      ${top.map((c) => html`<li key=${c.fips}>
        ${plain
          ? html`<span class="pv-row"><span class="pv-row-name">${c.name}</span>
              <span class="pv-row-value">${c.added.shown.p10} to ${c.added.shown.p90}</span></span>`
          : html`<button type="button" class="pv-row" onClick=${() => onPick?.(c.fips)}>
              <span class="pv-row-name">${c.name}</span>
              <span class="pv-row-value">${c.added.shown.p10} to ${c.added.shown.p90}</span>
            </button>`}
      </li>`)}
    </ol>
  </section>`;
}

/**
 * One line with a small label: the first sentence of the engine's text, held to three lines;
 * "More" shows the whole text in place ("Less" folds it again). The rest stays in the page for
 * screen readers and searches; it is only hidden from view.
 */
export function OneLine({ label, text, testid = "" }) {
  const [open, setOpen] = useState(false);
  if (!text) return null;
  const [first, rest] = splitFirst(text);
  const long = Boolean(rest) || first.length > 150;
  return html`<section class=${`pv-line ${open ? "is-open" : ""}`} data-testid=${testid || undefined}>
    ${label && html`<p class="pv-label">${label}</p>`}
    <p class="pv-text"><span class="pv-first">${first}</span>${rest && html` <span class="pv-rest" hidden=${!open}>${rest}</span>`}</p>
    ${long && html`<button type="button" class="pv-toggle" aria-expanded=${open ? "true" : "false"} onClick=${() => setOpen(!open)}>
      ${open ? "Less" : "More"}</button>`}
  </section>`;
}

export function ExpandHint() {
  return html`<button type="button" class="btn btn-quiet btn-xs pv-more" onClick=${() => setPanelWide(true)}>
    <span>Show the full detail</span><${Icon} name="expand" size=${14} />
  </button>`;
}
