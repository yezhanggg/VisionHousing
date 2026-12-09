/**
 * Small building blocks shared by the screens.
 * Nothing here ever invents a number: values come from the engine, and until it sends
 * them a slot shows "—".
 */
import { html, useEffect, useId, useRef, useState } from "../lib/html.js";
import { Gap, GapMark } from "./gap.js";
import { useGrow } from "./motion.js";

/** True while a CSS media query matches; follows changes (for example a rotated phone). */
export function useMedia(query) {
  const [match, setMatch] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = () => setMatch(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [query]);
  return match;
}

/** A value slot. Shows the engine's text when given, else an em dash with a spoken label. */
export function Value({ text, size = "md" }) {
  if (text) return html`<span class=${`value value-${size}`}>${text}</span>`;
  return html`<span class=${`value value-${size} is-empty`} aria-label="Not available yet">—</span>`;
}

/**
 * A likely-range bar: a band from P10 to P90 with a mark at P50, on a shared scale
 * (`lo` to `hi`, so bars in one chart compare). Without values it draws the track only.
 * The numbers come from the engine; this only places them. Hovering the bar (or focusing
 * it, when `focusable` is set) shows the engine's P10 / P50 / P90 text above it. The band
 * draws in from the left when it first appears (rows one after another, by `--i`) and slides
 * when the values change. Band and mark are placed with transform only (`--l`, `--w`, `--x`
 * in percent of the track), so a change never lays the page out again.
 *
 * `grow` (the results headline): band and mark sit in one layer that grows out from the P50
 * mark when the bar is first seen (`useGrow`, 520 ms); a new range then glides to its place.
 */
export function RangeBar({ label, n = null, lo = 0, hi = 0, focusable = false, grow = false }) {
  const ok = n && Number.isFinite(n.p10) && Number.isFinite(n.p90) && hi > lo;
  if (!ok) {
    return html`<div class="range" role="img" aria-label=${`${label}: range not available yet`}>
      <span class="range-track"></span>
    </div>`;
  }
  const pct = (v) => (100 * (Math.min(hi, Math.max(lo, v)) - lo)) / (hi - lo);
  const at = (v) => `${pct(v)}%`;
  const left = pct(Math.min(n.p10, n.p90));
  const width = Math.max(1.5, pct(Math.max(n.p10, n.p90)) - left);
  const sh = n.shown || {};
  const words = n.shown ? `${sh.p10} to ${sh.p90}, middle ${sh.p50}` : "";
  // Hover or focus shows the engine's P10 / P50 / P90 text over the bar.
  const tip = sh.p10 !== undefined && sh.p90 !== undefined;
  const mid = Math.min(80, Math.max(20, pct(Number.isFinite(n.p50) ? n.p50 : (n.p10 + n.p90) / 2)));
  const marks = html`<span class="range-band is-tf" style=${`--l: ${left.toFixed(3)}; --w: ${width.toFixed(3)}`}></span>
    ${Number.isFinite(n.p50) && html`<span class="range-mid is-tf" style=${`--x: ${pct(n.p50).toFixed(3)}`}></span>`}`;
  return html`<div class=${`range ${tip ? "has-tip" : ""}`} role="img" aria-label=${`${label}: ${words}`}
      tabindex=${tip && focusable ? "0" : undefined}>
    <span class="range-track"></span>
    ${grow
      ? html`<${GrowLayer} origin=${Number.isFinite(n.p50) ? pct(n.p50) / 100 : 0}>${marks}<//>`
      : marks}
    ${lo < 0 && hi > 0 && html`<span class="range-zero" style=${`left: ${at(0)}`}></span>`}
    ${tip &&
    html`<span class="range-tip" aria-hidden="true" style=${`left: ${mid}%`}>
      <span><b>P10</b> ${sh.p10}</span>${sh.p50 !== undefined && html`<span><b>P50</b> ${sh.p50}</span>`}<span><b>P90</b> ${sh.p90}</span>
    </span>`}
  </div>`;
}

/**
 * The layer that grows a range bar's band and mark out from `origin` (a share of the track):
 * once, when it is first seen. Decorative; the bar's label carries the words.
 */
function GrowLayer({ origin, children }) {
  const ref = useRef(null);
  useGrow(ref, "first", { origin });
  return html`<span class="range-grow" ref=${ref} aria-hidden="true">${children}</span>`;
}

/** The shared scale of several range records: from min(0, lowest P10) to the highest P90. */
export function scaleOf(records) {
  const vals = records.filter(Boolean).flatMap((r) => [r.p10, r.p90]).filter(Number.isFinite);
  if (!vals.length) return [0, 0];
  return [Math.min(0, ...vals), Math.max(0, ...vals)];
}

/**
 * While something loads: a skeleton of grey bars with a light passing over them, under one
 * line that says what is loading (that line is the live status for screen readers). After a
 * failure: why it did not load. The skeleton waits 150 ms before it shows (CSS), so a quick
 * reply never flashes it.
 */
export function Status({ state, what, children, lines = 3, ghost = 0 }) {
  // `ghost`: the right panel's Preview cards as quiet outlines of the cards that will land
  // (label, number, middle, bar), drawn at once and still. A fast reply then reads as the
  // numbers changing in place, not as a blank panel, a flash of grey bars and the cards again.
  if (state.loading && ghost) {
    return html`<div class="skeleton is-ghost" aria-busy="true">
      <p class="status-line is-loading" role="status" data-gap="working"><${GapMark} kind="working" />${children || `Loading ${what}…`}</p>
      ${Array.from({ length: ghost }, (_, i) => html`<div class=${`ghost-card ${i ? "" : "is-lead"}`} aria-hidden="true">
        <span class="skel ghost-label"></span><span class="skel ghost-value"></span>
        <span class="skel ghost-sub"></span><span class="skel ghost-bar"></span>
      </div>`)}
    </div>`;
  }
  if (state.loading) {
    return html`<div class="skeleton" aria-busy="true">
      <p class="status-line is-loading" role="status" data-gap="working"><${GapMark} kind="working" />${children || `Loading ${what}…`}</p>
      ${Array.from({ length: lines }, (_, i) => html`<span class=${`skel skel-${i % 3}`} aria-hidden="true"></span>`)}
    </div>`;
  }
  if (state.error) {
    if (state.localOnly) {
      return html`<p class="status-line is-local" role="note" data-gap="not_built"><${Gap} kind="local">${state.error}<//></p>`;
    }
    // An empty state always says what to do next.
    return html`<p class="status-line is-error" role="note">${what[0].toUpperCase()}${what.slice(1)} did not load: ${state.error}
      <span class="status-next">Reload the page, or pick another state or reform on the left.</span></p>`;
  }
  return null;
}

