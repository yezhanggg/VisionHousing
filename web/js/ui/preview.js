/**
 * The right panel's Preview: a narrow column of summary cards (the default form of the right
 * panel; "Expand" opens the full detail, ui/dock.js). Each screen builds its Preview from
 * these parts:
 *
 *   `PreviewCard`   one card: a small label, the engine's text in large type, a line under it
 *   `TopCounties`   the five counties with the most homes added (the map reply's own text);
 *                   pressing one opens it, as a click on the map does
 *   `OneLine`       one sentence with a small label ("Why", "Limits")
 *   `ExpandHint`    "Show the full detail": the same switch as the header's Expand button
 *
 * Every number here is the engine's text, read from the run or the map reply; nothing is
 * computed or rounded here.
 */
import { html } from "../lib/html.js";
import { setPanelWide } from "../state/store.js";
import { Icon } from "./icons.js";
import { Ticker } from "./motion.js";

export function PreviewCard({ label, text, sub = "", testid = "", live = false, children = null }) {
  return html`<section class="pv-card" data-testid=${testid || undefined}>
    <p class="pv-label">${label}</p>
    ${text && html`<p class="pv-value">${live ? html`<${Ticker} text=${text} live=${true} />` : text}</p>`}
    ${sub && html`<p class="pv-sub">${sub}</p>`}
    ${children}
  </section>`;
}

/** The top counties by homes added (middle estimate), with the map reply's likely-range text. */
export function TopCounties({ map, onPick, n = 5 }) {
  const rows = (map?.counties || []).filter((c) => c.added?.shown);
  if (!(map?.reforms?.length > 0) || !rows.length) return null;
  const top = [...rows].sort((a, b) => (b.added.p50 ?? -1) - (a.added.p50 ?? -1)).slice(0, n);
  return html`<section class="pv-card" data-testid="pv-top-counties">
    <p class="pv-label">Top counties, homes added</p>
    <ol class="pv-list">
      ${top.map((c) => html`<li key=${c.fips}>
        <button type="button" class="pv-row" onClick=${() => onPick?.(c.fips)}>
          <span class="pv-row-name">${c.name}</span>
          <span class="pv-row-value">${c.added.shown.p10} to ${c.added.shown.p90}</span>
        </button>
      </li>`)}
    </ol>
  </section>`;
}

export function OneLine({ label, text, testid = "" }) {
  if (!text) return null;
  return html`<section class="pv-line" data-testid=${testid || undefined}>
    <p class="pv-label">${label}</p>
    <p class="pv-text">${text}</p>
  </section>`;
}

export function ExpandHint() {
  return html`<button type="button" class="btn btn-quiet btn-xs pv-more" onClick=${() => setPanelWide(true)}>
    <span>Show the full detail</span><${Icon} name="expand" size=${14} />
  </button>`;
}
