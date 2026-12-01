/**
 * The home page's opening: the name "VisionHousing" in the serif, revealed through a pane of
 * glass.
 *
 * What the reader sees (about 3.2 s, once, when the home page opens):
 *   1. A clear, rounded glass tile fades in at the middle of the first screen. Behind it the
 *      word appears, bent a little by the glass and split into a warm and a cool fringe at the
 *      edges of its letters, with a soft light passing across the tile.
 *   2. The bending and the colour fringes settle; the glass fades away and leaves the crisp
 *      serif word.
 *   3. The word eases up into its place above the title; the title and the buttons fade in
 *      under it (css/intro.css times them after the word).
 * A click on the word plays the glass part again, in place.
 *
 * How it is drawn: one inline SVG. The crisp word is a plain <text>. The bent word is a copy
 * of it under an SVG filter (`feTurbulence` -> `feDisplacementMap` for the bend; two tinted
 * copies moved left and right with `feOffset` for the colour fringes), and the tile is a
 * rounded <rect> with a light fill, a white edge and a moving highlight. A short
 * requestAnimationFrame loop sets the filter's strength, the fringe offsets and the opacities
 * each frame, and the word's move up is a CSS transform. Nothing here touches layout: the
 * word's box is the SVG's box (fixed aspect ratio, set in CSS) from the first paint, so the
 * page never moves while it plays (no layout shift).
 *
 * The loop stops while the word is off screen or the tab is hidden, and goes on from where it
 * was when it comes back. The buttons under it can be pressed (and are focusable) the whole
 * time. With reduced motion asked for, or where the browser lacks what the loop needs, the
 * plain word shows at once and nothing moves.
 *
 * `WordReveal({ onRise, onSettled })`: `onRise()` is called once when the word starts to ease
 * up (the page then brings in the title and the buttons), `onSettled()` once when the word is
 * in its place; both at once when it does not play. The state is in `data-reveal` on the mark: "playing",
 * "done" or "still" (did not play).
 */
import "../../css/word-reveal.css";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { reducedMotion } from "./motion.js";

const WORD = "VisionHousing";
/** The drawing's frame (SVG units): the word's measured width in the serif at size 112 is
 *  about 663, held at that width whatever font draws it. */
const VIEW = { w: 760, h: 180, size: 112, length: 663, base: 124 };
const TILE = { x: 26, y: 16, w: 708, h: 148, r: 40 };

/** The timeline, in ms. */
const T = { tileIn: 450, bendEnd: 2200, fadeFrom: 1750, fadeTo: 2400, moveFrom: 2250, end: 3200 };

const clamp01 = (v) => Math.max(0, Math.min(1, v));
const span = (t, a, b) => clamp01((t - a) / (b - a));
const easeOut = (x) => 1 - (1 - x) ** 3;
const easeInOut = (x) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2);

/** True when the browser can play the opening and the reader has not asked for less motion. */
export function canPlay() {
  if (typeof window === "undefined" || reducedMotion()) return false;
  return typeof window.requestAnimationFrame === "function" && typeof window.IntersectionObserver === "function"
    && typeof window.SVGFEDisplacementMapElement === "function";
}

/** The values of every moving part at time `t` (ms). `move`: the word also eases up. */
function frameAt(t, move) {
  const bend = 1 - easeOut(span(t, 250, T.bendEnd));
  const glass = span(t, 0, T.tileIn) * (1 - easeInOut(span(t, T.fadeFrom, T.fadeTo)));
  return {
    tile: glass,
    tileScale: 0.94 + 0.06 * easeOut(span(t, 0, 650)),
    bent: span(t, 80, 650) * (1 - easeInOut(span(t, T.fadeFrom, T.fadeTo))),
    crisp: easeInOut(span(t, T.fadeFrom, T.fadeTo)),
    scale: 16 * bend,
    fringe: 4.5 * bend,
    shine: span(t, 450, 1900),
    lift: move ? easeInOut(span(t, T.moveFrom, T.end)) : 1,
  };
}

