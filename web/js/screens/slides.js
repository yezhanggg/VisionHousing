/**
 * The Slides view: a 16:9 deck of the current scenario, written by the
 * engine's explanation layer from one run (`explanation.slides`).
 *   - Each slide is drawn on a 960 x 540 logical frame that scales to the window.
 *   - Left / Right arrows (and Page Up / Page Down, Home / End) move; Esc goes back.
 *   - "Read as a page" shows the same slides as plain text in one column. A screen narrower
 *     than 600 px opens that way; the button turns the slides on.
 *   - Printing gives one slide per page (css/slides.css), which is how the slide PDF is made.
 *   - Every slide shows the scenario and state and the frozen-at date (the run's `as_of`) at
 *     its top right, and the disclaimer in its footer. The run id and the run's three
 *     fingerprints (code, data and assumptions) are not on screen: each printed slide's footer
 *     carries them (`.slide-ids`), and "Read as page" ends with them.
 * A reform run alone also gets its top-drivers slide (the run asks for the drivers).
 *   - Moving to another slide crossfades with a short move in the direction of travel. A
 *     slide shown for the first time plays its entry (ui/slide-face.js `useEntry`: the big
 *     range fades and rises, the bars grow from their middle marks, the sentences fade in);
 *     a slide shown before is at its final state at once. With reduced motion, in "Read as
 *     page" and in print every slide is at its final state.
 * The slide face itself is drawn by ui/slide-face.js, shared with the live Brief preview.
 */
import { deckOf } from "../content/slides.js";
import { stateName } from "../content/states.js";
import { learn, useRun } from "../lib/data.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, lastScreen, scenario, slideStart } from "../state/store.js";
import { Status } from "../ui/bits.js";
import { Icon } from "../ui/icons.js";
import { ScenarioActions } from "../ui/actions.js";
import { dur, play, SPRING } from "../ui/motion.js";
import { px, rangeOf, SlideFace, stampLine, stampFor, useEntry, withFigure } from "../ui/slide-face.js";

/**
 * The crossfade of one slide: `dir` is the direction of travel (1 forward, -1 back, 0 none).
 * The slide coming on fades in from that side; the one leaving fades out the other way, on
 * the same spot (`is-leaving` keeps it drawn until it has gone).
 */
