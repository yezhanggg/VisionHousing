/**
 * The right panel's cards: a column of summary cards and small charts. The State screen shows
 * them as its one form (no Expand); the other screens build their Preview from them. Parts:
 *
 *   `PreviewCard`   one card: a short label, the engine's text in large type (one line), and at
 *                   most one short line under it (a long one shows its first sentence, two
 *                   lines at most; the whole of it is the card's tooltip and is in Expanded)
 *   `TopCounties`   the three counties with the most homes added (the map reply's own text);
 *                   pressing one opens it, as a click on the map does (all of them: Expanded)
 *   `OneLine`       one sentence with a small label ("Why", "Limits"): the first sentence of
 *                   the engine's text, at most three lines; "More" shows the rest in place
 *   `LookMore`      "Expand" at the end of a Look closer view's short view (Compare, Why, a
 *                   county open on the Answer):
 *                   the full detail opens under it in the same panel, one level, no fold inside
 *                   (the panel keeps its width; the reader scrolls); it then reads "Show less"
 *   `NextLink`      one plain link at the end of an Answer section, to the view that says more
 *                   ("Open a county", "See every step", "What moves this number", "Compare all
 *                   five"); `whyJump` names the Why part to bring into view on arrival
 *   `Facts`         two or three small facts under a headline (a value over a few plain words)
 *   `baselineFacts` the baseline's facts: the years, the middle a year, the last year's permits
 *   `addedFacts`    homes added's facts: the change from the baseline, the baseline, the years
 *   `PermitYears`   the baseline as columns: the permits of the last full years (the baseline
 *                   card's counts) beside the middle a year ahead with its likely range
 *   `TopRanked`     the counties at the top of the map reply's first ranking, as ranked bars
 *                   with their values, all in view; pressing one opens it
 *   `KeyPoints`     the few sentences that matter, as short bullets
 *   `MiniFunnel`    one reform's funnel as small bars (the run's own steps, `explanation.funnels`):
 *                   each step's middle on the largest middle of the same unit; the label and the
 *                   engine's text beside it
 *   `YearSpark`     the five years as a small line (the run's `annual.package.state`, middles), the
 *                   first and last year's engine text at its ends
 *
 * Every number here is the engine's text, read from the run or the map reply; nothing is
 * computed or rounded here. Shortening only cuts the engine's words at a sentence end (never
 * inside a number: a full stop counts only before a space and a capital letter).
 */
