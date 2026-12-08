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
 *     Back: a click or tap on the left half, or the Left arrow. On a touch screen the page
 *     follows the finger and, let go past 40 px, the next (or previous) page snaps in.
 *     It never moves on by itself.
 *   - Esc or the close button (x) goes back to the results, and focus to the Present button
 *     (or to the slide in "5 The story" that opened it).
 *   - A slide pressed in "5 The story" (ui/story-strip.js) opens the story at that slide
 *     (`storyStart`); Present opens it at page 1.
 *   - The last page offers "Open the full slides" and "Download the brief".
 *   - Motion: going forward the new page slides in from the right and fades in (back: from
 *     the left), and the current progress bar fills; a page shown for the first time plays its
 *     entry (ui/slide-face.js `useEntry`: the big range, then the bars, then the sentences);
 *     a page shown before is at its final state at once. With reduced motion asked for
 *     nothing moves. Focus never moves because something animated.
 *   - Under each page: the scenario and state, the frozen-at date, the run id and the
 *     fingerprints (`stampLine`).
 *
 * The pages are the engine's own slide deck for the scenario on screen (`deckOf` in
 * content/slides.js, from `explanation.slides`), drawn by the shared slide face
 * (ui/slide-face.js) in its tall "story" layout. No number is made here. The 16:9 Slides
 * screen stays for printing and the PDF.
 */
import "../../css/story.css";
import { deckOf, pageOf } from "../content/slides.js";
import { learn, useRun } from "../lib/data.js";
import { openBrief } from "../lib/exports.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, scenario, storyOpen, storyStart } from "../state/store.js";
import { scenarioWords, viewScenario } from "./actions.js";
import { Status } from "./bits.js";
import { Icon } from "./icons.js";
import { dur, play, reducedMotion, SPRING } from "./motion.js";
import { px, SlideFace, stampFor, stampLine, useEntry } from "./slide-face.js";

/** The story's own tab stops, and whether it covers the screen (its box as wide as the window). */
const STOPS = 'a[href], button, [tabindex]:not([tabindex="-1"])';
const covers = (el) => el.getBoundingClientRect().width >= window.innerWidth - 2;

/** The right panel's "Present" button: opens the story of the scenario on screen. */
export function PresentButton() {
  return html`<button type="button" class="btn btn-primary btn-xs ra-btn ra-present" data-testid="present-button"
      title="Present the results as a story, one page at a time"
      onClick=${(e) => (storyOpen.value = e.currentTarget)}>
    <${Icon} name="present" size=${15} /><span>Present</span>
  </button>`;
}

const SWIPE = 40;

/** One page: the slide face, its stamp line and (last page) the ways on. */
function StoryFace({ slide, index, total, stamp, seen, deckKey, faceRef, onShow, children }) {
  // The page's own move first (it is the one that must play), then its entry.
  useLayoutEffect(() => onShow(faceRef.current), []);
  useEntry(faceRef, { active: true, seen, key: deckKey });
  return html`<div class="story-face" ref=${faceRef} data-testid="story-face">
    <${SlideFace} slide=${slide} index=${index} total=${total} stamp=${stamp} layout="story" />
    <p class="story-stamp" data-testid="story-stamp">${stampLine(stamp)}</p>
    ${children}
  </div>`;
}

