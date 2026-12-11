/**
 * The guided tour: a few coach marks that walk a first-time reader through the tool.
 *
 * `Tour({steps, onClose})` darkens the screen except for one element (a "spotlight" cut out
 * around it), and puts a small card with one or two plain sentences next to it. The card has
 * Back, Next (Done on the last step) and Skip.
 *
 * - Each step names its element by CSS selector (`selector`, a string or a list of fallbacks
 *   tried in order; `phoneSelector` for a phone where it differs) and, when several elements
 *   match, the visible text it must contain (`text`). A step whose element is not on the screen shows its card in the middle, with
 *   no spotlight, so the count of steps never changes under the reader.
 * - The card never covers the element it explains: it goes below, above, right or left of it,
 *   whichever side has room first, and is kept inside the window. The spotlight and the card
 *   glide together only while the card stays on the same side; when the side changes they jump,
 *   so the card never slides across the spotlight on its way (a glide from one side to
 *   another would pass over it).
 * - The element is measured again while the page settles after a step (a smooth scroll, a
 *   section that opens, a font that loads), every frame for a short while, and whenever the
 *   element, the phone sheet or the card itself changes size.
 * - Keyboard: Enter or Right goes to the next step, Left goes back, Esc closes. Tab and
 *   Shift+Tab stay inside the card (a focus trap); focus returns to where it was on close.
 * - With reduced motion asked for, the spotlight and the card jump; nothing slides or fades.
 * - Closing (Done, Skip or Esc) remembers that this browser has seen the tour, in
 *   localStorage, inside try/catch: a private window that blocks storage just offers the
 *   tour again next time. `tourSeen()` reads that flag, `forgetTour()` clears it.
 *
 * The words hold no numbers: every number the reader sees is on the tool's own screens.
 * `TOUR_STEPS` is the tool guide: Controls, State, Reforms, Map, the map and its circle,
 * Results, the drag edge (wide screens) and Story / Share. The shell mounts it, starts it
 * from the "?" by the map buttons and from the left panel's Tour (and when `tour=1` is in the
 * address), and puts the tool back as it was when it ends; see docs/modules/web.md.
 *
 * The guide never starts by itself. On a person's first visit to the tool, `TourOffer` (put
 * under the top bar by ui/topbar.js) asks: "New here? Take a 1-minute tour", with Start tour,
 * No thanks and a close button. The answer is kept in localStorage (inside try/catch), so the
 * offer is made once; it is not made where the tour was already seen. An automated browser
 * (navigator.webdriver) never sees it unless the address asks (`tour=offer`, for tests).
 */