import "../../css/look.css";
import { plain, sharedTail } from "../lib/format.js";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { signal } from "@preact/signals";
import { engage, lookMore, setLookMore } from "../state/store.js";
import { Icon } from "./icons.js";
import { reducedMotion, Ticker } from "./motion.js";
import { hoveredCounty, useHotRows } from "./panel.js";
import { TinyMap } from "./tiny-map.js";
import { Term } from "./popover.js";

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
  // Each county's bar: its middle on the first county's middle (drawing only; the text is the
  // map reply's own).
  const max = Math.max(...top.map((c) => Number(c.added.p50) || 0)) || 1;
  const bar = (c) => html`<span class="pv-row-bar" aria-hidden="true"><span style=${`--w: ${Math.max(0.02, (Number(c.added.p50) || 0) / max).toFixed(4)}`}></span></span>`;
  return html`<section class="pv-card" data-testid="pv-top-counties">
    <p class="pv-label">Top counties</p>
    <ol class="pv-list">
      ${top.map((c) => html`<li key=${c.fips}>
        ${plain
          ? html`<span class="pv-row"><span class="pv-row-name">${c.name}</span>
              <span class="pv-row-value">${c.added.shown.p10} to ${c.added.shown.p90}</span>${bar(c)}</span>`
          : html`<button type="button" class="pv-row" onClick=${() => onPick?.(c.fips)}>
              <span class="pv-row-name">${c.name}</span>
              <span class="pv-row-value">${c.added.shown.p10} to ${c.added.shown.p90}</span>${bar(c)}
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

/**
 * "Expand", the last thing in a Look closer view's short view (Compare, Why and a county open
 * on the Answer). Pressing
 * it shows the full detail (`children`) under it, in the same panel, all of it (no second fold
 * inside: one level to open, and either "Show less" closes the whole of it): the panel keeps
 * its size and the reader scrolls down. The button then reads "Show less" and puts
 * the short view back; a second "Show less" at the end of the detail does the same and brings
 * the button back into view (with the keyboard on it). `what` says in a few words what the
 * detail holds. One choice for every view (`lookMore` in state/store.js, kept for the browser
 * tab). The detail is drawn only while open, so a short view asks for nothing more. `label` names
 * the detail's region for screen readers.
 */
export function LookMore({ id, what = "", label = "Full detail", children }) {
  const open = lookMore.value;
  const btn = useRef(null);
  // "Show less" at the end of the detail: once the detail is gone (the render committed), the
  // keyboard goes back to the button (the "Show less" it was on no longer exists).
  const refocus = useRef(false);
  useEffect(() => {
    if (open || !refocus.current) return;
    refocus.current = false;
    const b = btn.current;
    if (!b) return;
    scrollInPanel(b, { offset: 56, block: "nearest" });
    b.focus({ preventScroll: true });
  }, [open]);
  const less = () => {
    refocus.current = true;
    setLookMore(false);
  };
  return html`<div class=${`look-more-zone ${open ? "is-open" : ""}`} data-testid="look-more">
    <button type="button" class="look-expand" ref=${btn} aria-expanded=${open ? "true" : "false"} aria-controls=${id}
        data-testid="look-expand" onClick=${() => setLookMore(!open)}>
      <span class="look-expand-text">
        <span class="look-expand-label">${open ? "Show less" : "Expand"}</span>
        ${what && !open && html`<span class="look-expand-what">${what}</span>`}
      </span>
      <span class="look-expand-icon" aria-hidden="true"><${Icon} name=${open ? "chevronUp" : "chevronDown"} size=${16} /></span>
    </button>
    <div class="look-full" id=${id} role="region" aria-label=${label} hidden=${!open}>
      ${open && children}
      ${open && html`<button type="button" class="btn btn-quiet btn-xs look-less" data-testid="look-less" aria-controls=${id}
          onClick=${less}><${Icon} name="chevronUp" size=${14} /><span>Show less</span></button>`}
    </div>
  </div>`;
}

/** How long a jump keeps its target in place while the parts above it finish drawing. */
const FOLLOW_MS = 3000;

/**
 * Bring `el` into view inside the results' own scroller (the right panel's body, or the phone
 * sheet), `offset` px under its top. Never scrolls the page's fixed frame (an element's own
 * scrollIntoView also moved the panel's hidden-overflow parents, sliding its header away).
 *
 * `follow`: a jump to a part far down (Why's jump links) can start while the parts above it are
 * still drawing (a chart or a map arriving after its data): they grow, and the part would end
 * up pushed out of view. For a short while (FOLLOW_MS) the panel then scrolls again whenever
 * its content changes size, so the part stays where the jump put it. The reader's own wheel,
 * touch, key or pointer in the panel ends the follow at once.
 */
export function scrollInPanel(el, { offset = 0, block = "start", follow = false } = {}) {
  if (!el) return;
  const phone = typeof window !== "undefined" && window.innerWidth < 768;
  const box = (phone && el.closest(".hud-sheet")) || el.closest(".dock-body");
  const behavior = reducedMotion() ? "auto" : "smooth";
  if (!box) {
    el.scrollIntoView({ block, behavior });
    return;
  }
  const place = () => {
    const r = el.getBoundingClientRect();
    const b = box.getBoundingClientRect();
    if (block === "nearest" && r.top >= b.top + offset && r.bottom <= b.bottom) return;
    const top = r.top - b.top + box.scrollTop - offset;
    box.scrollTo({ top: Math.max(0, top), behavior });
  };
  place();
  if (!follow || typeof ResizeObserver === "undefined") return;
  const seen = new WeakMap();
  const ro = new ResizeObserver((entries) => {
    // Only a real change of size moves the part (the first call reports every box once).
    let grew = false;
    for (const e of entries) {
      const h = e.contentRect.height;
      if (seen.has(e.target) && seen.get(e.target) !== h) grew = true;
      seen.set(e.target, h);
    }
    if (grew && el.isConnected) place();
  });
  for (const kid of box.children) ro.observe(kid);
  for (let p = el.parentElement; p && p !== box; p = p.parentElement) ro.observe(p);
  const events = ["wheel", "touchstart", "keydown", "pointerdown"];
  const stop = () => {
    ro.disconnect();
    clearTimeout(timer);
    for (const name of events) box.removeEventListener(name, stop);
  };
  const timer = setTimeout(stop, FOLLOW_MS);
  for (const name of events) box.addEventListener(name, stop, { passive: true });
}

/** The Why part to bring into view when the Why view opens ("why" for the drivers), or "". */
export const whyJump = signal("");

/**
 * One plain link at the end of an Answer section, to the view that says more about it. `part`
 * (Why only) names the part of Why to bring into view on arrival.
 */
export function NextLink({ href, part = "", testid = "", children }) {
  return html`<a class="pv-next" href=${href} data-testid=${testid || undefined}
      onClick=${() => {
        engage();
        whyJump.value = part;
      }}>
    <span>${children}</span><${Icon} name="chevronRight" size=${14} />
  </a>`;
}

/**
 * One reform's funnel as small bars, from the run's own steps (`explanation.funnels.<key>`):
 * each step's label, its middle (the engine's text) and a bar of its middle on the largest
 * middle of the same unit, so a step is never drawn bigger than it is and units never mix.
 */
export function MiniFunnel({ run, k }) {
  const steps = run?.explanation?.funnels?.[k]?.steps || [];
  const rows = steps.filter((s) => s?.shown?.p50 && Number.isFinite(Number(s.p50)));
  if (rows.length < 2) return null;
  const top = {};
  for (const s of rows) top[s.unit] = Math.max(top[s.unit] || 0, Number(s.p50));
  // The engine's labels may all end in the same scope, "(tod, 1/2 mile (rail) or …)": it is
  // said once, beside the card's title, instead of on every row.
  const tail = sharedTail(rows.map((s) => s.label?.text || ""));
  const scope = tail.replace(/^ \(/, "").replace(/\)$/, "").replace(/^[a-z_]+, /, "");
  return html`<section class="pv-card pv-funnel" data-testid="pv-funnel">
    <p class="pv-label">From lots to homes${scope && html`<span class="pv-funnel-scope" data-testid="pv-funnel-scope"> · ${scope}</span>`}</p>
    <ol class="pv-funnel-list">
      ${rows.map((s, i) => html`<li key=${s.ref || i} style=${`--i: ${i}`}>
        <span class="pv-funnel-name">${(s.label?.text || "").slice(0, (s.label?.text || "").length - tail.length)}</span>
        <span class="pv-funnel-value">${s.shown.p50}</span>
        <span class="pv-row-bar" aria-hidden="true"><span style=${`--w: ${Math.max(0.01, Number(s.p50) / (top[s.unit] || 1)).toFixed(4)}`}></span></span>
      </li>`)}
    </ol>
  </section>`;
}

/**
 * The five years as a small line: the run's yearly middles (`annual.package.state`) drawn on
 * their own scale, with the first and last year's engine text at the ends. Drawing only; the
 * words are the engine's.
 */
export function YearSpark({ run }) {
  const series = run?.annual?.package;
  const years = series?.years || [];
  const nums = years.map((_, i) => run?.explanation?.numbers?.[`annual.package.state.${i}`]);
  if (years.length < 2 || nums.some((n) => !n?.shown || !Number.isFinite(Number(n.p50)))) return null;
  const v = nums.map((n) => Number(n.p50));
  const lo = Math.min(0, ...v);
  const hi = Math.max(...v) || 1;
  const W = 280;
  const H = 44;
  const pts = v.map((x, i) => [(i / (v.length - 1)) * W, H - 4 - ((x - lo) / (hi - lo || 1)) * (H - 8)]);
  const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  return html`<section class="pv-card pv-spark" data-testid="pv-years">
    <p class="pv-label">By year, middle</p>
    <svg class="pv-spark-svg" viewBox=${`-4 0 ${W + 8} ${H}`} preserveAspectRatio="none" aria-hidden="true" focusable="false">
      <path class="pv-spark-area" d=${`${d} L${W},${H} L0,${H} Z`} />
      <path class="pv-spark-line" d=${d} pathLength="1" />
      ${pts.map(([x, y], i) => html`<circle class="pv-spark-dot" cx=${x.toFixed(1)} cy=${y.toFixed(1)} r="2.6" key=${i} />`)}
    </svg>
    <p class="pv-spark-ends"><span>${years[0]}: ${nums[0].shown.p50}</span><span>${years[years.length - 1]}: ${nums[nums.length - 1].shown.p50}</span></p>
  </section>`;
}

/**
 * Two or three small facts in a row: each a value (the engine's text, or an exported count
 * shown with `plain`) over a few plain words. `items`: [{key, value, label, title}].
 */
export function Facts({ items = [], testid = "" }) {
  const rows = items.filter((x) => x && x.value);
  if (!rows.length) return null;
  return html`<dl class="pv-facts" data-testid=${testid || undefined} style=${`--n: ${rows.length}`}>
    ${rows.map((x, i) => html`<div class="pv-fact" key=${x.key || i} data-fact=${x.key || undefined} title=${x.title || undefined}>
      <dt class="pv-fact-label">${x.label}</dt>
      <dd class="pv-fact-value">${x.value}</dd>
    </div>`)}
  </dl>`;
}

/** The run's yearly records of one series ("baseline" or "package"), or [] when any is missing. */
export function yearRecords(run, series) {
  const years = run?.annual?.[series]?.years || [];
  const recs = years.map((y, i) => {
    const n = run?.explanation?.numbers?.[`annual.${series}.state.${i}`];
    return n?.shown ? { year: String(y), p10: n.p10, p50: n.p50, p90: n.p90, shown: n.shown } : null;
  });
  return recs.length && recs.every(Boolean) ? recs : [];
}

/** The last full year of permits in the baseline card (`annual`: {year: count}), or null. */
function lastCount(card) {
  const rows = Object.entries(card?.annual || {})
    .map(([y, v]) => ({ year: y, v: Number(v) }))
    .filter((x) => Number.isFinite(x.v))
    .sort((a, b) => Number(a.year) - Number(b.year));
  return rows.at(-1) || null;
}

/** "93,800 homes a year" when every year has the same middle, else "421 to 818 homes". */
function perYear(recs) {
  if (!recs.length) return null;
  const same = recs.every((r) => r.shown.p50 === recs[0].shown.p50);
  return same
    ? { value: recs[0].shown.p50, label: "a year, middle" }
    : { value: `${recs[0].shown.p50} to ${recs.at(-1).shown.p50}`, label: `a year, ${recs[0].year} to ${recs.at(-1).year}` };
}

/**
 * The baseline's facts: the years it covers, its middle a year (the run's own yearly records)
 * and the permits of the last full year (the baseline card's count, rounded for display).
 */
export function baselineFacts(run, card) {
  const span = run?.explanation?.span || "";
  const recs = yearRecords(run, "baseline");
  const year = perYear(recs);
  const last = lastCount(card);
  return [
    span && { key: "span", value: span, label: recs.length ? `The ${recs.length} years counted` : "The years counted" },
    year && { key: "year", value: year.value, label: year.label === "a year, middle" ? "Each year, middle" : `Each year, ${year.label.replace("a year, ", "")}`, title: "The middle estimate for each year ahead" },
    last && { key: "last", value: `${plain(last.v)} homes`, label: `Permitted in ${last.year} (last full year)`, title: `Units authorized by building permits in ${last.year} (Census count)` },
  ];
}

/** Homes added's facts: the change from the baseline and the baseline (middles), the years. */
export function addedFacts(run) {
  const items = run?.explanation?.headline?.numbers || [];
  const pct = items.find((x) => x.key === "pct_change")?.shown;
  const base = items.find((x) => x.key === "baseline")?.shown;
  const span = run?.explanation?.span || "";
  const recs = yearRecords(run, "package");
  return [
    pct?.p50 && { key: "change", value: pct.p50, label: "More homes than the baseline, middle" },
    base?.p50 && { key: "baseline", value: base.p50, label: html`<${Term} id="baseline">Baseline<//> (no change), middle`, title: `Homes permitted under current law, range ${base.p10} to ${base.p90}` },
    span && { key: "span", value: span, label: recs.length ? `The ${recs.length} years counted` : "The years counted" },
  ];
}