export function WordReveal({ onSettled = null, onRise = null }) {
  const root = useRef(null);
  const [mode] = useState(() => (canPlay() ? "play" : "still"));
  const run = useRef(null);
  const settled = useRef(false);
  const risen = useRef(false);

  const rise = () => {
    if (risen.current) return;
    risen.current = true;
    onRise?.();
  };
  const settle = () => {
    rise();
    if (settled.current) return;
    settled.current = true;
    onSettled?.();
  };

  /** Draw one frame of the drawing from `f` (see frameAt). */
  const draw = (f) => {
    const el = root.current;
    if (!el) return;
    const q = (sel) => el.querySelector(sel);
    q(".wr-tile")?.setAttribute("opacity", f.tile.toFixed(3));
    q(".wr-tile")?.setAttribute("transform", `translate(${VIEW.w / 2} ${VIEW.h / 2}) scale(${f.tileScale.toFixed(4)}) translate(${-VIEW.w / 2} ${-VIEW.h / 2})`);
    q(".wr-bent")?.setAttribute("opacity", f.bent.toFixed(3));
    q(".wr-crisp")?.setAttribute("opacity", f.crisp.toFixed(3));
    q(".wr-bend")?.setAttribute("scale", f.scale.toFixed(2));
    q(".wr-warm")?.setAttribute("dx", (-f.fringe).toFixed(2));
    q(".wr-cool")?.setAttribute("dx", f.fringe.toFixed(2));
    q(".wr-shine")?.setAttribute("x", String(Math.round(TILE.x - 260 + f.shine * (TILE.w + 260))));
    el.style.setProperty("--wr-lift", f.lift.toFixed(4));
  };

  /** Play from the start; `move`: from the middle of the screen up into place. */
  const play = (move) => {
    const el = root.current;
    if (!el) return;
    run.current?.stop();
    let elapsed = 0;
    let last = 0;
    let raf = 0;
    let visible = true;
    let shown = document.visibilityState !== "hidden";
    el.dataset.reveal = "playing";
    // How far the word starts below its place: to the middle of the first screen.
    if (move) {
      const box = el.getBoundingClientRect();
      const dy = Math.max(0, Math.round(window.innerHeight / 2 - (box.top + box.height / 2)));
      el.style.setProperty("--wr-dy", `${dy}px`);
    }
    const step = (now) => {
      raf = 0;
      // Real time (a slow frame skips ahead, so the opening keeps its length), except across a
      // pause: then it goes on from the moment it stopped.
      if (last) elapsed += Math.min(250, now - last);
      last = now;
      const t = Math.min(elapsed, T.end);
      draw(frameAt(t, move));
      if (move && t >= T.moveFrom) rise();
      if (t >= T.end) {
        stop();
        el.dataset.reveal = "done";
        settle();
        return;
      }
      tick();
    };
    const tick = () => {
      if (!raf && visible && shown) raf = requestAnimationFrame(step);
    };
    const pause = () => {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
      last = 0;
    };
    // Off screen or in a hidden tab, the loop waits and goes on from the same moment.
    const io = new IntersectionObserver((entries) => {
      visible = entries.some((e) => e.isIntersecting);
      if (visible) tick();
      else pause();
    });
    io.observe(el);
    const onVis = () => {
      shown = document.visibilityState !== "hidden";
      if (shown) tick();
      else pause();
    };
    document.addEventListener("visibilitychange", onVis);
    const stop = () => {
      pause();
      io.disconnect();
      document.removeEventListener("visibilitychange", onVis);
      run.current = null;
    };
    run.current = { stop };
    draw(frameAt(0, move));
    tick();
  };

  useLayoutEffect(() => {
    if (mode !== "play") {
      settle();
      return undefined;
    }
    play(true);
    return () => run.current?.stop();
  }, []);

  // If the loop is stopped before the end (the page goes away), the word is shown plainly.
  useEffect(() => () => settle(), []);

  const replay = () => {
    if (mode !== "play" || run.current) return;
    play(false);
  };

  const still = mode !== "play";
  return html`<div class=${`intro-mark ${still ? "is-still" : ""}`} ref=${root} data-reveal=${still ? "still" : "playing"}
      data-testid="intro-mark" onClick=${replay} title=${still ? undefined : "Play the opening again"}>
    <span class="visually-hidden">${WORD}</span>
    <svg class="wr-svg" viewBox=${`0 0 ${VIEW.w} ${VIEW.h}`} aria-hidden="true" focusable="false">
      ${!still && html`<defs>
        <filter id="wr-glass" x="-6%" y="-25%" width="112%" height="150%" color-interpolation-filters="sRGB">
          <feTurbulence type="fractalNoise" baseFrequency="0.006 0.018" numOctaves="1" seed="7" result="wave" />
          <feDisplacementMap class="wr-bend" in="SourceGraphic" in2="wave" scale="16" xChannelSelector="R" yChannelSelector="G" result="bent" />
          <feColorMatrix in="bent" type="matrix" values="0 0 0 0 0.96  0 0 0 0 0.32  0 0 0 0 0.58  0 0 0 0.6 0" result="warmTint" />
          <feOffset class="wr-warm" in="warmTint" dx="-4.5" dy="0" result="warm" />
          <feColorMatrix in="bent" type="matrix" values="0 0 0 0 0.26  0 0 0 0 0.52  0 0 0 0 1  0 0 0 0.6 0" result="coolTint" />
          <feOffset class="wr-cool" in="coolTint" dx="4.5" dy="0" result="cool" />
          <feBlend in="warm" in2="cool" mode="screen" result="fringe" />
          <feMerge><feMergeNode in="fringe" /><feMergeNode in="bent" /></feMerge>
        </filter>
        <linearGradient id="wr-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#ffffff" stop-opacity="0.62" />
          <stop offset="1" stop-color="#ffffff" stop-opacity="0.18" />
        </linearGradient>
        <linearGradient id="wr-light" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stop-color="#ffffff" stop-opacity="0" />
          <stop offset="0.5" stop-color="#ffffff" stop-opacity="0.55" />
          <stop offset="1" stop-color="#ffffff" stop-opacity="0" />
        </linearGradient>
        <clipPath id="wr-clip"><rect x=${TILE.x} y=${TILE.y} width=${TILE.w} height=${TILE.h} rx=${TILE.r} /></clipPath>
        <filter id="wr-shadow" x="-10%" y="-30%" width="120%" height="170%">
          <feDropShadow dx="0" dy="10" stdDeviation="14" flood-color="#342858" flood-opacity="0.16" />
        </filter>
      </defs>`}
      ${!still && html`<g class="wr-bent" opacity="0" clip-path="url(#wr-clip)">
        <text class="wr-word" x=${VIEW.w / 2} y=${VIEW.base} text-anchor="middle" font-size=${VIEW.size}
          textLength=${VIEW.length} lengthAdjust="spacing" filter="url(#wr-glass)">${WORD}</text>
      </g>`}
      <text class="wr-word wr-crisp" x=${VIEW.w / 2} y=${VIEW.base} text-anchor="middle" font-size=${VIEW.size}
        textLength=${VIEW.length} lengthAdjust="spacing" opacity=${still ? "1" : "0"}>${WORD}</text>
      ${!still && html`<g class="wr-tile" opacity="0">
        <rect x=${TILE.x} y=${TILE.y} width=${TILE.w} height=${TILE.h} rx=${TILE.r} fill="url(#wr-fill)" filter="url(#wr-shadow)" />
        <g clip-path="url(#wr-clip)">
          <rect class="wr-shine" x=${TILE.x - 260} y=${TILE.y} width="220" height=${TILE.h} fill="url(#wr-light)" transform="skewX(-18)" />
        </g>
        <rect x=${TILE.x + 0.75} y=${TILE.y + 0.75} width=${TILE.w - 1.5} height=${TILE.h - 1.5} rx=${TILE.r - 0.75}
          fill="none" stroke="#ffffff" stroke-opacity="0.9" stroke-width="1.5" />
        <path d=${`M ${TILE.x + TILE.r} ${TILE.y + 3} H ${TILE.x + TILE.w - TILE.r}`} stroke="#ffffff" stroke-opacity="0.95" stroke-width="2" stroke-linecap="round" />
      </g>`}
    </svg>
  </div>`;
}