import "../../css/tour.css";
import { html, useEffect, useId, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { reducedMotion } from "./motion.js";

export const TOUR_KEY = "vh.tour.seen.v1";
/** The answer to the first-visit offer ("start" or "no"), kept so it is asked only once. */
export const OFFER_KEY = "vh.tour.offer.v1";

/** Room kept between the element and its spotlight edge, and between spotlight and card. */
const PAD = 8;
const GAP = 14;
const EDGE = 12;
/** How long after a step opens its element is watched frame by frame for late layout. */
const SETTLE_MS = 1200;

/**
 * The tool guide: one plain line per part of the screen, in the order a first-time reader
 * meets them. Words only; no numbers. A step may act on the tool (`enter(ctx)`): it switches a
 * reform on where none is, opens the results, points at a county so its circle shows, or (on a
 * phone) lowers or raises the sheet. The shell puts the tool back exactly as it was when the
 * guide ends (ui/shell.js `useGuide`). `wide` / `phone` keep a step to one kind of screen.
 */
export const TOUR_STEPS = [
  {
    id: "controls",
    selector: ['[data-zone="left"]'],
    phoneSelector: ['[data-zone="left"] [data-testid="phone-change"]', '[data-zone="left"] .dock-head', '[data-zone="left"]'],
    title: "Controls",
    body: "Everything you can change sits here, on the left. A short guide: Next, Back, or Esc to close.",
    enter: (ctx) => ctx.sheet(true),
  },
  {
    id: "state",
    selector: ['[data-zone="left"] [data-testid="state-chooser"]', '[data-zone="left"] .ctl-state'],
    title: "1 State",
    body: "Pick a state. The map moves to it.",
    enter: (ctx) => ctx.sheet(true),
  },
  {
    id: "reforms",
    selector: ['[data-zone="left"] [data-testid="ctl-reforms"]', '[data-zone="left"] .switch'],
    phoneSelector: ['[data-zone="left"] [data-testid="ctl-reforms"] .switches', '[data-zone="left"] .switch'],
    title: "2 Reforms",
    body: "Switch a reform on to see the homes it adds. The guide has switched one on for you.",
    enter: (ctx) => (ctx.sheet(true), ctx.reformOn()),
  },
  {
    id: "show",
    selector: ['[data-zone="left"] [data-testid="map-fold"]'],
    title: "3 Map",
    body: "Pick what the map colours by. Over time plays the years; Districts shows the state's districts.",
    enter: (ctx) => ctx.sheet(true),
  },
  {
    id: "map",
    selector: [".shell > .hover-ring"],
    title: "The map",
    body: "Point at a county to see its circle; click it for its own numbers.",
    enter: (ctx) => (ctx.sheet(false), ctx.pointAt()),
  },
  {
    id: "results",
    selector: ['[data-zone="right"]'],
    phoneSelector: ['[data-zone="right"] .dock-head', '[data-zone="right"]'],
    title: "Results",
    body: "The answer for what you picked. The tabs on top: Answer, Compare, Why. A county you click opens at the top of the Answer.",
    enter: (ctx) => (ctx.sheet(true), ctx.results()),
  },
  {
    id: "edge",
    wide: true,
    selector: ['[data-testid="panel-grip"]'],
    title: "Make it wider",
    body: "Drag this edge to widen or narrow the results. A double-click puts it back.",
    enter: (ctx) => ctx.results(),
  },
  {
    id: "use",
    selector: ['[data-zone="right"] .dock-actions'],
    title: "Story and share",
    body: "Story plays the answer as short pages; Share and export gives a link, briefs and a table.",
    enter: (ctx) => (ctx.sheet(true), ctx.results()),
  },
];

/** The steps for this screen: the drag edge is a wide-screen step only. */
export function stepsFor(phone) {
  return TOUR_STEPS.filter((s) => !(phone && s.wide) && !(!phone && s.phone));
}

/**
 * True when the first-visit offer should show: a person who has neither answered it nor seen
 * the tour. An automated browser counts as a person only when the address asked (`asked`,
 * `tour=offer`), so a test can check the offer and that the answer is kept.
 */
export function offerFirstVisit(asked = false) {
  try {
    if (!asked && typeof navigator !== "undefined" && navigator.webdriver) return false;
    return !tourSeen() && !window.localStorage.getItem(OFFER_KEY);
  } catch {
    return Boolean(asked);
  }
}

/** Remember the answer to the offer ("start" or "no"; ignored where storage is blocked). */
export function answerOffer(choice) {
  try {
    window.localStorage.setItem(OFFER_KEY, choice);
  } catch {
    /* storage blocked: the offer may come again next time */
  }
}

/** True when this browser has finished or skipped the tour before. */
export function tourSeen() {
  try {
    return window.localStorage.getItem(TOUR_KEY) === "1";
  } catch {
    return false;
  }
}

/** Remember that the tour was seen (ignored where storage is blocked). */
export function markTourSeen() {
  try {
    window.localStorage.setItem(TOUR_KEY, "1");
  } catch {
    /* storage blocked: the tour is offered again next time */
  }
}

/** Forget the flags, so the tour is offered again. */
export function forgetTour() {
  try {
    window.localStorage.removeItem(TOUR_KEY);
    window.localStorage.removeItem(OFFER_KEY);
  } catch {
    /* storage blocked: nothing to forget */
  }
}

/** True when an element takes up room on the screen. */
function visible(el) {
  if (!el || !el.isConnected) return false;
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden";
}

/** The first visible element a step names, or null. */
export function findTarget(step) {
  // A step may name a smaller element for a phone (`phoneSelector`), where a tall section in
  // the sheet would leave no room for the card beside its spotlight.
  const phone = typeof window !== "undefined" && window.innerWidth < 768;
  const pick = phone && step.phoneSelector ? step.phoneSelector : step.selector;
  const sels = Array.isArray(pick) ? pick : [pick];
  for (const sel of sels) {
    if (!sel) continue;
    let list;
    try {
      list = [...document.querySelectorAll(sel)];
    } catch {
      continue; // a bad selector skips to the next fallback
    }
    // The text may be the element's words or its accessible name (a compact button shows a
    // shorter label, "Share & export", and keeps the full name in aria-label).
    const says = (el) =>
      (el.textContent || "").includes(step.text) ||
      (el.getAttribute("aria-label") || "").includes(step.text);
    const hit = list.find((el) => visible(el) && (!step.text || says(el)));
    if (hit) return hit;
  }
  return null;
}

/** True when two boxes ({left, top, right, bottom}) overlap. */
function overlaps(a, b) {
  return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
}

/**
 * Where the card goes: below, above, right or left of the spotlight, the first side where
 * the whole card fits inside the window without touching the spotlight. If no side fits,
 * the side with the most room, still kept off the spotlight where the window allows.
 */
export function placeCard(hole, card, view) {
  const clampX = (x) => Math.min(Math.max(x, EDGE), view.width - card.width - EDGE);
  const clampY = (y) => Math.min(Math.max(y, EDGE), view.height - card.height - EDGE);
  const cx = hole.left + hole.width / 2 - card.width / 2;
  const cy = hole.top + hole.height / 2 - card.height / 2;
  const sides = [
    { side: "bottom", left: clampX(cx), top: hole.top + hole.height + GAP, room: view.height - (hole.top + hole.height) },
    { side: "top", left: clampX(cx), top: hole.top - GAP - card.height, room: hole.top },
    { side: "right", left: hole.left + hole.width + GAP, top: clampY(cy), room: view.width - (hole.left + hole.width) },
    { side: "left", left: hole.left - GAP - card.width, top: clampY(cy), room: hole.left },
  ];
  const holeBox = { left: hole.left, top: hole.top, right: hole.left + hole.width, bottom: hole.top + hole.height };
  const fits = (p) =>
    p.left >= EDGE - 0.5 &&
    p.top >= EDGE - 0.5 &&
    p.left + card.width <= view.width - EDGE + 0.5 &&
    p.top + card.height <= view.height - EDGE + 0.5 &&
    !overlaps({ left: p.left, top: p.top, right: p.left + card.width, bottom: p.top + card.height }, holeBox);
  const best = sides.find(fits) || [...sides].sort((a, b) => b.room - a.room)[0];
  return { side: best.side, left: Math.round(clampX(best.left)), top: Math.round(clampY(best.top)) };
}

/** The coach-mark tour. `steps` defaults to TOUR_STEPS; `onClose(finished)` is called once. */
export function Tour({ steps = TOUR_STEPS, onClose, start = 0, ctx = null }) {
  const [i, setI] = useState(Math.min(Math.max(start, 0), steps.length - 1));
  const [geo, setGeo] = useState(null);
  const card = useRef(null);
  const nextBtn = useRef(null);
  const returnTo = useRef(null);
  const closed = useRef(false);
  const lastSide = useRef(null);
  const id = useId();
  const still = reducedMotion();
  const step = steps[i];
  const last = i === steps.length - 1;

  const close = (finished) => {
    if (closed.current) return;
    closed.current = true;
    markTourSeen();
    onClose?.(finished);
  };
  const next = () => (last ? close(true) : setI((n) => Math.min(n + 1, steps.length - 1)));
  const back = () => setI((n) => Math.max(n - 1, 0));

  // Remember where focus was, and give it back on close.
  useEffect(() => {
    returnTo.current = document.activeElement;
    return () => {
      const el = returnTo.current;
      if (el && el.isConnected && typeof el.focus === "function") el.focus();
    };
  }, []);

  // What the step does to the tool, when it opens (before it is measured).
  useLayoutEffect(() => {
    if (ctx && step?.enter) step.enter(ctx);
  }, [i, steps]);

  // Measure the step's element and place the spotlight and the card; again on resize/scroll.
  useLayoutEffect(() => {
    let frame = 0;
    const target = findTarget(step);
    if (target && typeof target.scrollIntoView === "function") {
      target.scrollIntoView({ block: "nearest", inline: "nearest", behavior: still ? "auto" : "smooth" });
    }
    let watch = 0;
    let seen = "";
    // `jump`: the card changes side (or first shows), so the spotlight and the card move
    // without a glide; a glide is kept only along one side, where it cannot cross the spotlight.
    const put = (hole, pos) => {
      const jump = pos.side !== lastSide.current;
      lastSide.current = pos.side;
      setGeo({ hole, card: pos, jump });
    };
    const measure = () => {
      frame = 0;
      const view = { width: window.innerWidth, height: window.innerHeight };
      const box = card.current?.getBoundingClientRect();
      const size = { width: box?.width || 320, height: box?.height || 180 };
      const el = target && target.isConnected ? target : findTarget(step);
      if (!el) {
        put(null, { side: "center", left: Math.round((view.width - size.width) / 2), top: Math.round((view.height - size.height) / 2) });
        return;
      }
      const r = el.getBoundingClientRect();
      seen = `${r.left},${r.top},${r.width},${r.height},${size.width},${size.height},${view.width},${view.height}`;
      const hole = {
        left: Math.max(r.left - PAD, 0),
        top: Math.max(r.top - PAD, 0),
        width: Math.min(r.width + PAD * 2, view.width),
        height: Math.min(r.height + PAD * 2, view.height),
      };
      put(hole, placeCard(hole, size, view));
    };
    const soon = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    measure();
    // While the page settles after the step (a smooth scroll, a reform switched on, the results
    // opening, a font), the element may move without changing size: look every frame for a
    // short while and measure again whenever its box (or the card's size) has moved.
    const until = performance.now() + (still ? 0 : SETTLE_MS);
    const look = () => {
      watch = 0;
      const el = target && target.isConnected ? target : null;
      if (el) {
        const r = el.getBoundingClientRect();
        const box = card.current?.getBoundingClientRect();
        const now = `${r.left},${r.top},${r.width},${r.height},${box?.width || 320},${box?.height || 180},${window.innerWidth},${window.innerHeight}`;
        if (now !== seen) measure();
      }
      if (performance.now() < until) watch = requestAnimationFrame(look);
    };
    watch = requestAnimationFrame(look);
    // Once more after a late layout settles, and whenever the element, the phone sheet that
    // holds it (the sheet grows as it is pulled up) or the card changes size.
    const late = setTimeout(measure, still ? 0 : 360);
    const later = setTimeout(measure, still ? 0 : 900);
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(soon);
    if (target) ro?.observe(target);
    const sheet = target?.closest?.(".hud-sheet");
    if (sheet) ro?.observe(sheet);
    if (card.current) ro?.observe(card.current);
    window.addEventListener("resize", soon);
    window.addEventListener("scroll", soon, true);
    return () => {
      clearTimeout(late);
      clearTimeout(later);
      ro?.disconnect();
      if (frame) cancelAnimationFrame(frame);
      if (watch) cancelAnimationFrame(watch);
      window.removeEventListener("resize", soon);
      window.removeEventListener("scroll", soon, true);
    };
  }, [i, steps]);

  // Each new step puts focus on Next (Done), so Enter keeps going.
  useEffect(() => {
    nextBtn.current?.focus({ preventScroll: true });
  }, [i]);

  // Keys: Enter / Right next, Left back, Esc close, Tab stays in the card.
  useEffect(() => {
    const onKey = (e) => {
      if (e.defaultPrevented && e.key !== "Escape") return;
      const inCard = card.current?.contains(e.target);
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        close(false);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        e.stopPropagation();
        next();
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        e.stopPropagation();
        back();
      } else if (e.key === "Enter") {
        // A focused button in the card does its own job (Back, Skip); elsewhere Enter is Next.
        if (inCard && e.target instanceof HTMLButtonElement) return;
        e.preventDefault();
        e.stopPropagation();
        next();
      } else if (e.key === "Tab") {
        const f = [...(card.current?.querySelectorAll("button:not([disabled]), [href], [tabindex]:not([tabindex='-1'])") || [])];
        if (!f.length) return;
        const first = f[0];
        const end = f[f.length - 1];
        if (!inCard) {
          e.preventDefault();
          first.focus();
        } else if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          end.focus();
        } else if (!e.shiftKey && document.activeElement === end) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    // Focus that escapes the card (a click on the page) is brought back.
    const onFocus = (e) => {
      if (card.current && !card.current.contains(e.target)) nextBtn.current?.focus({ preventScroll: true });
    };
    document.addEventListener("keydown", onKey, true);
    document.addEventListener("focusin", onFocus, true);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      document.removeEventListener("focusin", onFocus, true);
    };
  }, [i, steps]);

  if (!step) return null;
  const hole = geo?.hole;
  const pos = geo?.card;
  return html`<div class=${`tour ${still ? "tour--still" : ""} ${geo?.jump ? "tour--jump" : ""}`} data-step=${step.id || i}>
    <div class="tour-blocker" aria-hidden="true"
      onMouseDown=${(e) => e.preventDefault()} onClick=${(e) => e.stopPropagation()}></div>
    ${hole
      ? html`<div class="tour-hole" aria-hidden="true"
          style=${`left:${hole.left}px;top:${hole.top}px;width:${hole.width}px;height:${hole.height}px`}></div>`
      : html`<div class="tour-dim" aria-hidden="true"></div>`}
    <div class=${`tour-card tour-card--${pos?.side || "center"}`} ref=${card} role="dialog" aria-modal="true"
      aria-labelledby=${`${id}-t`} aria-describedby=${`${id}-b`}
      style=${pos ? `left:${pos.left}px;top:${pos.top}px` : "opacity:0;left:0;top:0"}>
      <p class="tour-count">Step ${i + 1} of ${steps.length}</p>
      <h2 class="tour-title" id=${`${id}-t`}>${step.title}</h2>
      <p class="tour-body" id=${`${id}-b`}>${step.body}</p>
      <div class="tour-dots" aria-hidden="true">
        ${steps.map((_, k) => html`<span class=${`tour-dot ${k === i ? "is-on" : ""}`}></span>`)}
      </div>
      <div class="tour-actions">
        <button type="button" class="btn btn-ghost btn-xs tour-skip" onClick=${() => close(false)}>Skip tour</button>
        <span class="tour-spacer"></span>
        <button type="button" class="btn btn-quiet btn-xs tour-back" onClick=${back} disabled=${i === 0}>Back</button>
        <button type="button" class="btn btn-primary btn-xs tour-next" ref=${nextBtn} onClick=${next}>${last ? "Done" : "Next"}</button>
      </div>
      <p class="tour-keys">Enter or → next · ← back · Esc closes</p>
    </div>
  </div>`;
}

