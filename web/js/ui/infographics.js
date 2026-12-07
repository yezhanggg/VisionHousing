/**
 * The Results tab as a live infographic (screens/state.js), top to bottom:
 *
 *   `Headline`       the likely range and its middle (the engine's text; changed digits roll,
 *                    `Ticker`), a range bar that grows out from its middle mark the first time
 *                    it is seen and glides to a new range, and the evidence chip, which fades
 *                    in just after the bar.
 *   `PendingHead`    while a new scenario's reply is on its way: a skeleton of the headline's
 *                    last height under the running line, so nothing below it jumps.
 *   `ReformBars`     each reform switched on, run alone: a bar for its middle estimate and its
 *                    likely range in words. Bars grow one after another; a change of scale
 *                    (a reform switched on or off, a moved input) glides from the old widths;
 *                    values roll. A reform with no statewide range keeps the engine's word
 *                    ("Not measured") and a hatched, empty bar, never a 0.
 *   `PackageSteps`   two or more reforms: the engine's four steps (each alone added up, minus
 *                    lots counted twice, plus savings that feed another reform, together),
 *                    built left to right, each with its likely range and, when the reply has
 *                    them, its mean and the engine's note that means add and middles do not.
 *   `GrossNet`       a reform that removes homes (the reply's `gross_net.removed` above zero):
 *                    homes permitted, after homes removed, and homes removed (hatched), in
 *                    the glossary's short words; each record's own name is the tooltip and
 *                    the table twin's row name.
 *   `YearColumns`    two or more reforms: the package year by year (P50 columns with their
 *                    P10-P90 whiskers), rising one after another. One reform: its decision
 *                    view already shows its years.
 *   `EvidenceSlot`   an empty, height-reserved place for the evidence strip.
 *   `useTabFade`     a tab change: the old panel fades out over the new one.
 *
 * Nothing here computes a number that is shown. Every text is the engine's (`shown`,
 * `mean_shown`, record names); bar lengths only place the engine's values on a scale.
 * Motion keeps the shared rules (ui/motion.js): transform and opacity only, durations from
 * the tokens, nothing under reduced motion, at most 12 moving at once.
 */
import "../../css/infographics.css";
import { GLOSSARY } from "../content/glossary.js";
import { reformById } from "../content/reforms.js";
import { html, useEffect, useLayoutEffect, useRef } from "../lib/html.js";
import { RangeBar, scaleOf } from "./bits.js";
import { ChartFrame, YearBars } from "./charts.js";
import { GapMark } from "./gap.js";
import { dur, play, Skeleton, SPRING, Ticker } from "./motion.js";
import { hiddenView } from "./tod-status.js";
import { UnitLine } from "./panel.js";

/** The explained record of `ref` in a run (its `shown` texts), or null. */
const explained = (run, ref) => run?.explanation?.numbers?.[ref] || null;

/** "P10 to P90" in the engine's words, or "". */
const rangeText = (sh) => (sh?.p10 !== undefined && sh?.p90 !== undefined ? `${sh.p10} to ${sh.p90}` : "");

/** The last height of the headline per state, so a pending skeleton keeps its place. */
const headHeight = new Map();

/**
 * The headline: label, the likely range (live region), its middle, the range bar and the
 * evidence chip. `lead` is the engine's headline record ({key, shown, p10, p50, p90}).
 */
export function Headline({ lead, state, chip = null, span = "" }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const h = ref.current?.getBoundingClientRect().height;
    if (h) headHeight.set(state, h);
  });
  const added = lead.key === "added";
  const sh = lead.shown;
  const [lo, hi] = scaleOf([lead]);
  const label = added ? "Homes added, likely range" : "Baseline homes, middle estimate";
  return html`<div class="lead ig-head" ref=${ref} data-part="headline">
    <p class="lead-label">${label}</p>
    <p class="lead-number"><${Ticker} text=${added ? rangeText(sh) : sh.p50} live=${true} /></p>
    <p class="ig-mid" data-testid="headline-middle">${added ? "middle " : "likely "}<${Ticker} text=${added ? sh.p50 : rangeText(sh)} /></p>
    ${added && html`<${UnitLine} label=${lead.label?.text} span=${span} />`}
    <${RangeBar} label=${label} n=${lead} lo=${lo} hi=${hi} grow=${true} />
    ${chip && html`<span class="ig-chip">${chip}</span>`}
  </div>`;
}