function crossfade(el, dir, coming, moving) {
  moving.current?.finish();
  moving.current = null;
  if (!el || !dir) return;
  const shift = px("--slide-shift", 12);
  const opts = { duration: dur("--dur-slow", 320), easing: SPRING.out };
  if (coming) {
    moving.current = play(el, [{ opacity: 0, transform: `translateX(${dir * shift}px)` }, { opacity: 1, transform: "none" }], opts, "transform, opacity");
    return;
  }
  el.classList.add("is-leaving");
  const a = play(el, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateX(${-dir * shift}px)` }], opts, "transform, opacity");
  const done = () => {
    if (moving.current === a) moving.current = null;
    el.classList.remove("is-leaving");
  };
  if (!a) done();
  else {
    moving.current = a;
    a.addEventListener("finish", done);
    a.addEventListener("cancel", done);
  }
}

function Slide({ slide, index, total, current, stamp, deckKey, seen, dir, from }) {
  const ref = useRef(null);
  const moving = useRef(null);
  // The crossfade first (it is the one that must play), then, the first time the slide is
  // on show, its entry: the big range, the bars, the sentences.
  useLayoutEffect(() => {
    if (index === current) crossfade(ref.current, dir, true, moving);
    else if (index === from) crossfade(ref.current, dir, false, moving);
  }, [current]);
  useEntry(ref, { active: index === current, seen, key: deckKey });
  return html`<section ref=${ref} class=${`slide-frame ${index === current ? "" : "is-off"}`}
      aria-roledescription="slide" aria-label=${`Slide ${index + 1} of ${total}`}
      aria-hidden=${index === current ? undefined : "true"}>
    <${SlideFace} slide=${slide} index=${index} total=${total} stamp=${stamp} />
  </section>`;
}

function TextVersion({ deck, stamp }) {
  return html`<article class="slides-text">
    ${deck.map(
      (s, i) => html`<section class="slides-text-item">
        <p class="kicker">Slide ${i + 1} · ${s.kicker}</p>
        <h2>${s.title}</h2>
        ${s.big && html`<dl class="slides-text-stats"><div><dt>${s.big.label}</dt><dd><b class="fig">${s.big.text}</b>${s.big.middle ? html` (${withFigure(s.big.middle)})` : ""}</dd></div></dl>`}
        ${s.chart?.items?.length > 0 &&
        html`<ul>${s.chart.items.map((x) => html`<li>${x.label.text}: <b class="fig">${x.shown?.total_low !== undefined ? `${x.shown.total_low} / ${x.shown.total_high}` : rangeOf(x.shown)}</b></li>`)}</ul>`}
        ${s.body.map((b) => html`<p>${b}</p>`)}
        ${s.sources?.length > 0 &&
        html`<details class="slides-text-sources"><summary>Sources (${s.sources.length})</summary>
          <p>${s.sources.map((x) => x.citation).join("; ")}.</p></details>`}
      </section>`,
    )}
    <p class="slides-text-stamp">${stampLine(stamp)}</p>
  </article>`;
}

/**
 * Where the slides bar sits: "is-up" puts it in the top menu bar's row, its two groups left and
 * right of the bar's pill; "is-up is-compact" does the same with Read as page and Print as
 * icons; "" keeps it in a row of its own under the top bar (a narrow window, a phone). It goes
 * up only when both groups fit beside the pill, measured, so nothing ever covers the pill.
 */
function barMode(el) {
  const pill = document.querySelector(".site-bar .site-pill");
  if (!el || !pill || window.innerWidth < 768) return "";
  const side = document.documentElement.clientWidth / 2 - pill.offsetWidth / 2 - 16;
  let pick = "";
  for (const mode of ["is-up", "is-up is-compact"]) {
    el.className = `slides-bar ${mode}`;
    const pad = parseFloat(getComputedStyle(el).paddingLeft) || 0;
    const nav = el.querySelector(".slides-nav")?.offsetWidth || 0;
    const tools = el.querySelector(".slides-tools")?.offsetWidth || 0;
    if (pad + nav <= side && pad + tools <= side) {
      pick = mode;
      break;
    }
  }
  el.className = `slides-bar ${pick}`.trim();
  return pick;
}

/** Narrower than this, the slides open as a page. */
const NARROW = "(max-width: 599.98px)";

export function SlidesScreen() {
  const sc = scenario.value;
  const run = useRun(sc, { drivers: sc.reforms.length === 1 });
  useEffect(() => learn(run.data), [run.data]);
  const deck = deckOf(run.data);
  const stamp = stampFor(run.data, sc);
  const total = deck.length;
  const deckKey = stamp.run || `${stamp.code}${stamp.data}${stamp.assumptions}`;
  // A card in the Brief preview can open the deck at its slide.
  const [current, setCurrent] = useState(() => {
    const start = slideStart.value;
    slideStart.value = 0;
    return start;
  });
  // A narrow screen (a phone) opens as a page: a slide face that small cannot be read.
  const [asPage, setAsPage] = useState(() => window.matchMedia(NARROW).matches);
  const at = Math.max(0, Math.min(current, total - 1));
  // Slides shown before in this deck show their final state; the slide last on show gives the
  // direction of travel.
  const seen = useRef({ key: "", slides: new Set() });
  if (seen.current.key !== deckKey) seen.current = { key: deckKey, slides: new Set() };
  const was = useRef({ key: "", at: -1, view: false });
  const view = total > 0 && !asPage;
  const before = was.current;
  const dir = view && before.view && before.key === deckKey && before.at >= 0 && before.at !== at ? Math.sign(at - before.at) : 0;
  useLayoutEffect(() => {
    was.current = { key: deckKey, at, view };
    if (view) seen.current.slides.add(at);
  }, [at, deckKey, view]);

  // The bar's place (`barMode`), measured again when the window, the fonts or the words change.
  const bar = useRef(null);
  const [up, setUp] = useState("");
  useLayoutEffect(() => {
    const fit = () => {
      if (!bar.current) return;
      const mode = barMode(bar.current);
      setUp((m) => (m === mode ? m : mode));
    };
    fit();
    window.addEventListener("resize", fit);
    document.fonts?.ready?.then(fit);
    return () => window.removeEventListener("resize", fit);
  }, [asPage, total]);

  const back = () => {
    const s = lastScreen.value;
    location.hash = hrefFor(s.name, s.param, undefined, s.county);
  };

  // Layout effect: the keys work from the first frame, not after the next paint.
  useLayoutEffect(() => {
    const onKey = (e) => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
      const tag = (e.target?.tagName || "").toLowerCase();
      if (["input", "select", "textarea"].includes(tag)) return;
      if (e.target?.closest?.("[role=menu], .pop-panel, .mobile-menu")) return;
      const moves = { ArrowRight: 1, PageDown: 1, ArrowLeft: -1, PageUp: -1 };
      if (e.key in moves) {
        if (asPage) return;
        setCurrent((c) => Math.max(0, Math.min(total - 1, c + moves[e.key])));
      } else if (e.key === "Home" && !asPage) setCurrent(0);
      else if (e.key === "End" && !asPage) setCurrent(total - 1);
      else if (e.key === "Escape") back();
      else return;
      e.preventDefault();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [asPage, total]);

  return html`<main id="main" class=${`screen screen-slides${up ? " bar-up" : ""}`} tabindex="-1">
    <h1 class="visually-hidden">Slides: ${stateName(sc.state)}</h1>
    <div class=${`slides-bar ${up}`.trim()} ref=${bar} role="toolbar" aria-label="Slides">
      <div class="slides-nav">
        <button type="button" class="btn btn-quiet" onClick=${() => setCurrent(Math.max(0, at - 1))}
          disabled=${asPage || at === 0}><${Icon} name="chevronLeft" /><span>Previous</span></button>
        <span class="slides-count" aria-live="polite">${total ? (asPage ? `${total} slides` : `Slide ${at + 1} of ${total}`) : "No slides yet"}</span>
        <button type="button" class="btn btn-quiet" onClick=${() => setCurrent(Math.min(total - 1, at + 1))}
          disabled=${asPage || at >= total - 1}><span>Next</span><${Icon} name="chevronRight" /></button>
      </div>
      <div class="slides-tools">
        <button type="button" class="btn btn-quiet" aria-pressed=${asPage ? "true" : "false"}
          title="Read as page" onClick=${() => setAsPage(!asPage)}><${Icon} name="page" /><span class="slides-word">Read as page</span></button>
        <button type="button" class="btn btn-quiet" title="Print or PDF" onClick=${() => window.print()}>
          <${Icon} name="print" /><span class="slides-word">Print or PDF</span></button>
        <${ScenarioActions} slides=${false} />
        <button type="button" class="btn btn-quiet" onClick=${back}>
          <${Icon} name="close" /><span>Close</span><kbd>Esc</kbd></button>
      </div>
    </div>
    ${!run.data && html`<div class="page"><${Status} state=${run} what="the slides">Running the engine for the slides…<//></div>`}
    ${total > 0 &&
    (asPage
      ? html`<${TextVersion} deck=${deck} stamp=${stamp} />`
      : html`<div class="deck" aria-label="Slide deck">
          ${deck.map((s, i) => html`<${Slide} slide=${s} index=${i} total=${total} current=${at} stamp=${stamp}
            deckKey=${deckKey} seen=${seen.current.slides.has(i)} dir=${dir} from=${dir ? before.at : -1} />`)}
        </div>
        <p class="slides-hint visually-hidden">Use the Left and Right arrow keys to move, Esc to close.</p>`)}
  </main>`;
}
