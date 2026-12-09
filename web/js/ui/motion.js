/**
 * Small motion helpers: numbers that fade or roll in, things that appear as they scroll into view.
 *
 * Nothing here makes a number. The engine's text (for example "3,500–16,000") is the only
 * input, and it is on screen from the first frame: numbers fade in, or roll digit by digit
 * from the previous engine text to the new one. No frame ever shows a value in between that
 * the engine did not send.
 *
 * - `reducedMotion()`: true when the reader asked the system for less motion. Every helper
 *   then shows the final state at once.
 * - `countUp(el)`: the element's final text fades and slides in once (the name is kept for
 *   its callers; it no longer counts through in-between values).
 * - `Ticker`: the engine's text in a span; when the text changes (a new scenario), the digits
 *   that changed roll: the old digit leaves (upward when the number grew, downward when it
 *   fell) and the new one comes in, and the span glows once (`is-flash`) so the eye finds what
 *   moved. The span's own text is the engine's final text from the first frame (the rolling
 *   digits are a drawing laid over it, hidden from screen readers), so assistive technology
 *   only ever reads the final value.
 * - `useHeightMorph(ref, key)`: when `key` changes, the element's height glides from its old
 *   value to its new one (the fold spring), instead of jumping; while it is `aria-busy` it
 *   keeps its old height, so a placeholder does not make the page jump twice.
 * - `usePresence(open)`: keeps a closing panel on screen for its exit (`is-closing`, 200 ms),
 *   then lets it go. While it closes it is hidden from assistive technology and inert.
 * - `SPRING`: the spring curves of tokens.css, for animations started from script.
 * - `useReveal(ref, active)`: adds `is-in` to an element the first time it is in view (or,
 *   with `active` given, whenever `active` turns true) and fades in every `[data-count]` inside
 *   it in (`countUp`). CSS (`.reveal`) fades its text in and draws its bars.
 * - `useGrow(ref, key, {origin})`: a bar scales from 0 to its full width from an anchor (a
 *   share of its width, 0 = left edge) on first view and when `key` changes. CSS twin `.grow-x`.
 * - `useMorph(ref, key)`: when `key` changes, the element slides and stretches from its old box
 *   to its new one (first, last, invert, play), with `transform` only.
 * - `stagger(el)` / `Stagger`: children start one after another (`--i`, at most 8 steps;
 *   the list class is `stagger-list`).
 * - `useCrossfade(key)`: props for a wrapper whose old content fades out while the new fades
 *   in, and whose height glides (`useHeightMorph`).
 * - `Skeleton({lines, height})`: a grey placeholder of a fixed height while a reply is on its
 *   way, with a light passing over it (static grey for less motion).
 *
 * Budgets every helper keeps: only `transform` and `opacity` move (height only through
 * `useHeightMorph`); at most 12 script-started animations run at once (more show their final
 * state at once); nothing starts while the tab is hidden; `will-change` is set only while an
 * animation runs. Durations come from the tokens in css/tokens.css. There is no helper that
 * moves a number through values: a number is always the engine's text.
 */
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";

/**
 * A duration token from css/tokens.css in milliseconds (`--dur-bar` gives 520), or `fallback`
 * when the page has no tokens (the fallbacks equal the tokens). Under reduced motion the
 * tokens are 0.
 */
export function dur(name, fallback) {
  try {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    if (v.endsWith("ms")) return parseFloat(v);
    if (v.endsWith("s")) return parseFloat(v) * 1000;
  } catch {
    /* no document: use the fallback */
  }
  return fallback;
}

/** The most script-started animations that may run at once; more show their final state. */
export const MAX_RUNNING = 12;
let running = 0;

/** True when an element may be animated now (motion wanted, tab visible, Web Animations there). */
function canAnimate(el) {
  return Boolean(el) && typeof el.animate === "function" && !reducedMotion() && !document.hidden;
}

/**
 * Start one Web Animation on `el` within the budgets: none when motion is off, the tab is
 * hidden or 12 already run; `will-change` only while it runs. Returns the animation or null.
 */
export function play(el, keyframes, options, willChange = "transform") {
  if (!canAnimate(el) || running >= MAX_RUNNING) return null;
  running += 1;
  if (willChange) el.style.willChange = willChange;
  const anim = el.animate(keyframes, options);
  let done = false;
  const end = () => {
    if (done) return;
    done = true;
    running -= 1;
    if (willChange) el.style.willChange = "";
  };
  anim.addEventListener("finish", end);
  anim.addEventListener("cancel", end);
  return anim;
}