/** While a new reply is on its way: the running line over a skeleton of the headline's height. */
export function PendingHead({ state, text }) {
  const h = headHeight.get(state);
  return html`<div class="ig-pending" data-part="pending" aria-busy="true">
    <p class="status-line is-loading" role="status" data-gap="working"><${GapMark} kind="working" />${text}</p>
    <${Skeleton} lines=${4} height=${h ? Math.max(48, Math.round(h) - 30) : 96} />
  </div>`;
}

/** Last widths of the reform bars per state, so the next scenario's bars glide from them. */
const lastBars = new Map();

/** Each reform switched on, run alone, as bars (middle estimate) with the likely range in words. */
export function ReformBars({ run, reforms, state }) {
  const items = reforms
    .map((k) => {
      const n = explained(run, `reform_results.${k}.added`);
      const off = hiddenView(run, k);
      const label = reformById(k)?.name || k;
      if (off) return { key: k, label, value: null, text: off.hidden_word || off.not_shown, hidden: true };
      return n?.shown ? { key: k, label, value: n.p50, text: rangeText(n.shown), hidden: false } : null;
    })
    .filter(Boolean);
  if (items.length < 2) return null;
  return html`<${Bars} items=${items} state=${state} />`;
}

function Bars({ items, state }) {
  const top = Math.max(0, ...items.map((x) => (Number.isFinite(x.value) ? x.value : 0)));
  const w = (x) => (top > 0 && Number.isFinite(x.value) ? Math.max(0, Math.min(1, x.value / top)) : 0);
  const before = useRef(lastBars.get(state) || null).current;
  useEffect(() => {
    lastBars.set(state, Object.fromEntries(items.map((x) => [x.key, w(x)])));
  });
  const rows = items.map((x) => [x.label, x.text]);
  return html`<${ChartFrame} title="Each reform alone: homes added" cols=${["Reform", "Likely range"]} rows=${rows}
      summary=${`Each reform alone: ${items.map((x) => `${x.label} ${x.text}`).join(", ")}.`}
      note="Bars show the middle estimate; the words give the likely range. Reforms that reach the same lots overlap, so these do not add up to the package."
      className="chart-hbars ig-bars">
    <ol class="hbars" data-part="by-reform">
      ${items.map((x, i) => {
        const was = before && Number.isFinite(before[x.key]) ? before[x.key] : null;
        return html`<li class=${`hbar ig-row ${was !== null ? "is-kept" : ""} ${x.hidden ? "is-hidden" : ""}`}
            key=${x.key} data-reform=${x.key}>
          <div class="hbar-btn">
            <span class="hbar-label">${x.label}</span>
            <span class=${`hbar-track ${x.hidden ? "is-hatched" : ""}`}>
              <span class="hbar-fill" style=${`--w: ${w(x).toFixed(4)}; --i: ${i}${was !== null ? `; --w0: ${was.toFixed(4)}` : ""}`}></span>
            </span>
            <span class="hbar-value" data-testid="reform-value"><${Ticker} text=${x.text} /></span>
          </div>
        </li>`;
      })}
    </ol>
  <//>`;
}

const SIGN = { start: "", minus: "−", plus: "+", total: "=" };

/**
 * How the package adds up: the engine's four steps (`explanation.waterfall.steps`). The drawing
 * places each step's mean (means add up, so the steps chain); with no means in the reply it
 * shows the ranges only, as a list.
 */
