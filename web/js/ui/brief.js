/**
 * The brief preview (under "Use it" on Reform, at the end of Results on State; it was a tab of
 * its own): the scenario's slide deck as a column of small slide cards, live.
 *
 * The cards are the same slides as the Slides view (the engine's `explanation.slides` of the
 * run the panel already shows), drawn small by the shared slide face. When the scenario
 * changes, the run changes and the cards follow. Each card plays its entry as it scrolls into
 * view: numbers fade in with the engine's final text, bars draw in, sentences fade in (all off with
 * reduced motion). Pressing a card opens the full Slides view at that slide.
 */
import { deckOf } from "../content/slides.js";
import { html, useRef, useState } from "../lib/html.js";
import { hrefFor, scenario, slideStart } from "../state/store.js";
import { Empty, Status } from "./bits.js";
import { useReveal } from "./motion.js";
import { SlideFace, stampFor } from "./slide-face.js";

function BriefCard({ slide, index, total, stamp, play }) {
  const ref = useRef(null);
  useReveal(ref, { key: play });
  return html`<li class="brief-card" style=${`--n: ${Math.min(index, 8)}`}>
    <div class="brief-frame" ref=${ref} aria-hidden="true">
      <${SlideFace} slide=${slide} index=${index} total=${total} stamp=${stamp} />
    </div>
    <a class="brief-open" href=${hrefFor("slides")} onClick=${() => {
      slideStart.value = index;
    }}>
      <span class="brief-num">${index + 1}</span>
      <span class="brief-title">${slide.title}</span>
      <span class="brief-go">Open</span>
    </a>
  </li>`;
}

/** The live slide preview of a run (`run` is a useRun state). */
export function BriefPreview({ run }) {
  const deck = deckOf(run.data);
  const stamp = stampFor(run.data, scenario.value);
  const play = `${stamp.assumptions}${stamp.data}${deck.length}`;
  return html`<div class="brief">
    ${!run.data && html`<${Status} state=${run} what="the slides" />`}
    ${run.data && !deck.length && html`<${Empty} kind="unknown">The engine sent no slides for this scenario.<//>`}
    ${deck.length > 0 &&
    html`<p class="brief-lead">The ${deck.length} slides of this scenario, live. Press one to open it full size.</p>
      <ol class="brief-list">
        ${deck.map((s, i) => html`<${BriefCard} key=${`${play}-${i}`} slide=${s} index=${i} total=${deck.length}
          stamp=${stamp} play=${play} />`)}
      </ol>`}
  </div>`;
}

/**
 * The brief preview folded: "Preview the slides". Its cards are drawn (and the run with drivers
 * asked for) only once it is opened; `onOpen(true|false)` tells the panel, `run` is the run to
 * show (a useRun state).
 */
export function BriefFold({ run, onOpen = null }) {
  const [open, setOpen] = useState(false);
  return html`<details class="brief-fold fold-one" data-testid="brief-fold" open=${open}
      onToggle=${(e) => {
        const now = e.currentTarget.open;
        setOpen(now);
        onOpen?.(now);
      }}>
    <summary class="brief-fold-sum">Preview the slides of this view</summary>
    ${open && html`<${BriefPreview} run=${run} />`}
  </details>`;
}