/** The spring curves (tokens.css), with a cubic fallback where `linear()` is not supported. */
const LINEAR_OK = (() => {
  try {
    return CSS.supports("transition-timing-function", "linear(0, 1)");
  } catch {
    return false;
  }
})();
export const SPRING = {
  panel: LINEAR_OK
    ? "linear(0,.107,.315,.525,.696,.821,.903,.954,.982,.997,1.003,1.005,1.005,1.004,1.003,1.002,1)"
    : "cubic-bezier(.22,1,.36,1)",
  fold: LINEAR_OK
    ? "linear(0,.102,.289,.473,.625,.739,.821,.879,.919,.946,.964,.976,.985,.99,.993,.996,1)"
    : "cubic-bezier(.22,1,.36,1)",
  out: "cubic-bezier(.22,1,.36,1)",
};

const DIGITS = /\d[\d,]*(?:\.\d+)?/g;
const REVEAL_MS = 420;

/** True when the reader asked for reduced motion (or the browser cannot say). */
export function reducedMotion() {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return true;
  }
}

/**
 * Show one element's number: its text is the engine's final text from the first frame and
 * fades and slides in once (420 ms). Nothing counts through in-between values, which the
 * engine never produced. `from` is accepted for older callers and ignored. Returns a stop
 * function that ends the fade at once.
 */
export function countUp(el, { from = null } = {}) {
  void from;
  const anim = play(
    el,
    [
      { opacity: 0, transform: "translateY(4px)" },
      { opacity: 1, transform: "none" },
    ],
    { duration: dur("--dur-panel", REVEAL_MS), easing: SPRING.out },
  );
  return () => anim?.finish();
}

const ROLL_MS = 220;
const ROLL_STAGGER = 28;

/**
 * Pair each character of `after` with the character it replaces in `before`. Numbers are
 * matched one to one and aligned on their last digit (so "9,800" to "10,200" lines up the
 * hundreds); the words around them must be the same, else null (no roll, just the new text).
 * `dir` is +1 for each character of a number that grew, -1 for one that fell.
 */
function columns(before, after) {
  const A = [...after.matchAll(DIGITS)];
  const B = [...before.matchAll(DIGITS)];
  if (A.length !== B.length || after.replace(DIGITS, "#") !== before.replace(DIGITS, "#")) return null;
  const cols = [...after].map((ch) => ({ ch, old: ch, dir: 0 }));
  A.forEach((a, k) => {
    const b = B[k];
    const dir = Number(a[0].replace(/,/g, "")) >= Number(b[0].replace(/,/g, "")) ? 1 : -1;
    for (let j = 1; j <= a[0].length; j += 1) {
      const col = cols[a.index + a[0].length - j];
      col.old = b[0][b[0].length - j] ?? "";
      col.dir = dir;
    }
  });
  return cols;
}

/**
 * Lay rolling digits over `el` (whose own text is already the final text, made transparent
 * while they roll). Returns a stop function that removes them at once.
 */
function roll(el, before, after) {
  const cols = columns(before, after);
  if (!cols || !cols.some((c) => c.old !== c.ch) || reducedMotion() || document.hidden) return () => {};
  const layer = document.createElement("span");
  layer.className = "tick-roll";
  layer.setAttribute("aria-hidden", "true");
  layer.style.color = getComputedStyle(el).color;
  let n = 0;
  for (const c of cols) {
    if (c.old === c.ch) {
      layer.appendChild(document.createTextNode(c.ch));
      continue;
    }
    const col = document.createElement("span");
    col.className = `tick-col ${c.dir < 0 ? "is-down" : "is-up"}`;
    col.style.setProperty("--d", `${Math.min(n, 8) * ROLL_STAGGER}ms`);
    n += 1;
    const out = document.createElement("span");
    out.className = "tick-old";
    out.textContent = c.old;
    const inn = document.createElement("span");
    inn.className = "tick-new";
    inn.textContent = c.ch;
    col.append(out, inn);
    layer.appendChild(col);
  }
  el.classList.add("is-rolling");
  el.appendChild(layer);
  const done = () => {
    clearTimeout(timer);
    layer.remove();
    el.classList.remove("is-rolling");
  };
  const timer = setTimeout(done, ROLL_MS + Math.min(n, 8) * ROLL_STAGGER + 60);
  return done;
}

/**
 * The engine's text in a span; when it changes, the changed digits roll to the new text.
 * `live` makes the span a polite live region, so a screen reader says the new final value
 * (used for the few headline numbers only, so a scenario change is not read out many times).
 */
