/**
 * The product spine on screen: one question, five answers (docs/modules/web.md, "The five
 * answers on screen").
 *
 *   SpineStrip    a thin strip at the top of the Methods & GitHub page (the tool's screens
 *                 carry the same facts in the left panel instead: its line, and its foot, ui/controls.js):
 *                 `State · scenario · frozen at <as-of> · run <id>` and the five answers as
 *                 steps (Question, Answer, Where and why, How sure, Use it), the step this
 *                 screen owns marked (`aria-current="step"`). Each step is a link to the screen
 *                 that owns it; "Use it" opens the right panel's Share and export menu. On a
 *                 phone the strip keeps one line: the state, the scenario and the marked step.
 *   NextQuestion  the "Next question" link at the end of each screen's right panel: the screen
 *                 that owns the next answer, named as the left panel's "Show" rows name it.
 *   EvidenceChip  the one evidence-grade chip beside a headline number. It reads the map
 *                 reply's `decision.coverage` (the engine's coverage counts per class word,
 *                 assumptions/decision.yaml: Good / Partial / Thin) and, when the payload names
 *                 one, `decision.coverage.grade`. It links to the Methods page's Evidence grade
 *                 part (answer 4).
 *
 * Nothing here makes a number. The as-of date is the run's own (`asOf`), the run id is the
 * same string the Ask box and the exports print (lib/answers.js `runId`: state, scenario key,
 * code / data / assumption hashes, seed, draws), and the chip prints the engine's counts and
 * words as they come. Styles: css/spine.css.
 */
import "../../css/spine.css";
import { signal } from "@preact/signals";
import { reformById } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { asOf } from "../lib/api.js";
import { BENCHMARKS, presetOf, runId, runKey } from "../lib/answers.js";
import { shortRun } from "../lib/ask-links.js";
import { useRun } from "../lib/data.js";
import { html } from "../lib/html.js";
import { defaultReform, hrefFor, route, scenario } from "../state/store.js";

/** The five answers, in the order every surface uses (same words as the tour and the docs). */
export const ANSWERS = [
  { id: "question", label: "Question", n: 1 },
  { id: "answer", label: "Answer", n: 2 },
  { id: "where-why", label: "Where and why", n: 3 },
  { id: "how-sure", label: "How sure", n: 4 },
  { id: "use", label: "Use it", n: 5 },
];

/** The answer each screen owns (the step the strip marks). */
export const SCREEN_ANSWER = {
  state: "answer",
  reform: "where-why",
  place: "where-why",
  compare: "how-sure",
  method: "how-sure",
};

/** Where each answer lives: the screen (and parameter) its step links to. */
function ownerHref(id) {
  if (id === "question" || id === "answer") return hrefFor("state");
  if (id === "where-why") return hrefFor("place");
  if (id === "how-sure") return hrefFor("method");
  return "";
}

/**
 * The next question per screen: State (the answer) → Place (where) → Reform (why) → Methods
 * (how sure) → back to the tool to use it. Compare (answers 2 and 4 for all five) → Methods.
 */
export function nextOf(name) {
  switch (name) {
    case "state":
      return { label: "where do the homes go?", answer: "One place", href: hrefFor("place") };
    case "place":
      return { label: "why this many?", answer: "How it works", href: hrefFor("reform", defaultReform()) };
    case "reform":
    case "compare":
      return { label: "how sure are we?", answer: "Methods", href: hrefFor("method"), jump: "confidence" };
    case "method":
      return { label: "share and export", answer: "The answer", href: hrefFor("state") };
    default:
      return null;
  }
}

/** A part of the Methods page to open on arrival (set by the chip and the Next link). */
export const methodJump = signal("");

/**
 * The grade chip last pressed ({text, sentence}), so the Methods Evidence grade part can open
 * with the chip's own word and the server's sentence about it.
 */
export const chipNote = signal(null);

/** The scenario's words: "Baseline (current law)", one reform's name, "All five reforms", "3 reforms". */
export function scenarioWords(reforms) {
  if (!reforms.length) return "Baseline (current law)";
  if (reforms.length === 1) return reformById(reforms[0])?.name || reforms[0];
  if (reforms.length === BENCHMARKS.length && BENCHMARKS.every((r) => reforms.includes(r))) return "All five reforms";
  return `${reforms.length} reforms`;
}

/** Open the right panel's Share and export menu (answer 5 lives in every screen's header). */
function openShare(ev) {
  const button = document.querySelector('[data-zone="right"] .dock-actions .share-menu > button');
  if (!button) return;
  ev.preventDefault();
  button.focus({ preventScroll: true });
  button.click();
}

/** The scenario this screen's numbers are for: on Reform, the reform alone. */
function shownScenario(name, param, sc) {
  if (name === "reform") return { state: sc.state, reforms: reformById(param) ? [param] : [], overrides: sc.overrides, preset: sc.preset };
  return sc;
}