/**
 * The baseline as columns: grey columns for the permits of the last full years (the baseline
 * card's counts), a hatched slot for a year with no full count yet, and purple columns for the
 * middle a year ahead with its likely range as a thin line. Labels sit in the key below, so
 * the columns stay clean in a narrow panel. Drawing only: every printed value is the count
 * (rounded with `plain`) or the engine's text.
 */
export function PermitYears({ run, card }) {
  const past = Object.entries(card?.annual || {})
    .map(([y, v]) => ({ year: y, v: Number(v) }))
    .filter((x) => Number.isFinite(x.v))
    .sort((a, b) => Number(a.year) - Number(b.year));
  const ahead = yearRecords(run, "baseline");
  if (!past.length || !ahead.length) return null;
  const gap = (card?.forecast_gap || []).map(String);
  const top = Math.max(...past.map((x) => x.v), ...ahead.map((x) => Number(x.p90) || 0)) || 1;
  const h = (v) => Math.max(0, Math.min(1, Number(v) / top)).toFixed(4);
  const lo = past.reduce((a, b) => (b.v < a.v ? b : a));
  const hi = past.reduce((a, b) => (b.v > a.v ? b : a));
  const year = perYear(ahead);
  const span = (rows) => (rows.length > 1 ? `${rows[0].year}–${rows.at(-1).year}` : rows[0]?.year || "");
  const summary = `Permitted ${span(past)}: ${past.map((x) => `${x.year} ${plain(x.v)}`).join(", ")}. Ahead ${span(ahead)}: ${year.value} ${year.label}, likely ${ahead[0].shown.p10} to ${ahead[0].shown.p90}.`;
  return html`<figure class="pv-card pv-years-chart" data-testid="pv-permit-years">
    <figcaption class="pv-label">Homes permitted each year</figcaption>
    <div class="py-plot" role="img" aria-label=${summary}>
      ${past.map((x) => html`<span class="py-col is-past" key=${`p${x.year}`} title=${`${x.year}: ${plain(x.v)} homes permitted`}>
        <span class="py-bar" style=${`--h: ${h(x.v)}`}></span></span>`)}
      ${gap.map((y) => html`<span class="py-col is-gap" key=${`g${y}`} title=${`${y}: no full-year count yet`}><span class="py-bar"></span></span>`)}
      ${ahead.map((x) => html`<span class="py-col is-ahead" key=${`a${x.year}`} title=${`${x.year}: middle ${x.shown.p50}, likely ${x.shown.p10} to ${x.shown.p90}`}>
        <span class="py-range" style=${`--lo: ${h(x.p10)}; --hi: ${h(x.p90)}`}></span>
        <span class="py-bar" style=${`--h: ${h(x.p50)}`}></span></span>`)}
    </div>
    <p class="py-axis" aria-hidden="true">
      <span style=${`--n: ${past.length}`}>${span(past)}</span>
      ${gap.length > 0 && html`<span style=${`--n: ${gap.length}`}></span>`}
      <span style=${`--n: ${ahead.length}`}>${span(ahead)}</span>
    </p>
    <ul class="py-key">
      <li class="is-past"><span class="py-swatch" aria-hidden="true"></span>
        <span>Permitted, ${span(past)}: <strong>${plain(lo.v)} to ${plain(hi.v)}</strong> a year</span></li>
      <li class="is-ahead"><span class="py-swatch" aria-hidden="true"></span>
        <span>Ahead, middle: <strong>${year.value}</strong> ${year.label.replace(", middle", "")}<span class="py-likely"> (range ${ahead[0].shown.p10} to ${ahead[0].shown.p90})</span></span></li>
      ${gap.length > 0 && html`<li class="is-gap"><span class="py-swatch" aria-hidden="true"></span><span>${gap.join(", ")}: no full count yet</span></li>`}
    </ul>
  </figure>`;
}