export function Ticker({ text, className = "tick", live = false }) {
  const ref = useRef(null);
  const last = useRef(text);
  const stop = useRef(() => {});
  useLayoutEffect(() => {
    const before = last.current;
    last.current = text;
    stop.current();
    stop.current = () => {};
    const el = ref.current;
    if (!el || before === text || before === null || before === undefined || text === null || text === undefined) return;
    stop.current = roll(el, String(before), String(text));
    if (!reducedMotion()) {
      el.classList.remove("is-flash");
      void el.offsetWidth; // restart the glow if the text changes again mid-way
      el.classList.add("is-flash");
    }
  }, [text]);
  useEffect(() => () => stop.current(), []);
  return html`<span class=${className} ref=${ref} aria-live=${live ? "polite" : undefined}
    aria-atomic=${live ? "true" : undefined}>${text}</span>`;
}

const EXIT_MS = 200;

/**
 * For a panel that opens and closes: returns [mounted, closing]. When `open` turns false the
 * panel stays mounted for its exit animation (CSS on `.is-closing`), then unmounts. With
 * reduced motion it unmounts at once.
 */
export function usePresence(open) {
  const [kept, setKept] = useState(open);
  useEffect(() => {
    if (open) {
      setKept(true);
      return undefined;
    }
    if (!kept) return undefined;
    if (reducedMotion()) {
      setKept(false);
      return undefined;
    }
    const t = setTimeout(() => setKept(false), EXIT_MS);
    return () => clearTimeout(t);
  }, [open]);
  return [open || kept, !open && kept];
}

/** Props for a panel that is closing: out of the accessibility tree, not focusable. */
export function closingProps(closing) {
  return closing ? { "aria-hidden": "true", inert: true } : {};
}

/** How long a released element's content must stay unchanged before a kept height is let go. */
const QUIET_MS = 840;

/** The height the element's content needs now (its children's extent), whatever its min-height. */
function contentHeight(el) {
  const top = el.getBoundingClientRect().top;
  let bottom = top;
  for (const c of el.children) bottom = Math.max(bottom, c.getBoundingClientRect().bottom);
  return bottom - top + (parseFloat(getComputedStyle(el).paddingBottom) || 0);
}

/**
 * When `key` changes, glide the element's height from what it was to what it is now (the
 * fold spring), so new content does not make the card jump. Height is only animated for
 * that moment; at rest the element sizes itself as before.
 *
 * Reserved height: while the element says it is busy (`aria-busy="true"`, a new reply on its
 * way) it keeps at least the height it had (a `min-height`), so a short placeholder never pulls
 * the content under it up only to push it down again. When it is no longer busy the reserve
 * stays until the new content is as tall, or until the content has not changed for a moment
 * (parts that load on their own come in first); then it is let go and the height glides.
 */
export function useHeightMorph(ref, key) {
  const last = useRef(0);
  const held = useRef(0); // the reserved height, or 0
  const quiet = useRef(0);
  const api = useRef(null);
  if (!api.current) {
    const glide = (el, from, to) => {
      if (!from || Math.abs(from - to) < 2) return;
      // min-height too: inside a flex column, `overflow: hidden` would let the box shrink to fit.
      play(
        el,
        [
          { height: `${from}px`, minHeight: `${from}px`, overflow: "hidden" },
          { height: `${to}px`, minHeight: `${to}px`, overflow: "hidden" },
        ],
        { duration: dur("--dur-fold", 420), easing: SPRING.fold },
        "",
      );
    };
    const letGo = () => {
      const el = ref.current;
      clearTimeout(quiet.current);
      if (!el || !held.current) return;
      const from = held.current;
      held.current = 0;
      el.style.minHeight = "";
      const to = el.getBoundingClientRect().height;
      last.current = to;
      glide(el, from, to);
    };
    // Content changed while the reserve is kept: let go once it is as tall, or once it is quiet.
    const check = () => {
      const el = ref.current;
      if (!el || !held.current || el.getAttribute("aria-busy") === "true") return;
      clearTimeout(quiet.current);
      if (contentHeight(el) >= held.current - 1) letGo();
      else quiet.current = setTimeout(letGo, QUIET_MS);
    };
    const settle = () => {
      const el = ref.current;
      if (!el) return;
      const from = held.current || last.current;
      if (from && el.getAttribute("aria-busy") === "true") {
        held.current = from;
        el.style.minHeight = `${from}px`;
        return;
      }
      if (held.current) {
        check();
        return;
      }
      const to = el.getBoundingClientRect().height;
      last.current = to;
      glide(el, from, to);
    };
    api.current = { settle, check };
  }
  useLayoutEffect(() => api.current.settle(), [key]);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const ro =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(() => {
            if (held.current) return;
            const running = el.getAnimations?.() || [];
            if (!running.length) {
              last.current = el.getBoundingClientRect().height;
              return;
            }
            // A size change during a glide: read the height again once the glide is over, so
            // the next glide starts from the height the reader saw, not from an old one.
            Promise.all(running.map((a) => a.finished.catch(() => null))).then(() => {
              if (!held.current && ref.current === el && !el.getAnimations().length) last.current = el.getBoundingClientRect().height;
            });
          });
    ro?.observe(el);
    // The busy flag can end without a new key, and parts can load after it: check again then.
    const mo =
      typeof MutationObserver === "undefined"
        ? null
        : new MutationObserver(() => {
            if (held.current) api.current.check();
          });
    mo?.observe(el, { attributes: true, attributeFilter: ["aria-busy"], childList: true, subtree: true });
    return () => {
      ro?.disconnect();
      mo?.disconnect();
      clearTimeout(quiet.current);
    };
  }, []);
}

