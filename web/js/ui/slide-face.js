/**
 * One slide's face, drawn on the 960 x 540 logical frame (css/slides.css). The Slides view,
 * the live "Brief" preview in the side panels and the story (ui/story.js, a tall 9:16 card,
 * css/story.css) draw the same face, so they always agree.
 *
 * Every number on it is the engine's text from `explanation.slides`, on screen from the first
 * frame. `useEntry` plays a slide's entry when it comes on show (Slides view, story): the big
 * range fades and rises, each chart bar grows from its middle mark (a tornado bar from its
 * centre line) one row after another, and the sentences fade in one after another. Only
 * opacity and transform move; a slide seen before shows its final state at once, and so does
 * every slide with reduced motion asked for, in a hidden tab, and in print.
 *
 * The stamp (`stampFor`) carries what the run is: the state and scenario in words, the date
 * the law and data were frozen (the run's own `as_of`, as the engine prints it), the run id
 * and the code, data and assumptions fingerprints. On screen a slide shows only the scenario
 * and the frozen date (top right) and the disclaimer (footer); the run id and the three
 * fingerprints are printed (`.slide-ids`, print only) and listed under "Read as page".
 */
import { stampOf } from "../content/slides.js";
import { asOf } from "../lib/api.js";
import { BENCHMARKS, presetOf, runId, runKey } from "../lib/answers.js";
import { shortRun } from "../lib/ask-links.js";
import { shortHash } from "../lib/format.js";
import { html, useLayoutEffect } from "../lib/html.js";
import { scenarioWords } from "./actions.js";
import { RangeBar, scaleOf } from "./bits.js";
import { dur, play, reducedMotion, SPRING, STAGGER_STEPS } from "./motion.js";

/**
 * The stamp of a run for the scenario `sc`: the three fingerprints and the disclaimer
 * (`stampOf`), plus the frozen-at date, the run id and the scenario in words.
 */
export function stampFor(run, sc) {
  const base = stampOf(run);
  if (!run) return { ...base, asOf: "", run: "", where: "" };
  const id = run.hashes ? runId(run, runKey(sc.reforms || [], sc.overrides || {}, BENCHMARKS, presetOf(sc))) : "";
  return { ...base, asOf: asOf(run) || "", run: id, where: scenarioWords(sc) };
}

/** "Frozen <as of> · Code … · Data … · Assumptions …" (no date part when the run has none). */
export function stampText(stamp) {
  const frozen = stamp.asOf ? `Frozen ${stamp.asOf} · ` : "";
  return `${frozen}Code ${shortHash(stamp.code)} · Data ${shortHash(stamp.data)} · Assumptions ${shortHash(stamp.assumptions)}`;
}

/** The whole stamp line: scenario and state · frozen date and fingerprints · run id. */
export function stampLine(stamp) {
  return [stamp.where, stampText(stamp), stamp.run && `Run ${shortRun(stamp.run)}`].filter(Boolean).join(" · ");
}

/** A length token of css/slides.css in px (`--entry-rise`), or `fallback` (equal to it). */
export function px(name, fallback) {
  try {
    const v = parseFloat(getComputedStyle(document.documentElement).getPropertyValue(name));
    if (Number.isFinite(v)) return v;
  } catch {
    /* no document: use the fallback */
  }
  return fallback;
}

/**
 * The engine's text with its first number wrapped as a result figure (`.fig`, the figure
 * colour): "Middle estimate 126,000" -> "Middle estimate " + <b>126,000</b>. Only markup is
 * added; the words and the number stay exactly the engine's.
 */
const FIRST_NUMBER = /^(.*?)([\u2212+-]?\$?\d[\d,.]*(?:%| ?(?:homes|lots|units))?)(.*)$/s;
export function withFigure(text) {
  const m = FIRST_NUMBER.exec(text || "");
  if (!m) return text;
  return html`${m[1]}<b class="fig">${m[2]}</b>${m[3]}`;
}

/**
 * A slide's sources as one line: the first `n` and how many more ("A; B; and 3 more"), with
 * the whole list as its tooltip ("Read as page" holds them all under a closed "Sources (n)").
 * The story keeps 3 and sets its own tooltip (ui/story.js `useFit`).
 */
function sourcesLine(srcs, n) {
  const all = srcs.map((s) => s.citation);
  const shown = `Sources: ${all.slice(0, n).join("; ")}${all.length > n ? `; and ${all.length - n} more` : ""}.`;
  return { shown, all: `Sources: ${all.join("; ")}.` };
}