/**
 * The counties at the top of the map reply's first ranking (homes added with a reform on,
 * baseline homes with none), all in view: rank, name, the middle estimate and a bar on the
 * first county's middle, with the likely range in small type. Pressing one opens it, as a
 * click on the map does. `foot` sits under the list (the county table's button). With `state`,
 * a tiny map beside the title marks where the listed counties are.
 */
export function TopRanked({ map, onPick, n = 5, foot = null, state = "" }) {
  // Pointing at a row outlines its county on the map; the map's pointer lights the row.
  const box = useRef(null);
  useHotRows(box);
  const list = (map?.rankings || [])[0];
  if (map?.not_measured) {
    return html`<section class="pv-card pv-rank" data-testid="pv-top-counties" data-hidden="true">
      <p class="pv-label">Top counties</p>
      <p class="pv-value" data-testid="pv-counties-not-measured">${map.not_measured.word}</p>
      <p class="pv-sub">No county is ranked: ${map.not_measured.title} has no figure where it is not measured.</p>
      ${foot}
    </section>`;
  }
  const rows = (list?.rows || []).filter((r) => r.value?.shown).slice(0, n);
  if (!rows.length) return null;
  const max = Math.max(...rows.map((r) => Number(r.value.p50) || 0)) || 1;
  const rw = map?.reforms?.length ? "likely" : "range"; // the baseline's range is not called likely
  return html`<section class="pv-card pv-rank" data-testid="pv-top-counties" data-ranking=${list.id}>
    <div class="pv-rank-head">
      <div>
        <p class="pv-label">Top ${rows.length} of ${list.count} counties</p>
        <p class="pv-rank-what">${list.label}, middle estimate</p>
      </div>
      ${state && html`<${TinyMap} state=${state} marked=${rows.map((r) => r.fips)} w=${92} testid="tiny-map-top"
        label=${`Where the top ${rows.length} counties are: ${rows.map((r) => r.name).join(", ")}`} />`}
    </div>
    <ol class="pv-rank-list" ref=${box} onMouseLeave=${() => (hoveredCounty.value = "")}>
      ${rows.map((r, i) => html`<li key=${r.fips} data-fips=${r.fips} style=${`--i: ${i}`}>
        <button type="button" class="pv-rank-row" onClick=${() => onPick?.(r.fips)}
            onMouseEnter=${() => (hoveredCounty.value = r.fips)} onFocus=${() => (hoveredCounty.value = r.fips)}
            onBlur=${() => (hoveredCounty.value = "")}
            aria-label=${`${r.name}: ${r.value.shown.p50}, ${rw} ${r.value.shown.p10} to ${r.value.shown.p90}, ${r.rank_text}. Open the county`}>
          <span class="pv-rank-n" aria-hidden="true">${r.rank}</span>
          <span class="pv-rank-name">${r.name}</span>
          <span class="pv-rank-value">${r.value.shown.p50}</span>
          <span class="pv-rank-bar" aria-hidden="true"><span style=${`--w: ${Math.max(0.02, (Number(r.value.p50) || 0) / max).toFixed(4)}`}></span></span>
          ${r.value.shown.p10 !== r.value.shown.p90 && html`<span class="pv-rank-range">${rw} ${r.value.shown.p10} to ${r.value.shown.p90}</span>`}
        </button>
      </li>`)}
    </ol>
    ${foot}
  </section>`;
}

/**
 * The few sentences that matter, as short bullets: `items` are [{key, lead, text}], `lead` an
 * optional bold word or two before the sentence. Empty items are left out.
 */
export function KeyPoints({ title = "", items = [], testid = "" }) {
  const rows = items.filter((x) => x && x.text);
  if (!rows.length) return null;
  return html`<section class="pv-card pv-points" data-testid=${testid || undefined}>
    ${title && html`<p class="pv-label">${title}</p>`}
    <ul class="pv-point-list">
      ${rows.map((x) => html`<li key=${x.key || x.text}>${x.lead && html`<strong>${x.lead}</strong> `}${x.text}</li>`)}
    </ul>
  </section>`;
}