/**
 * Reveal `ref`'s element: add `reveal` now and `is-in` when it comes into view (or when
 * `active` turns true, if `active` is given), then fade in its `[data-count]` elements (their final text).
 * `key` restarts the reveal (for example a new scenario).
 */
export function useReveal(ref, { active = undefined, key = "" } = {}) {
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    let stops = [];
    const run = () => {
      stops.forEach((s) => s());
      el.classList.remove("is-in");
      // Read layout once so the browser sees the "before" state, then go.
      void el.offsetWidth;
      el.classList.add("is-in");
      stops = [...el.querySelectorAll("[data-count]")].map((n) => countUp(n));
    };
    const finish = () => {
      stops.forEach((s) => s());
      stops = [];
    };
    if (reducedMotion()) {
      el.classList.add("is-in");
      return undefined;
    }
    el.classList.add("reveal");
    if (active !== undefined) {
      if (active) run();
      else el.classList.remove("is-in");
      return finish;
    }
    if (typeof IntersectionObserver === "undefined") {
      el.classList.add("is-in");
      return undefined;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((x) => x.isIntersecting)) {
          io.disconnect();
          run();
        }
      },
      { threshold: 0.25 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      finish();
    };
  }, [active, key]);
}

/** True when some part of the element is inside the window now. */
function inView(el) {
  const r = el.getBoundingClientRect();
  return r.bottom > 0 && r.right > 0 && r.top < window.innerHeight && r.left < window.innerWidth;
}

/**
 * Grow a bar: on first view and whenever `key` changes, the element scales from 0 to 1 on the
 * x axis, from `origin` (a share of its width: 0 the left edge, 0.5 the middle) over `--dur-bar`
 * with `SPRING.out`. Use it on an element with no transform of its own (wrap a bar placed by
 * transform). An element first drawn out of view grows when it comes into view. Reduced
 * motion, a hidden tab or a full budget: the bar is at its full size at once.
 */
export function useGrow(ref, key, { origin = 0 } = {}) {
  const seen = useRef(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    let anim = null;
    const go = () => {
      seen.current = true;
      const at = `${Math.min(1, Math.max(0, origin)) * 100}% 50%`;
      anim = play(
        el,
        [
          { transform: "scaleX(0)", transformOrigin: at },
          { transform: "scaleX(1)", transformOrigin: at },
        ],
        { duration: dur("--dur-bar", 520), easing: SPRING.out },
      );
    };
    if (seen.current || typeof IntersectionObserver === "undefined" || inView(el)) {
      go();
      return () => anim?.finish();
    }
    const io = new IntersectionObserver((entries) => {
      if (entries.some((x) => x.isIntersecting)) {
        io.disconnect();
        go();
      }
    });
    io.observe(el);
    return () => {
      io.disconnect();
      anim?.finish();
    };
  }, [key]);
}

/**
 * Morph a box: when `key` changes, the element moves and stretches from where it was drawn for
 * the last key to where it is now (first, last, invert, play), over `--dur-panel` with
 * `SPRING.panel`, using `transform` only. It ends with no transform left on the element.
 * Positions are taken in page coordinates, so a scroll in between does not count as a move.
 */