/** Characters of sentences above which a 16:9 slide sets them smaller (css/slides.css `data-dense`). */
const DENSE_1 = 300;
const DENSE_2 = 460;

/** The most body sentences that fade in one after another; later ones are there at once. */
const SENTENCE_STEPS = 5;

/**
 * Play one slide's entry on `el` (all reads first, then the animations). Returns the
 * animations started (the motion budget may start fewer: the rest show their final state).
 */
function enter(el) {
  const t = {
    big: dur("--dur-panel", 420),
    bar: dur("--dur-bar", 520),
    lag: dur("--dur-fast", 120),
    step: dur("--dur-stagger", 60),
    line: dur("--dur-line", 90),
    fade: dur("--dur-slow", 320),
    rise: px("--entry-rise", 8),
  };
  const big = el.querySelector(".slide-big");
  // Each bar grows from its middle mark: `scale` from 0 with the box moved onto the mark
  // (`translate`), both on the same curve, so the band's ends leave the mark together.
  const bars = [...el.querySelectorAll(".slide-chart-row")].flatMap((row, i) => {
    const band = row.querySelector(".range-band, .tornado-band");
    if (!band) return [];
    const mark = row.querySelector(".range-mid, .tornado-mid");
    let at;
    if (band.classList.contains("is-tf")) {
      // A band placed by transform spans its whole track: the mark's share of the track.
      at = `${parseFloat(mark?.style.getPropertyValue("--x")) || 0}%`;
    } else {
      at = `${mark ? mark.offsetLeft + mark.offsetWidth / 2 - band.offsetLeft : band.offsetWidth / 2}px`;
    }
    return [{ band, at, delay: t.lag + Math.min(i, STAGGER_STEPS) * t.step }];
  });
  const lines = [...el.querySelectorAll(".slide-text, .slide-bullets li")].slice(0, SENTENCE_STEPS);
  const opts = (duration, delay, easing = SPRING.out) => ({ duration, delay, easing, fill: "backwards" });
  const out = [];
  if (big) {
    out.push(
      play(big, [{ opacity: 0, transform: `translateY(${t.rise}px)` }, { opacity: 1, transform: "none" }], opts(t.big, 0), "transform, opacity"),
    );
  }
  for (const b of bars) {
    out.push(
      play(b.band, [{ scale: "0 1", translate: `${b.at} 0` }, { scale: "1 1", translate: "0 0" }], opts(t.bar, b.delay), "scale, translate"),
    );
  }
  lines.forEach((ln, i) => {
    out.push(play(ln, [{ opacity: 0 }, { opacity: 1 }], opts(t.fade, (i + 1) * t.line, "ease"), "opacity"));
  });
  return out.filter(Boolean);
}

/**
 * Play the entry of the slide in `ref` when `active` turns true (and again when `key`, the
 * deck, changes), unless `seen` (a slide shown before plays nothing: final state). Leaving
 * the slide ends its entry at once.
 */
export function useEntry(ref, { active = true, seen = false, key = "" } = {}) {
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || !active || seen || reducedMotion()) return undefined;
    const anims = enter(el);
    return () => anims.forEach((a) => a.finish());
  }, [active, key]);
}

export function rangeOf(sh) {
  if (!sh) return "";
  if (sh.p10 !== undefined) return `${sh.p10} to ${sh.p90}`;
  return sh.value || "";
}