export function Story() {
  void scenario.value;
  const sc = viewScenario();
  const run = useRun(sc, { drivers: sc.reforms.length === 1 });
  useEffect(() => learn(run.data), [run.data]);
  const deck = deckOf(run.data);
  const stamp = stampFor(run.data, sc);
  const total = deck.length;
  const deckKey = stamp.run || `${stamp.code}${stamp.data}${stamp.assumptions}`;
  // A slide pressed in "5 The story" (ui/story-strip.js) opens the story at that slide: it
  // names it by kind and place (`storyStart`), read once here. It holds for the first deck the
  // story shows; another scenario's deck starts at its first page.
  const asked = useRef(storyStart.peek());
  const askedDeck = useRef("");
  useEffect(() => {
    storyStart.value = null;
  }, []);
  if (asked.current && total > 0 && !askedDeck.current) askedDeck.current = deckKey;
  const startAt = askedDeck.current === deckKey ? pageOf(deck, asked.current) : 0;
  // The page on show, for one deck.
  const [pos, setPos] = useState({ key: "", at: 0 });
  const page = Math.max(0, Math.min(pos.key === deckKey ? pos.at : startAt, total - 1));
  const now = useRef({});
  now.current = { deckKey, total, startAt };
  const box = useRef(null);
  const closeBtn = useRef(null);
  const face = useRef(null);
  const bars = useRef(null);
  const touch = useRef(null);
  const opener = useRef(storyOpen.peek());
  // Pages shown before in this deck (they show their final state), the page last drawn and
  // whether the last move came from a finger (it snaps in faster).
  const seen = useRef({ key: "", pages: new Set() });
  const shown = useRef({ key: "", page: -1 });
  const bySwipe = useRef(false);
  const swipeClick = useRef(false);
  if (seen.current.key !== deckKey) seen.current = { key: deckKey, pages: new Set() };
  const seenNow = seen.current.pages.has(page);

  const go = (step) =>
    setPos((p) => {
      const { deckKey: k, total: n, startAt: s } = now.current;
      return { key: k, at: Math.max(0, Math.min(n - 1, (p.key === k ? p.at : s) + step)) };
    });
  const close = () => {
    const back = opener.current;
    // A slide in "5 The story" is drawn again when the results come back (a frame or two
    // later): focus goes to the same slide (`data-story-back`), scrolled into view.
    const mark = back?.dataset?.storyBack;
    storyOpen.value = null;
    const refocus = (tries) => {
      const again = mark ? document.querySelector(`[data-story-back="${CSS.escape(mark)}"]`) : null;
      if (back?.isConnected) back.focus({ preventScroll: true });
      else if (again) again.focus({ preventScroll: false });
      else if (mark && tries > 0) requestAnimationFrame(() => refocus(tries - 1));
      else document.querySelector('[data-testid="present-button"]')?.focus({ preventScroll: true });
    };
    requestAnimationFrame(() => refocus(3));
  };

  // The page change: the new page slides in from the side it comes from and fades in; going
  // forward, the current progress bar fills. The first page of a deck only plays its entry.
  const before = shown.current;
  const dir = total && before.key === deckKey && before.page >= 0 && before.page !== page ? Math.sign(page - before.page) : 0;
  const onShow = (el) => {
    const swiped = bySwipe.current;
    bySwipe.current = false;
    if (!dir || !el) return;
    play(
      el,
      [
        { opacity: 0, transform: `translateX(${dir * px("--story-shift", 24)}px)` },
        { opacity: 1, transform: "none" },
      ],
      { duration: swiped ? dur("--dur", 200) : dur("--dur-slow", 320), easing: SPRING.panel },
      "transform, opacity",
    );
    const fill = dir > 0 ? bars.current?.children[page]?.firstElementChild : null;
    if (fill) play(fill, [{ transform: "scaleX(0)" }, { transform: "none" }], { duration: dur("--dur-slow", 320), easing: SPRING.out });
  };
  useLayoutEffect(() => {
    if (!total) return;
    shown.current = { key: deckKey, page };
    seen.current.pages.add(page);
  }, [page, deckKey, total]);

  // Focus the story itself when it opens (not a button, so Space moves on); keys work from
  // the first frame.
  useLayoutEffect(() => {
    box.current?.focus({ preventScroll: true });
  }, []);
  // Where the story covers the screen (the phone sheet), Tab and Shift+Tab go round its own
  // controls: everything behind it is out of sight, so the focus must not go there.
  const tabWithin = (e) => {
    const el = box.current;
    if (!el || !covers(el)) return;
    const stops = [...el.querySelectorAll(STOPS)].filter((n) => n.getClientRects().length && !n.disabled);
    if (!stops.length) return;
    const i = stops.indexOf(document.activeElement);
    const first = i === 0 || document.activeElement === el;
    const to = e.shiftKey ? (first ? stops.at(-1) : null) : i === stops.length - 1 ? stops[0] : null;
    if (!to) return;
    e.preventDefault();
    to.focus();
  };
  useLayoutEffect(() => {
    const onKey = (e) => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      // Keys belong to the story only while focus is in it or on nothing in particular.
      const away = e.target && e.target !== document.body && !box.current?.contains(e.target);
      if (away && !e.target.closest?.('[data-testid="present-button"]')) return;
      if (e.key === "Tab") {
        tabWithin(e);
        return;
      }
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
    // The click a browser may send after a swipe is not a second move.
    const swiped = swipeClick.current;
    swipeClick.current = false;
    if (swiped || e.target.closest("a, button")) return;
    const r = e.currentTarget.getBoundingClientRect();
    go(e.clientX - r.left < r.width / 2 ? -1 : 1);
  };
  // Touch: the page follows the finger sideways (less at the first and last page); let go
  // past 40 px it moves on, else it glides back.
  const offset = (e) => {
    const s = touch.current;
    const t = e.changedTouches[0];
    if (!s || !t) return null;
    return { dx: t.clientX - s.x, dy: t.clientY - s.y };
  };
  const edge = (dx) => (dx > 0 && page === 0) || (dx < 0 && page === total - 1);
  const onTouchStart = (e) => {
    const t = e.touches[0];
    touch.current = t ? { x: t.clientX, y: t.clientY, follow: false } : null;
    swipeClick.current = false;
  };
  const onTouchMove = (e) => {
    const d = offset(e);
    const el = face.current;
    if (!d || !el || reducedMotion()) return;
    if (!touch.current.follow && Math.abs(d.dx) > Math.abs(d.dy) && Math.abs(d.dx) > 8) touch.current.follow = true;
    if (touch.current.follow) el.style.transform = `translateX(${edge(d.dx) ? d.dx / 3 : d.dx}px)`;
  };
  const onTouchEnd = (e) => {
    const d = offset(e);
    const followed = touch.current?.follow;
    touch.current = null;
    const el = face.current;
    const from = el?.style.transform || "";
    if (el) el.style.transform = "";
    if (!d) return;
    if (Math.abs(d.dx) > SWIPE && Math.abs(d.dx) > Math.abs(d.dy) && !edge(d.dx)) {
      if (e.cancelable) e.preventDefault();
      else swipeClick.current = true;
      bySwipe.current = true;
      go(d.dx < 0 ? 1 : -1);
    } else if (followed && from && el) {
      play(el, [{ transform: from }, { transform: "none" }], { duration: dur("--dur", 200), easing: SPRING.out });
    }
  };

  const last = total > 0 && page === total - 1;
  return html`<section class="story" aria-label=${`Story: ${scenarioWords(sc)}`} ref=${box}
      tabindex="-1" data-testid="story">
    <div class="story-card">
      <div class="story-bars" aria-hidden="true" ref=${bars}>
        ${deck.map((_, i) => html`<span class=${`story-bar ${i < page ? "is-done" : i === page ? "is-now" : ""}`}><span class="story-bar-fill"></span></span>`)}
      </div>
      <div class="story-top">
        <p class="story-count" aria-live="polite" data-testid="story-count">${total ? `Page ${page + 1} of ${total}` : "Getting the pages ready"}</p>
        <button type="button" class="story-close" ref=${closeBtn} onClick=${close} title="Back to the results (Esc)">
          <${Icon} name="close" size=${18} /><span class="visually-hidden">Close the story</span>
        </button>
      </div>
      <div class="story-page" onClick=${onCardClick} onTouchStart=${onTouchStart} onTouchMove=${onTouchMove} onTouchEnd=${onTouchEnd}>
        ${!run.data && html`<div class="story-wait"><${Status} state=${run} what="the story">Running the engine for the story…<//></div>`}
        ${total > 0 && html`<${StoryFace} key=${`${deckKey}:${page}`} slide=${deck[page]} index=${page} total=${total} stamp=${stamp}
            seen=${seenNow} deckKey=${deckKey} faceRef=${face} onShow=${onShow}>
          ${last && html`<div class="story-end" data-testid="story-end">
            <a class="btn btn-primary btn-xs" href=${hrefFor("slides", "", sc)} onClick=${() => (storyOpen.value = null)}>
              <${Icon} name="slides" size=${15} /><span>Open the full slides</span></a>
            <button type="button" class="btn btn-quiet btn-xs" onClick=${() => openBrief(sc)}>
              <${Icon} name="download" size=${15} /><span>Download the brief</span></button>
          </div>`}
        <//>`}
      </div>
      ${total > 0 && html`<p class="story-foot" data-testid="story-foot" title=${`VisionHousing · ${stamp.disclaimer ? `${stamp.disclaimer} · ` : ""}${stampLine(stamp)}`}>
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
