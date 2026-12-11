/**
 * "What the model cannot tell you", short by default. One component for every place the limits
 * show: the Why tab's card (screens/reform.js), a profile section's facts (screens/place.js) and
 * the district panel (ui/district-panel.js).
 *
 * Short view: the first few limits (three by default) as one-line bullets, each the limit's own
 * short form (`shortLimit`: its first sentence, or, for a long first sentence, the words before
 * its first colon), then "N more limits", then a button "Show all limits (N)". The button opens
 * the full list in place: every group with its title and every limit's full text, the engine's
 * words in the engine's order. It then reads "Show fewer"; the keyboard stays on it (when the
 * list folds again and the button would be out of view, the panel scrolls it back in). The
 * button has `aria-expanded` and `aria-controls` (the full list's region). The full list is
 * always in the page (hidden while folded), so search and print hold every word: a print shows
 * the full list and leaves the short view and the button out (css/limits.css).
 *
 * The button is left out when the short view already holds everything: no more limits than the
 * short view shows, and each shown in full (its short form is its whole text and nothing is cut
 * at the line's end, measured in the page).
 *
 * Nothing is typed here: every word is the engine's (`groups`), and the short forms only cut
 * the engine's words at a sentence end or a colon.
 */
import "../../css/limits.css";
import { html, useEffect, useId, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { Icon } from "./icons.js";
import { scrollInPanel, splitFirst } from "./preview.js";

/** How many limits the short view shows by default. */
export const SHORT_LIMITS = 3;

/** A first sentence longer than this is cut at its first colon (when it has one early on). */
const LONG = 90;

/**
 * A limit's short form for the one-line bullet: its first sentence; when that is long and has
 * a colon early on ("Whether an ADU fits on a given lot: the fit test is ..."), the words before
 * the colon. The full text is always in the full list.
 */
export function shortLimit(text) {
  const [first] = splitFirst(String(text || ""));
  if (first.length <= LONG) return first;
  const at = first.indexOf(": ");
  return at >= 12 && at <= 72 ? first.slice(0, at) : first;
}

/** A paragraph of the engine's words as its sentences (a place section's limits). */
export function sentencesOf(text) {
  const out = [];
  let rest = String(text || "").trim();
  while (rest) {
    const [first, more] = splitFirst(rest);
    out.push(first);
    rest = more;
  }
  return out;
}

/** An item's words: a plain string, or the engine's `{text}`. */
const textOf = (t) => String(typeof t === "string" ? t : t?.text || "").trim();

/**
 * `groups`: [{key, title, items}] in the engine's order; `items` are strings or `{text}`; a group
 * with no title shows its items with no heading. `n`: how many limits the short view shows.
 * `testid`: the block's test id. `label`: the full list's region name for screen readers.
 * `compact`: the small form for a block among many (a profile section's facts): the button
 * takes its own width.
 */
export function LimitsFold({ groups, n = SHORT_LIMITS, testid = "limits-fold", label = "All limits", compact = false }) {
  const [open, setOpen] = useState(false);
  const [cut, setCut] = useState(false);
  const btn = useRef(null);
  const short = useRef(null);
  const refocus = useRef(false);
  const full = `${useId()}-full`;
  const shown = (groups || [])
    .filter(Boolean)
    .map((g) => ({ ...g, items: (g.items || []).map(textOf).filter(Boolean) }))
    .filter((g) => g.items.length);
  const all = shown.flatMap((g) => g.items);
  const total = all.length;
  const first = all.slice(0, n);
  const shorts = first.map(shortLimit);
  const more = total - first.length;
  const key = all.join("\n");
  // A bullet whose words run past its one line is cut: then the button is needed too.
  useLayoutEffect(() => {
    const ul = short.current;
    if (!ul || open) return undefined;
    const check = () => setCut([...ul.querySelectorAll(".lim-text")].some((t) => t.scrollWidth > t.clientWidth + 1));
    check();
    if (typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(check);
    ro.observe(ul);
    return () => ro.disconnect();
  }, [key, open]);
  // Folded again from far down the full list: bring the button back into view, focus on it.
  useEffect(() => {
    if (open || !refocus.current) return;
    refocus.current = false;
    if (btn.current) scrollInPanel(btn.current, { offset: 56, block: "nearest" });
  }, [open]);
  if (!total) return null;
  const folds = more > 0 || cut || shorts.some((t, i) => t !== first[i]);
  const toggle = () => {
    refocus.current = open;
    setOpen(!open);
  };
  return html`<div class=${`lim ${open ? "is-open" : ""} ${compact ? "is-compact" : ""}`} data-testid=${testid} data-total=${total}>
    <ul class="lim-short" ref=${short} hidden=${open && folds} data-testid="limits-short">
      ${shorts.map((t, i) => html`<li key=${i}><span class="lim-text">${t}</span></li>`)}
    </ul>
    ${more > 0 && html`<p class="lim-more" hidden=${open} data-testid="limits-more">${more} more ${more === 1 ? "limit" : "limits"}</p>`}
    ${folds && html`<div class="lim-full" id=${full} role="region" aria-label=${label} hidden=${!open} data-testid="limits-full">
      ${shown.map((g, gi) => html`<div class="lim-group" key=${g.key || gi} data-group=${g.key || undefined}>
        ${g.title && html`<p class="lim-title">${g.title}<span class="lim-count">${g.items.length}</span></p>`}
        <ul class="limits-list">${g.items.map((t, i) => html`<li key=${i}>${t}</li>`)}</ul>
      </div>`)}
    </div>`}
    ${folds && html`<button type="button" class="lim-toggle" ref=${btn} aria-expanded=${open ? "true" : "false"} aria-controls=${full}
        data-testid="limits-toggle" onClick=${toggle}>
      <span class="lim-toggle-label">${open ? "Show fewer" : total > 1 ? `Show all limits (${total})` : "Show the whole limit"}</span>
      <span class="lim-toggle-icon" aria-hidden="true"><${Icon} name=${open ? "chevronUp" : "chevronDown"} size=${14} /></span>
    </button>`}
  </div>`;
}