function Chart({ chart }) {
  if (!chart?.items?.length) return null;
  if (chart.type === "tornado") {
    const vals = chart.items.flatMap((x) => [x.total_low, x.total_high]).concat([chart.center]);
    const lo = Math.min(0, ...vals);
    const hi = Math.max(0, ...vals);
    const at = (v) => `${(100 * (v - lo)) / (hi - lo || 1)}%`;
    return html`<ol class="slide-chart">
      ${chart.items.map((x, i) => {
        const a = Math.min(x.total_low, x.total_high);
        const b = Math.max(x.total_low, x.total_high);
        return html`<li class="slide-chart-row" style=${`--i: ${i + 3}`}>
          <span class="slide-chart-label" title=${x.label.text}>${x.label.text}</span>
          <span class="tornado-bar"><span class="tornado-band" style=${`left: ${at(a)}; width: calc(${at(b)} - ${at(a)})`}></span>
            <span class="tornado-mid" style=${`left: ${at(chart.center)}`}></span></span>
          <span class="slide-chart-value" data-count="">${`${x.shown.total_low} / ${x.shown.total_high}`}</span>
        </li>`;
      })}
    </ol>`;
  }
  const ranged = chart.items.filter((x) => x.shown?.p10 !== undefined);
  const scales = {};
  for (const u of new Set(ranged.map((x) => x.unit))) scales[u] = scaleOf(ranged.filter((x) => x.unit === u));
  return html`<ol class="slide-chart">
    ${chart.items.slice(0, 7).map(
      (x, i) => html`<li class="slide-chart-row" style=${`--i: ${i + 3}`}>
        <span class="slide-chart-label" title=${x.label.text}>${x.label.text}</span>
        ${x.shown?.p10 !== undefined
          ? html`<${RangeBar} label=${x.label.text} n=${x} lo=${scales[x.unit]?.[0]} hi=${scales[x.unit]?.[1]} />`
          : html`<span></span>`}
        <span class="slide-chart-value" data-count="">${rangeOf(x.shown)}</span>
      </li>`,
    )}
  </ol>`;
}

/**
 * The `.slide` block of one slide: kicker (with the scenario and frozen date beside it), title,
 * big range with its label and middle estimate, sentences, chart, one sources line, footer.
 * `layout="story"` draws the same parts stacked in a tall card (ui/story.js), without the
 * footer: the story keeps one page counter and its own one-line footer, pinned under the page.
 */
export function SlideFace({ slide, index, total, stamp, layout = "" }) {
  const srcs = slide.sources || [];
  const story = layout === "story";
  const src = srcs.length > 0 ? sourcesLine(srcs, story ? 3 : 2) : null;
  // The disclaimer goes in the footer of every slide, so the body keeps the findings.
  const body = slide.body.filter((b) => b !== stamp.disclaimer);
  const rows = slide.chart?.items?.length || 0;
  const meta = [stamp.where, stamp.asOf && `Frozen ${stamp.asOf}`].filter(Boolean).join(" · ");
  const texts = body.slice(0, 2).map((b, i) => html`<p class="slide-text" style=${`--i: ${i + 3}`}>${b}</p>`);
  // Long sentences set a smaller size, so a 16:9 slide does not run out of room.
  const words = slide.kind === "limits" ? 0 : body.slice(0, 2).join(" ").length;
  const dense = story ? undefined : words > DENSE_2 ? "2" : words > DENSE_1 ? "1" : undefined;
  return html`<div class=${`slide slide--${slide.kind}${layout ? ` slide--${layout}` : ""}`} data-rows=${!story && rows ? rows : undefined} data-dense=${dense}>
    ${story
      ? html`<p class="slide-kicker" style="--i: 0">${slide.kicker}</p>`
      : html`<div class="slide-top">
          <p class="slide-kicker" style="--i: 0">${slide.kicker}</p>
          ${meta && html`<p class="slide-meta">${meta}</p>`}
        </div>`}
    <h2 class="slide-title" style="--i: 1">${slide.title}</h2>
    <div class="slide-main slide-split">
      <div class="slide-left">
        ${slide.big &&
        html`<div class="slide-big" style="--i: 2">
          <span class="slide-big-value" data-count="">${slide.big.text}</span>
          <span class="slide-stat-label">${slide.big.label}</span>
          ${slide.big.middle && html`<span class="slide-stat-label slide-mid">${withFigure(slide.big.middle)}</span>`}
        </div>`}
        ${slide.kind === "limits"
          ? html`<ul class="slide-bullets">${body.map((b, i) => html`<li style=${`--i: ${i + 2}`}>${b}</li>`)}</ul>`
          : story
            ? texts
            : texts.length > 0 && html`<div class="slide-words">${texts}</div>`}
      </div>
      ${slide.chart && html`<div class="slide-right"><${Chart} chart=${slide.chart} /></div>`}
    </div>
    ${src && html`<p class="slide-sources" title=${story ? undefined : src.all}>${src.shown}</p>`}
    ${!story &&
    html`<footer class="slide-foot">
      <span class="slide-say">VisionHousing${stamp.disclaimer ? ` · ${stamp.disclaimer}` : ""}</span>
      <span class="slide-n">${index + 1} / ${total}</span>
      <span class="slide-ids">${stampLine({ ...stamp, where: "", asOf: "" })}</span>
    </footer>`}
  </div>`;
}
