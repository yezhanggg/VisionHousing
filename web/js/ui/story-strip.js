/**
 * "5 The story", the last section of the right panel's Preview (State, Reform and Compare):
 * the scenario's slide deck as one strip of small slides, so the story that "Present" plays
 * can be seen at a glance under the answer.
 *
 *   - The slides are the engine's own deck for the scenario on screen (`deckOf` in
 *     content/slides.js, from `explanation.slides` of the same run the story plays: with the
 *     top drivers for a reform alone), drawn small by the shared slide face (ui/slide-face.js).
 *     No number is made here. While the top drivers are still on their way (the local app runs
 *     them apart), the strip shows the deck without them, and the slide joins when it comes.
 *   - Pressing a slide opens the story in the right panel at that slide (`storyStart` names it
 *     by kind and place, `slideRefs`), with the map still in view. Esc or x brings the results
 *     back with focus on the same slide. "Open the full slides" opens the 16:9 Slides screen.
 *   - The strip scrolls sideways and stops at each slide. Under it, thin bars (the story's own
 *     progress bars, in small) light up for the slides in view, between two arrow buttons that
 *     move it one slide at a time (on a phone a swipe does, and the arrows are left out).
 *   - The small slides are still pictures: nothing in them moves, and with reduced motion the
 *     strip scrolls without gliding. The section is left out of print.
 */
import "../../css/story-strip.css";
import { deckOf, slideRefs } from "../content/slides.js";
import { useRun } from "../lib/data.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, storyOpen, storyStart } from "../state/store.js";
import { viewScenario } from "./actions.js";
import { Icon } from "./icons.js";
import { reducedMotion } from "./motion.js";
import { PanelHead } from "./panel.js";
import { SlideFace, stampFor } from "./slide-face.js";

/** A slide's kind in one or two words, over its title in the strip. */
export const KIND_WORDS = {
  summary: "Summary",
  compare: "Each alone",
  reform: "Reform",
  drivers: "Drivers",
  package: "Together",
  limits: "Limits",
};

/** How much of a slide must show for it to count as in view (its bar lights up). */
const IN_VIEW = 0.6;

/** The slides in view of the strip `el`: the first and the last index (0, 0 when none). */
function inView(el) {
  const box = el.getBoundingClientRect();
  let first = -1;
  let last = -1;
  [...el.children].forEach((item, i) => {
    const r = item.getBoundingClientRect();
    const shown = Math.min(r.right, box.right) - Math.max(r.left, box.left);
    if (r.width > 0 && shown >= r.width * IN_VIEW) {
      if (first < 0) first = i;
      last = i;
    }
  });
  return first < 0 ? { first: 0, last: 0 } : { first, last };
}

export function StoryStrip() {
  const sc = viewScenario();
  const one = sc.reforms.length === 1;
  // The same run the story plays: the panel's own run (already loaded), and for a reform alone
  // the run with its top drivers, asked for once the first is here.
  const plain = useRun(sc);
  const full = useRun(sc, { drivers: true, skip: !one || !plain.data });
  const data = (one && full.data) || plain.data;
  const deck = deckOf(data);
  const refs = slideRefs(deck);
  const stamp = stampFor(data, sc);
  const total = deck.length;
  const reel = useRef(null);
  const frame = useRef(0);
  const [view, setView] = useState({ first: 0, last: 0 });

  const measure = () => {
    frame.current = 0;
    const el = reel.current;
    if (!el) return;
    const now = inView(el);
    setView((v) => (v.first === now.first && v.last === now.last ? v : now));
  };
  const onScroll = () => {
    if (!frame.current) frame.current = requestAnimationFrame(measure);
  };
  useLayoutEffect(measure, [total]);
  useEffect(() => {
    const el = reel.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(onScroll);
    ro.observe(el);
    return () => {
      ro.disconnect();
      if (frame.current) cancelAnimationFrame(frame.current);
      frame.current = 0;
    };
  }, []);

  if (!total) return null;

  /** Move the strip one slide back (-1) or on (1). */
  const step = (dir) => {
    const el = reel.current;
    const to = el?.children[Math.max(0, Math.min(total - 1, (dir > 0 ? view.last : view.first) + dir))];
    if (!to) return;
    const left = to.offsetLeft - el.firstElementChild.offsetLeft;
    el.scrollTo({ left, behavior: reducedMotion() ? "auto" : "smooth" });
  };
  /** Present from slide `i`: the story opens in the right panel at that slide. */
  const open = (e, i) => {
    storyStart.value = refs[i];
    storyOpen.value = e.currentTarget;
  };

  return html`<${PanelHead} of="story"><span class="ss-count" data-testid="story-strip-count">${total} slides</span><//>
    <p class="ss-hint">The same numbers as above, as slides. Press one to present from there.</p>
    <div class="ss" data-testid="story-strip">
      <ol class="ss-reel" ref=${reel} onScroll=${onScroll} aria-label="The slides of this scenario">
        ${deck.map((s, i) => {
          const ref = refs[i];
          const kind = KIND_WORDS[s.kind] || "";
          return html`<li class="ss-item" key=${`${ref.kind}-${ref.nth}`} data-kind=${s.kind}>
            <div class="ss-frame" aria-hidden="true">
              <${SlideFace} slide=${s} index=${i} total=${total} stamp=${stamp} />
              <span class="ss-play"><${Icon} name="play" size=${14} /></span>
            </div>
            <p class="ss-cap" aria-hidden="true">
              <span class="ss-num">${i + 1}</span>${kind && html`<span class="ss-kind">${kind}</span>`}
            </p>
            <p class="ss-title" aria-hidden="true">${s.title}</p>
            <button type="button" class="ss-slide" data-testid="story-strip-slide" data-story-back=${`ss-${ref.kind}-${ref.nth}`}
              aria-label=${`Present from slide ${i + 1} of ${total}${kind ? `, ${kind}` : ""}: ${s.title}`}
              onClick=${(e) => open(e, i)}></button>
          </li>`;
        })}
      </ol>
      <div class="ss-nav">
        <button type="button" class="ss-arrow" onClick=${() => step(-1)} disabled=${view.first <= 0}
            data-testid="story-strip-back" title="Earlier slides">
          <${Icon} name="chevronLeft" size=${16} /><span class="visually-hidden">Earlier slides</span></button>
        <div class="ss-bars" aria-hidden="true">
          ${deck.map((_, i) => html`<span class=${`ss-bar ${i >= view.first && i <= view.last ? "is-in" : ""}`}></span>`)}
        </div>
        <button type="button" class="ss-arrow" onClick=${() => step(1)} disabled=${view.last >= total - 1}
            data-testid="story-strip-next" title="Later slides">
          <${Icon} name="chevronRight" size=${16} /><span class="visually-hidden">Later slides</span></button>
      </div>
      <a class="ss-link" href=${hrefFor("slides", "", sc)} data-testid="story-strip-slides">
        <${Icon} name="slides" size=${15} /><span>Open the full slides</span></a>
    </div>`;
}
