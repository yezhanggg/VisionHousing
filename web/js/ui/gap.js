/**
 * The one way the tool says "there is no number here", everywhere: on the map key, in the
 * county table, on a card, in the question box and in the brief preview.
 *
 * Six kinds, each with one word and one mark (css/gap.css). The word never changes from
 * screen to screen; the text after it says why in this place.
 *
 *   none_picked     "Nothing picked"     an empty, dashed box: the reader has not chosen yet
 *   unknown         "Unknown"            hatched grey: no data, not measured, withheld. Never
 *                                        drawn as a zero; the map hatches these counties too
 *   measured_none   "Measured: none"     a solid outlined box with a bar: measured, and zero
 *   not_applicable  "Not applicable"     a crossed box: the question does not apply here
 *   not_built       "Not in this build"  a dotted box: needs the local app, or a later build
 *   working         "Working"            a pulsing dot (still when less motion is asked for),
 *                                        with the usual wait when it is known
 *
 * `Gap({kind, children, title, block, wait})` draws one inline (a word and its reason) or as
 * a block (`block`, a dashed card, the old empty state). `GapMark({kind})` is the mark alone,
 * for a map key row. Older names map onto the six (`ALIASES`: "missing", "withheld",
 * "no_level", "local", "loading", ...); the element keeps the name it was given in
 * `data-kind` and the kind it became in `data-gap`, so a check can read either.
 *
 * Nothing here makes up a number: a gap has words only.
 */
import { html } from "../lib/html.js";
import "../../css/gap.css";

export const GAP_WORDS = {
  none_picked: "Nothing picked",
  unknown: "Unknown",
  measured_none: "Measured: none",
  not_applicable: "Not applicable",
  not_built: "Not in this build",
  working: "Working",
};

/** Older or more specific names, and the kind each one is. */
export const ALIASES = {
  missing: "unknown",
  no_data: "unknown",
  nodata: "unknown",
  withheld: "unknown",
  not_measured: "unknown",
  unresolved: "unknown",
  measured_zero: "measured_none",
  no_level: "not_applicable",
  local: "not_built",
  local_only: "not_built",
  loading: "working",
  none: "none_picked",
};

/** The kind a name stands for (one of the six); unknown names count as "unknown". */
export function gapKind(name) {
  if (GAP_WORDS[name]) return name;
  return ALIASES[name] || "unknown";
}

/** The mark alone (hidden from screen readers: the word next to it is read). */
export function GapMark({ kind = "unknown" }) {
  return html`<span class="gap-mark" data-gap=${gapKind(kind)} aria-hidden="true"></span>`;
}

/**
 * One gap: the mark, the kind's word, then the reason (`children`). `title` is a bold lead
 * for a block. `wait` adds the usual wait to a "working" gap ("usually about a minute").
 * `word` false leaves the word out where the reason already starts with it.
 */
export function Gap({ kind = "unknown", children = null, title = "", block = false, wait = "", word = true, testid = "gap", className = "" }) {
  const k = gapKind(kind);
  const lead = word ? GAP_WORDS[k] : "";
  if (block) {
    return html`<div class=${`gap gap-block empty ${className}`} data-gap=${k} data-kind=${kind} data-testid=${testid}
        role=${k === "working" ? "status" : undefined}>
      <p class="gap-head empty-title"><${GapMark} kind=${k} /><span class="gap-word">${lead}</span>${title && html`<span class="gap-title">${lead ? " · " : ""}${title}</span>`}</p>
      ${children && html`<p class="gap-text empty-text">${children}</p>`}
      ${wait && html`<p class="gap-wait">${wait}</p>`}
    </div>`;
  }
  return html`<span class=${`gap ${className}`} data-gap=${k} data-kind=${kind} data-testid=${testid}>
    <${GapMark} kind=${k} /><span class="gap-body">${lead && html`<span class="gap-word">${lead}</span>`}${lead && children ? html`<span class="gap-sep">: </span>` : null}${children && html`<span class="gap-text">${children}</span>`}${wait && html`<span class="gap-wait"> ${wait}</span>`}</span>
  </span>`;
}