/**
 * The strip. `name` is the screen in view. It reads the same run the screen reads (same key,
 * so no second request), for the as-of date and the run id.
 */
export function SpineStrip({ name }) {
  const r = route.value;
  const sc = scenario.value;
  const shown = shownScenario(name, r.param, sc);
  const run = useRun(shown, { skip: name === "reform" && !shown.reforms.length });
  const data = run.data;
  const when = data ? asOf(data) : null;
  const id = data?.hashes ? runId(data, runKey(shown.reforms, shown.overrides || {}, BENCHMARKS, presetOf(shown))) : "";
  const here = SCREEN_ANSWER[name] || "";
  return html`<nav class="spine" aria-label="Where this screen sits" data-testid="spine-strip">
    <p class="spine-meta">
      <span class="spine-state">${stateName(sc.state)}</span>
      <span class="spine-scenario" data-testid="spine-scenario">${scenarioWords(shown.reforms)}</span>
      ${when && html`<span class="spine-asof" data-testid="spine-asof">frozen at ${when}</span>`}
      ${id && html`<span class="spine-run" data-testid="spine-run" title=${id}>run <code>${shortRun(id)}</code></span>`}
    </p>
    <ol class="spine-steps">
      ${ANSWERS.map((a) => {
        const on = a.id === here;
        const href = a.id === "use" ? "#" : ownerHref(a.id);
        return html`<li key=${a.id} class=${`spine-step ${on ? "is-current" : ""}`} data-step=${a.id}>
          <a href=${href} aria-current=${on ? "step" : undefined}
            onClick=${a.id === "use" ? openShare : a.id === "how-sure" ? () => (methodJump.value = "confidence") : undefined}>
            <span class="spine-n" aria-hidden="true">${a.n}</span><span class="spine-label">${a.label}</span>
          </a>
        </li>`;
      })}
    </ol>
  </nav>`;
}

/** "Next question": the last line of each screen's right panel. */
export function NextQuestion({ name = route.value.name }) {
  const next = nextOf(name);
  if (!next) return null;
  return html`<p class="spine-next" data-testid="next-question">
    <a class="btn btn-quiet btn-xs" href=${next.href} onClick=${() => next.jump && (methodJump.value = next.jump)}>
      <span class="spine-next-kicker">Next question</span>
      <span class="spine-next-q">${next.answer}: ${next.label}</span>
    </a>
  </p>`;
}

/**
 * The evidence grade beside a headline number. `map` is the map hook ({data}) or reply of the
 * same scenario. Nothing shows when the reply has no coverage block (the baseline alone).
 */
export function EvidenceChip({ map, reforms = null }) {
  const reply = map?.data !== undefined ? map.data : map;
  const cov = reply?.decision?.coverage;
  // A package (all five) has no one grade of its own: the chip says so and opens the Methods
  // part where each reform's grade is listed, so every headline carries a grade chip.
  if (!cov && (reforms?.length || 0) > 1 && reply) {
    return html`<a class="grade-chip" href=${hrefFor("method")} data-testid="grade-chip" data-package="true"
        title="Each reform has its own evidence grade; a package is only as sure as its weakest part."
        onClick=${() => (methodJump.value = "confidence")}>
      <span class="grade-chip-dot" aria-hidden="true"></span>Evidence grade: see each reform
    </a>`;
  }
  if (!cov) return null;
  const grade = cov.grade?.word || cov.grade || "";
  const counts = (cov.counts || []).map((c) => `${c.word} ${c.count}`).join(" · ");
  const text = grade ? `Evidence grade: ${grade}` : `Evidence grade: ${counts} counties`;
  return html`<a class="grade-chip" href=${hrefFor("method")} data-testid="grade-chip"
      title=${cov.sentence || ""} onClick=${() => {
        chipNote.value = { text, sentence: cov.sentence || "" };
        methodJump.value = "confidence";
      }}>
    <span class="grade-chip-dot" aria-hidden="true"></span>${text}
  </a>`;
}

/**
 * One folded section of the spine (Variants under the answer, Background on Place): a closed
 * `<details>` with a title and a short tag that says what it is not ("never the headline",
 * "not in the estimate").
 */
export function SpineFold({ id, title, tag = "", open = false, onToggle = null, children }) {
  return html`<details class=${`spine-fold spine-${id}`} id=${`spine-${id}`} data-testid=${id} open=${open}
      onToggle=${onToggle ? (e) => e.currentTarget.open !== open && onToggle(e.currentTarget.open) : undefined}>
    <summary><span>${title}</span>${tag && html`<span class="spine-fold-tag">${tag}</span>`}</summary>
    <div class="spine-fold-body">${children}</div>
  </details>`;
}