export function PackageSteps({ run }) {
  const w = run?.explanation?.waterfall;
  const steps = (w?.steps || []).filter((s) => s.shown);
  if (steps.length < 2) return null;
  const means = steps.every((s) => Number.isFinite(s.mean) && s.mean_shown);
  // Where each step's block sits, in mean units (the chain of means; drawing only).
  let level = 0;
  const blocks = steps.map((s) => {
    let a;
    let b;
    if (s.kind === "minus") {
      a = level - s.mean;
      b = level;
      level = a;
    } else if (s.kind === "plus") {
      a = level;
      b = level + s.mean;
      level = b;
    } else {
      a = 0;
      b = s.mean;
      level = b;
    }
    return { a: Math.min(a, b), b: Math.max(a, b) };
  });
  const top = Math.max(0, ...blocks.map((x) => x.b));
  const share = (v) => (top > 0 ? Math.max(0, Math.min(1, v / top)) : 0);
  const rows = steps.map((s) => [s.label.text, rangeText(s.shown), s.shown.p50 || "—", ...(means ? [s.mean_shown] : [])]);
  return html`<${ChartFrame} title="From each reform alone to all together"
      summary=${`${steps.map((s) => `${s.label.text} ${rangeText(s.shown)}`).join("; ")}.`}
      cols=${["Step", "Likely range", "Middle", ...(means ? ["Mean"] : [])]} rows=${rows} className="ig-steps">
    ${means &&
    html`<div class="ig-step-draw" aria-hidden="true" style=${`--n: ${steps.length}`}>
      ${steps.map((s, i) => {
        const lo = share(blocks[i].a);
        const h = Math.max(0.02, share(blocks[i].b) - lo);
        return html`<span class=${`ig-step-col is-${s.kind}`} style=${`--i: ${i}`}>
          <span class="ig-step-slot" style=${`--b: ${lo.toFixed(4)}; --h: ${h.toFixed(4)}`}><span class="ig-step-bar"></span></span>
        </span>`;
      })}
    </div>`}
    <ol class="ig-step-list" data-part="steps">
      ${steps.map(
        (s, i) => html`<li class=${`ig-step is-${s.kind}`} style=${`--i: ${i}`} data-ref=${s.ref}>
          <span class="ig-step-sign" aria-hidden="true">${SIGN[s.kind] || ""}</span>
          <span class="ig-step-label">${s.label.text}</span>
          <span class="ig-step-range" data-testid="step-range"><${Ticker} text=${rangeText(s.shown)} /></span>
          ${means && html`<span class="ig-step-mean">mean <${Ticker} text=${s.mean_shown} /></span>`}
        </li>`,
      )}
    </ol>
    ${means && w.text?.text && html`<p class="ig-step-note">${w.text.text}</p>`}
  <//>`;
}

/**
 * Homes authorized, net added homes and homes removed, for each reform on whose reply has
 * homes removed above zero (missing middle and transit-oriented density). Labels are the
 * records' own names; each bar is its record's middle estimate on one scale.
 */
export function GrossNet({ run, reforms }) {
  const parts = reforms
    .map((k) => {
      const gn = run?.reform_results?.[k]?.gross_net;
      if (!gn || !(gn.removed?.p50 > 0) || hiddenView(run, k)) return null;
      // The authorized record is the reform's headline record (same draws): its text is the headline's.
      const added = explained(run, `reform_results.${k}.added`);
      const auth = gn.authorized && added && gn.authorized.p50 === added.p50 ? { ...gn.authorized, shown: added.shown } : null;
      const net = explained(run, `reform_results.${k}.gross_net.net_stock`);
      const removed = explained(run, `reform_results.${k}.gross_net.removed`);
      // Short plain labels (glossary words); the record's own long name is the tooltip and
      // the table twin's row name.
      const rows = [
        auth && { id: "authorized", term: "permitted", long: gn.authorized.name, rec: auth },
        net && { id: "net", term: "after_removed", long: gn.net_stock.name, rec: net },
        removed && { id: "removed", term: "removed", long: gn.removed.name, rec: removed },
      ]
        .filter((r) => r && r.rec.shown)
        .map((r) => ({ ...r, label: GLOSSARY[r.term]?.term || r.long }));
      return rows.length >= 2 ? { key: k, rows } : null;
    })
    .filter(Boolean);
  if (!parts.length) return null;
  return html`${parts.map((p) => html`<${GrossNetChart} key=${p.key} part=${p} />`)}`;
}

