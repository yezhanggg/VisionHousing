/**
 * "How sure": what has been checked against real past numbers, and what has not.
 *
 *   HowSureCard   the Methods page card (screens/method.js), four rows side by side on a wide
 *                 screen, one under another on a phone: the baseline back-test (the state's
 *                 own validation reply), the richer forecasts tried (the two baseline
 *                 studies), the facts behind the inputs (the evidence register) and what kind
 *                 of range a reform's likely range is. Each row carries its evidence label
 *                 (a small tag in the rule file's or the note's words) and a link to the full
 *                 part or document. The words and numbers are lib/how-sure.js's, read from the
 *                 saved files; no fit score is shown, and the card says why.
 *   HowSureLink   the matching entry under "4 How sure" in the right panel: one static link
 *                 that opens the Methods page at this card (`methodJump`). It reads no reply,
 *                 so it never changes size.
 *   SureGroup     one group of "4 How sure" in the right panel (screens/state.js): a small
 *                 sub-heading (Chances, Evidence, Checks, Not counted), then its rows.
 *
 * The card draws once, with both replies in (screens/method.js holds the cards after it until
 * then), so it never grows under the reader. Nothing in it moves; a hover only changes colour.
 */
import "../../css/how-sure.css";
import { howSureRows, r2Note } from "../lib/how-sure.js";
import { html } from "../lib/html.js";
import { hrefFor } from "../state/store.js";
import { Status } from "./bits.js";
import { Gap } from "./gap.js";
import { Icon } from "./icons.js";
import { methodJump } from "./spine.js";
import { GITHUB_HREF } from "./topbar.js";

/** The Methods page part this card is (its in-page id is `mp-how-sure`). */
export const HOW_SURE_ID = "how-sure";

function RowLink({ link, onJump }) {
  if (link.doc) {
    return html`<a class="hs-go" href=${`${GITHUB_HREF}/blob/main/${link.doc}`} target="_blank" rel="noopener noreferrer">
      <span>${link.text}</span><span class="visually-hidden"> (opens in a new tab)</span><${Icon} name="chevronRight" size=${14} /></a>`;
  }
  if (link.jump && onJump) {
    return html`<button type="button" class="hs-go" onClick=${() => onJump(link.jump)}>
      <span>${link.text}</span><${Icon} name="chevronRight" size=${14} /></button>`;
  }
  return null;
}

/**
 * The card. `validation` and `file` are useJson states (the state's validation reply and
 * how-sure.json); `onJump(id)` scrolls to another part of the page.
 */
export function HowSureCard({ validation, file, onJump = null }) {
  const rows = howSureRows(validation.data?.reliability, file.data);
  const note = r2Note(file.data);
  return html`<section class="mp-card mp-howsure" id=${`mp-${HOW_SURE_ID}`} aria-labelledby="mp-how-sure-h" data-testid="how-sure-card" data-part=${HOW_SURE_ID}>
    <h2 class="mp-h2" id="mp-how-sure-h">How sure</h2>
    <p class="mp-line">What has been checked against real past numbers, and what has not.</p>
    <ul class="hs-rows">
      ${rows.map(
        (r) => html`<li class="hs-row" key=${r.id} data-row=${r.id} data-testid=${`hs-${r.id}`}>
          <h3 class="hs-label">${r.label}</h3>
          ${r.tag && html`<p class="hs-tag" data-testid="hs-tag" title=${r.words || undefined}>${r.tag}</p>`}
          ${r.lines.map((t) => html`<p class="hs-text">${t}</p>`)}
          ${r.none && html`<${Gap} kind="unknown" testid="hs-none">${r.none}<//>`}
          <${RowLink} link=${r.link} onJump=${onJump} />
        </li>`,
      )}
    </ul>
    <${Status} state=${file} what="the summary of the studies" lines=${0} />
    ${note && html`<p class="hs-note" data-testid="hs-r2-note">${note}</p>`}
  </section>`;
}

/** One group of "4 How sure" in the right panel: a small sub-heading, then its rows. */
export function SureGroup({ id, title, children }) {
  return html`<section class="sure-group" data-group=${id} data-testid=${`sure-${id}`} aria-labelledby=${`sure-h-${id}`}>
    <h4 class="sure-sub" id=${`sure-h-${id}`}>${title}</h4>
    ${children}
  </section>`;
}

/** The right panel's entry under "4 How sure": opens the Methods page at the card. */
export function HowSureLink() {
  return html`<a class="hs-link" href=${hrefFor("method")} data-testid="how-sure-link"
      onClick=${() => (methodJump.value = HOW_SURE_ID)}>
    <span>What has been checked, and what has not</span><${Icon} name="chevronRight" size=${14} />
  </a>`;
}