/**
 * A plain, honest empty state: the one gap component as a block (ui/gap.js). `kind` says
 * which of the six it is (nothing picked, unknown, measured none, not applicable, not in this
 * build, working); the word and mark come with it.
 */
export function Empty({ title, kind = "unknown", children }) {
  return html`<${Gap} block=${true} kind=${kind} title=${title}>${children}<//>`;
}

/** A card with a title row. `action` is the card's one primary action, if any. */
export function Card({ title, id, sub, action, className = "", children }) {
  const hid = id ? `${id}-title` : undefined;
  return html`<section class=${`card ${className}`} id=${id} aria-labelledby=${hid}>
    <header class="card-head">
      <div>
        <h2 class="card-title" id=${hid}>${title}</h2>
        ${sub && html`<p class="card-sub">${sub}</p>`}
      </div>
    </header>
    <div class="card-body">${children}</div>
    ${action && html`<footer class="card-foot">${action}</footer>`}
  </section>`;
}

/**
 * A whole-row switch: one tab stop, `aria-pressed`, label and a one-line caption. The knob
 * springs across and squashes a little while pressed (CSS). With `reason`, the switch is greyed
 * out (`aria-disabled`, still focusable so the reason is read out) and the reason shows under
 * the caption; pressing it does nothing. With `reasonId` instead, the switch is greyed out in
 * the same way and its reason is a line already on screen elsewhere (that element's id), so
 * nothing is added under the row (one shared line for several switches, and no row grows).
 *
 * Screen readers: the switch's name is its label alone ("Accessory dwelling units", pressed or
 * not); the caption, the value (with its own words, `valueTip`, so "+4,570" is never read bare)
 * and the reason are its description, read after the name and state.
 */
export function Switch({ on, label, caption, onToggle, id, reason = "", reasonId = "", tip = "", value = null, valueTip = "" }) {
  const uid = useId();
  const rid = reason && id ? `switch-why-${id}` : reason ? undefined : reasonId || undefined;
  const blocked = Boolean(reason || reasonId);
  const lid = `${uid}-l`;
  const cid = caption ? `${uid}-c` : undefined;
  const vid = value ? `${uid}-v` : undefined;
  const described = [cid, vid, rid].filter(Boolean).join(" ") || undefined;
  // `value` (optional): a short figure at the row's end (the left panel's middle estimates).
  // When given (even empty) its slot is always drawn, so the row never changes width as it loads.
  return html`<button type="button" class=${`switch ${on ? "is-on" : ""} ${blocked ? "is-blocked" : ""} ${value !== null ? "has-value" : ""}`}
      aria-pressed=${on ? "true" : "false"} aria-disabled=${blocked ? "true" : undefined} aria-labelledby=${lid} aria-describedby=${described}
      title=${tip || undefined} onClick=${blocked ? undefined : onToggle} data-reform=${id}>
    <span class="switch-text">
      <span class="switch-label" id=${lid}>${label}</span>
      ${caption && html`<span class="switch-caption" id=${cid}>${caption}</span>`}
      ${reason && html`<span class="switch-why" id=${rid}>${reason}</span>`}
    </span>
    ${value !== null && html`<span class="switch-value" title=${valueTip || undefined} data-testid="switch-value" id=${valueTip ? undefined : vid}>${value}</span>`}
    ${value && valueTip && html`<span class="visually-hidden" id=${vid}>${valueTip}</span>`}
    <span class="switch-track" aria-hidden="true"><span class="switch-knob"></span></span>
  </button>`;
}