function GrossNetChart({ part }) {
  const top = Math.max(0, ...part.rows.map((r) => r.rec.p50).filter(Number.isFinite));
  const w = (v) => (top > 0 && Number.isFinite(v) ? Math.max(0, Math.min(1, v / top)) : 0);
  const name = reformById(part.key)?.name || part.key;
  return html`<${ChartFrame} title=${name} className="chart-hbars ig-gross"
      summary=${`${name}: ${part.rows.map((r) => `${r.label} ${r.rec.shown.p50}`).join(", ")}.`}
      cols=${["Record", "Middle", "Likely range"]} rows=${part.rows.map((r) => [r.long, r.rec.shown.p50, rangeText(r.rec.shown)])}>
    <ol class="hbars" data-part="gross-net" data-reform=${part.key}>
      ${part.rows.map(
        (r, i) => html`<li class=${`hbar ig-gn is-${r.id}`} key=${r.id} data-row=${r.id}>
          <div class="hbar-btn">
            <span class="hbar-label" title=${r.long}>${r.label}</span>
            <span class=${`hbar-track ${r.id === "removed" ? "is-hatched" : ""}`}>
              <span class="hbar-fill" style=${`--w: ${w(r.rec.p50).toFixed(4)}; --i: ${i}`}></span>
            </span>
            <span class="hbar-value" data-testid="gn-value"><${Ticker} text=${r.rec.shown.p50} /><small class="ig-gn-range">${rangeText(r.rec.shown)}</small></span>
          </div>
        </li>`,
      )}
    </ol>
  <//>`;
}

/** The package year by year: P50 columns with their P10-P90 whiskers (two or more reforms). */
export function YearColumns({ run, reforms }) {
  if (reforms.length < 2) return null;
  const series = run?.annual?.package;
  const years = series?.years || [];
  if (!years.length || !series.state?.length) return null;
  const items = years.map((y, i) => {
    const n = explained(run, `annual.package.state.${i}`);
    return n?.shown ? { label: String(y), p10: n.p10, p50: n.p50, p90: n.p90, shown: n.shown } : null;
  });
  if (items.some((x) => !x)) return null;
  const note = [series.label, series.timing?.note].filter(Boolean).join(". ");
  return html`<div class="ig-years" data-part="years"><${YearBars} title="By year (middle, with the likely range)" items=${items} note=${note} /></div>`;
}

/** An empty place, its height kept, for the evidence strip (filled by another part). */
export function EvidenceSlot() {
  return html`<div class="ig-evidence" data-slot="evidence"></div>`;
}

/** A copy of `el` to fade out: no ids, out of the accessibility tree, not focusable. */
function ghostOf(el) {
  const g = el.cloneNode(true);
  g.removeAttribute("id");
  g.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id"));
  g.classList.add("ig-ghost");
  g.removeAttribute("role");
  g.setAttribute("aria-hidden", "true");
  g.setAttribute("inert", "");
  return g;
}

/**
 * Crossfade a tab change: `snap()` (call it just before the tab changes) copies the open
 * panel; after the new panel is drawn the copy sits over it and fades out (`--dur-fast`)
 * while the new one comes in. The copy is taken only on a tab change, never on every
 * render. `ref` is the box that holds the panels. Reduced motion: no copy, no fade.
 */
export function useTabFade(ref, tab) {
  const ghost = useRef(null);
  const api = useRef(null);
  if (!api.current) {
    api.current = {
      snap() {
        const box = ref.current;
        const open = box?.querySelector(":scope > [role=tabpanel]:not([hidden])");
        ghost.current = open && !document.hidden ? ghostOf(open) : null;
      },
    };
  }
  useLayoutEffect(() => {
    const g = ghost.current;
    ghost.current = null;
    const box = ref.current;
    const open = box?.querySelector(":scope > [role=tabpanel]:not([hidden])");
    if (!g || !box || !open) return;
    g.style.top = `${open.offsetTop}px`;
    box.appendChild(g);
    const out = play(g, [{ opacity: 1 }, { opacity: 0 }], { duration: dur("--dur-fast", 120), easing: SPRING.out, fill: "forwards" }, "opacity");
    if (!out) {
      g.remove();
      return;
    }
    out.finished.then(() => g.remove(), () => g.remove());
  }, [tab]);
  return api.current;
}