export function useMorph(ref, key) {
  const box = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const now = { x: r.left + window.scrollX, y: r.top + window.scrollY, w: r.width, h: r.height };
    const last = box.current;
    box.current = now;
    if (!last || !now.w || !now.h) return;
    const dx = last.x - now.x;
    const dy = last.y - now.y;
    const sx = last.w / now.w;
    const sy = last.h / now.h;
    if (Math.abs(dx) < 1 && Math.abs(dy) < 1 && Math.abs(sx - 1) < 0.01 && Math.abs(sy - 1) < 0.01) return;
    play(
      el,
      [
        { transform: `translate(${dx}px, ${dy}px) scale(${sx}, ${sy})`, transformOrigin: "0 0" },
        { transform: "none", transformOrigin: "0 0" },
      ],
      { duration: dur("--dur-panel", 420), easing: SPRING.panel },
    );
  }, [key]);
}

/** The most stagger steps: later children start with the eighth. */
export const STAGGER_STEPS = 8;

/**
 * Stagger an element's children: each gets `--i` (its place, at most 8) and the element gets
 * `stagger-list` (`.stagger` is already a single item that rises in), so css/motion.css
 * starts each child `--dur-stagger` (60 ms) after the one before.
 * Children after the twelfth show at once (the budget of 12 moving things).
 */
export function stagger(el) {
  if (!el) return;
  el.classList.add("stagger-list");
  [...el.children].forEach((c, i) => c.style.setProperty("--i", String(Math.min(i, STAGGER_STEPS))));
}

/** A wrapper (`as`, a tag name, default div) whose children come in one after another. */
export function Stagger({ as = "div", className = "", children, ...rest }) {
  const ref = useRef(null);
  useLayoutEffect(() => stagger(ref.current));
  return html`<${as} class=${`stagger-list ${className}`.trim()} ref=${ref} ...${rest}>${children}<//>`;
}

/** A copy of `el` to fade out over the new content: no ids, no motion, out of every tree. */
function ghostOf(el) {
  const g = el.cloneNode(true);
  g.querySelectorAll(".xfade-old").forEach((n) => n.remove());
  g.removeAttribute("id");
  g.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id"));
  g.classList.remove("xfade");
  g.classList.add("xfade-old");
  g.setAttribute("aria-hidden", "true");
  g.setAttribute("inert", "");
  g.style.willChange = "";
  return g;
}

/**
 * Crossfade a wrapper's content when `key` changes: a copy of the old content fades out
 * (`--dur-fast`, 120 ms) over the new, which fades in (`--dur-fade-in`, 200 ms), while the
 * wrapper's height glides (`useHeightMorph`). The copy is drawn over the new content (no layout
 * room), hidden from assistive technology and removed when it has faded. Returns
 * `{ref, className}` for the wrapper. Reduced motion: the new content at once.
 */
export function useCrossfade(key) {
  const ref = useRef(null);
  const lastKey = useRef(key);
  const ghost = useRef(null);
  useHeightMorph(ref, key);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const old = lastKey.current !== key ? ghost.current : null;
    lastKey.current = key;
    ghost.current = canAnimate(el) ? ghostOf(el) : null;
    if (!old) return;
    el.appendChild(old);
    const out = play(old, [{ opacity: 1 }, { opacity: 0 }], { duration: dur("--dur-fast", 120), easing: SPRING.out, fill: "forwards" }, "opacity");
    if (!out) {
      old.remove();
      return;
    }
    out.finished.then(() => old.remove(), () => old.remove());
    for (const c of el.children) {
      if (c !== old) play(c, [{ opacity: 0 }, { opacity: 1 }], { duration: dur("--dur-fade-in", 200), easing: SPRING.out }, "opacity");
    }
  });
  return { ref, className: "xfade" };
}

/**
 * A placeholder while a reply is on its way: `lines` grey bars (1 to 8) in a box of a fixed
 * `height` (px, so the final content lands without moving the page), with one light passing
 * over them every `--dur-shimmer` (1.2 s). Decorative: hidden from screen readers (say what is
 * loading in a status line beside it). Reduced motion: static grey.
 */
export function Skeleton({ lines = 3, height = null }) {
  const n = Math.max(1, Math.min(8, Math.round(lines) || 1));
  return html`<div class="mskel" aria-hidden="true" style=${Number.isFinite(height) ? `height: ${height}px` : undefined}>
    ${Array.from({ length: n }, (_, i) => html`<span class="mskel-line" style=${`--i: ${i}`}></span>`)}
  </div>`;
}
