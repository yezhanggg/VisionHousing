/**
 * The story: the results of the scenario on screen as a few tall pages, one after another,
 * like a phone story. "Present", in the right panel's header, opens it INSIDE the right
 * panel: the story takes the place of the results, and the map stays in view beside it.
 *
 *   - In Preview it is a narrow, tall page; in Expanded it uses the wide panel. The page is
 *     set as readable text (sized to the panel's width, never smaller than body text on a
 *     phone) and scrolls on its own between the pinned top (thin progress bars, one page
 *     counter, close) and the pinned bottom (a one-line footer, Back and Next), so nothing is
 *     cut off or runs into the next part.
 *   - Forward: a click or tap on the right half of the page, the Right arrow or Space.
 *     Back: a click or tap on the left half, or the Left arrow. On a touch screen a swipe
 *     left or right does the same. It never moves on by itself.
 *   - Esc or the close button (x) goes back to the results, and focus to the Present button.
 *   - The last page offers "Open the full slides" and "Download the brief".
 *   - With reduced motion asked for, pages change with no transition.
 *
 * The pages are the engine's own slide deck for the scenario on screen (`deckOf` in
 * content/slides.js, from `explanation.slides`), drawn by the shared slide face
 * (ui/slide-face.js) in its tall "story" layout. No number is made here. The 16:9 Slides
 * screen stays for printing and the PDF.
 */
import "../../css/story.css";
import { deckOf, stampOf } from "../content/slides.js";
import { learn, useRun } from "../lib/data.js";
import { openBrief } from "../lib/exports.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, scenario, storyOpen } from "../state/store.js";
import { scenarioWords, viewScenario } from "./actions.js";
import { Status } from "./bits.js";
import { Icon } from "./icons.js";
import { SlideFace, stampText } from "./slide-face.js";

/** The right panel's "Present" button: opens the story of the scenario on screen. */
export function PresentButton() {
  return html`<button type="button" class="btn btn-primary btn-xs ra-btn ra-present" data-testid="present-button"
      title="Present the results as a story, one page at a time"
      onClick=${(e) => (storyOpen.value = e.currentTarget)}>
    <${Icon} name="present" size=${15} /><span>Present</span>
  </button>`;
}

const SWIPE = 40;

export function Story() {
  void scenario.value;
  const sc = viewScenario();
  const run = useRun(sc, { drivers: sc.reforms.length === 1 });
  useEffect(() => learn(run.data), [run.data]);
  const deck = deckOf(run.data);
  const stamp = stampOf(run.data);
  const total = deck.length;
  const [at, setAt] = useState(0);
  const page = Math.max(0, Math.min(at, total - 1));
  const box = useRef(null);
  const closeBtn = useRef(null);
  const touch = useRef(null);
  const opener = useRef(storyOpen.peek());

  const go = (step) => setAt((n) => Math.max(0, Math.min(total - 1, n + step)));
  const close = () => {
    const back = opener.current;
    storyOpen.value = null;
    requestAnimationFrame(() => {
      if (back?.isConnected) back.focus({ preventScroll: true });
      else document.querySelector('[data-testid="present-button"]')?.focus({ preventScroll: true });
    });
  };

  // Focus the story itself when it opens (not a button, so Space moves on); keys work from
  // the first frame.
  useLayoutEffect(() => {
    box.current?.focus({ preventScroll: true });
  }, []);
  useLayoutEffect(() => {
    const onKey = (e) => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      // Keys belong to the story only while focus is in it or on nothing in particular.
      const away = e.target && e.target !== document.body && !box.current?.contains(e.target);
      if (away && !e.target.closest?.('[data-testid="present-button"]')) return;
      if (e.key === "Escape") close();
      else if (e.key === "ArrowRight" || (e.key === " " && !e.target?.closest?.(".story-end, .story-close, .story-step"))) go(1);
      else if (e.key === "ArrowLeft") go(-1);
      else return;
      e.preventDefault();
      e.stopPropagation();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [total]);

  const onCardClick = (e) => {
    if (e.target.closest("a, button")) return;
    const r = e.currentTarget.getBoundingClientRect();
    go(e.clientX - r.left < r.width / 2 ? -1 : 1);
  };
  const onTouchStart = (e) => {
    const t = e.touches[0];
    touch.current = t ? { x: t.clientX, y: t.clientY } : null;
  };
  const onTouchEnd = (e) => {
    const s = touch.current;
    touch.current = null;
    const t = e.changedTouches[0];
    if (!s || !t) return;
    const dx = t.clientX - s.x;
    if (Math.abs(dx) > SWIPE && Math.abs(dx) > Math.abs(t.clientY - s.y)) {
      e.preventDefault();
      go(dx < 0 ? 1 : -1);
    }
  };

  const last = total > 0 && page === total - 1;
  return html`<section class="story" aria-label=${`Story: ${scenarioWords(sc)}`} ref=${box}
      tabindex="-1" data-testid="story">
    <div class="story-card">
      <div class="story-bars" aria-hidden="true">
        ${deck.map((_, i) => html`<span class=${`story-bar ${i < page ? "is-done" : i === page ? "is-now" : ""}`}></span>`)}
      </div>
      <div class="story-top">
        <p class="story-count" aria-live="polite" data-testid="story-count">${total ? `Page ${page + 1} of ${total}` : "Getting the pages ready"}</p>
        <button type="button" class="story-close" ref=${closeBtn} onClick=${close} title="Back to the results (Esc)">
          <${Icon} name="close" size=${18} /><span class="visually-hidden">Close the story</span>
        </button>
      </div>
      <div class="story-page" onClick=${onCardClick} onTouchStart=${onTouchStart} onTouchEnd=${onTouchEnd}>
        ${!run.data && html`<div class="story-wait"><${Status} state=${run} what="the story">Running the engine for the story…<//></div>`}
        ${total > 0 && html`<div class="story-face" key=${page} data-testid="story-face">
          <${SlideFace} slide=${deck[page]} index=${page} total=${total} stamp=${stamp} layout="story" />
          ${last && html`<div class="story-end" data-testid="story-end">
            <a class="btn btn-primary btn-xs" href=${hrefFor("slides", "", sc)} onClick=${() => (storyOpen.value = null)}>
              <${Icon} name="slides" size=${15} /><span>Open the full slides</span></a>
            <button type="button" class="btn btn-quiet btn-xs" onClick=${() => openBrief(sc)}>
              <${Icon} name="download" size=${15} /><span>Download the brief</span></button>
          </div>`}
        </div>`}
      </div>
      ${total > 0 && html`<p class="story-foot" data-testid="story-foot" title=${`VisionHousing · ${stamp.disclaimer ? `${stamp.disclaimer} · ` : ""}${stampText(stamp)}`}>
        ${stamp.disclaimer || "VisionHousing"}</p>`}
      <div class="story-nav">
        <button type="button" class="story-step" onClick=${() => go(-1)} disabled=${page === 0} data-testid="story-back">
          <${Icon} name="chevronLeft" size=${16} /><span>Back</span></button>
        <button type="button" class="story-step" onClick=${() => go(1)} disabled=${!total || last} data-testid="story-next">
          <span>Next</span><${Icon} name="chevronRight" size=${16} /></button>
      </div>
    </div>
  </section>`;
}