/**
 * The first-visit offer, just under the top bar: "New here? Take a 1-minute tour", with
 * Start tour, No thanks and a close button. It is a small non-modal dialog, named by its line
 * and announced when it comes in. It does not take the focus (the reader may already be
 * working): it is the next Tab stop after the top bar. Esc means No thanks: inside it, and anywhere else
 * that Esc means nothing (not in a text box, a menu or another dialog). When it goes, the
 * keyboard goes back to where it was before it came into the offer (else to the map's guide
 * button), never lost on the page. It slides in and out (instantly with reduced motion).
 * `onAnswer(start)` is called once, after the exit.
 */
export function TourOffer({ onAnswer }) {
  const [leaving, setLeaving] = useState(false);
  const done = useRef(false);
  const box = useRef(null);
  const before = useRef(null);
  const id = useId();
  const answer = (start) => {
    if (done.current) return;
    done.current = true;
    answerOffer(start ? "start" : "no");
    const inside = box.current?.contains(document.activeElement);
    const back = () => {
      // The tour takes the keyboard itself; otherwise it goes back where it came from.
      if (start || !inside) return;
      const to = before.current?.isConnected ? before.current : document.querySelector("[data-testid=guide-button]");
      to?.focus?.({ preventScroll: true });
    };
    if (reducedMotion()) {
      back();
      onAnswer(start);
      return;
    }
    setLeaving(true);
    setTimeout(() => {
      back();
      onAnswer(start);
    }, 180);
  };
  // Esc anywhere it means nothing else.
  useEffect(() => {
    const onDoc = (e) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      const t = e.target;
      if (box.current?.contains(t)) return;
      if (t?.closest?.("input, textarea, select, [contenteditable=true], [role=dialog], [role=menu], [role=listbox], dialog")) return;
      answer(false);
    };
    document.addEventListener("keydown", onDoc);
    return () => document.removeEventListener("keydown", onDoc);
  }, []);
  const onKey = (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      answer(false);
    }
  };
  const onFocusIn = (e) => {
    if (!before.current && e.relatedTarget && !box.current?.contains(e.relatedTarget)) before.current = e.relatedTarget;
  };
  return html`<div class=${`tour-offer ${leaving ? "is-leaving" : ""}`} role="dialog" aria-modal="false"
      aria-labelledby=${`${id}-t`} aria-describedby=${`${id}-k`} data-testid="tour-offer" ref=${box}
      onKeyDown=${onKey} onFocusIn=${onFocusIn}>
    <span class="tour-offer-icon" aria-hidden="true">?</span>
    <p class="tour-offer-title" id=${`${id}-t`} role="status">New here? Take a 1-minute tour</p>
    <p class="visually-hidden" id=${`${id}-k`}>Esc closes this offer.</p>
    <div class="tour-offer-actions">
      <button type="button" class="btn btn-primary btn-xs tour-offer-start" data-testid="tour-offer-start" onClick=${() => answer(true)}>Start tour</button>
      <button type="button" class="btn btn-ghost btn-xs tour-offer-no" data-testid="tour-offer-no" onClick=${() => answer(false)}>No thanks</button>
    </div>
    <button type="button" class="tour-offer-x" aria-label="Close the tour offer" data-testid="tour-offer-close" onClick=${() => answer(false)}>
      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" focusable="false"><path d="M3.5 3.5l7 7M10.5 3.5l-7 7" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" /></svg>
    </button>
  </div>`;
}
