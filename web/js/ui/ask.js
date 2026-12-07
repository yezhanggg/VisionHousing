/**
 * "Ask about this run": the question box in the bottom-left corner of the map.
 *
 * A reader types a plain question, or picks a suggested one for the state, and gets an answer
 * card built from this run's own records. There is no language model behind it: the resolver
 * (lib/answers.js) matches the question to one fixed intent by words from
 * assumptions/answers.yaml (copied to content/answers.json) and fills a template with text
 * copied from the records the screens already read (lib/api.js: the live back end, or the
 * static site's files). Every number in an answer is a record's shown value, with its period,
 * units, likely range, comparison, sources and the run id.
 *
 * Privacy: the question is answered inside this page. It is never sent to the back end or
 * anywhere else, and it is not kept (not in the address, not in browser storage). Only the
 * records are fetched, the same ones the screens fetch.
 *
 * The look is a small chat: above, the question asked (a soft bubble on the right), a pill
 * "Looked up N records ›" that opens the list of the lookups this answer really made (each
 * call to the reader below, in order: a dot while it loads, a check when it is read, a dash
 * when this build does not hold it), then the answer and its run line. Below, a rounded
 * composer: a two-line text box that grows to five lines, and a round send button that turns
 * into a stop square while the answer is being read. There is no model and no "thinking": an
 * answer with no lookup (a question this box cannot answer) shows no steps at all.
 *
 * The optional Ask assistant: when the live server says it is on (GET /api/v1/ask/status), the
 * box's body is the assistant's chat panel instead (ui/ask-chat.js), with a "Fixed-rule
 * answers" switch back to this body (which then offers "Use the AI assistant"). When it is off
 * (no model key, an older server, or the static site, which never asks), this box is exactly
 * as described above. The fixed-rule answers never use a model. On the hosted site, when its
 * assistant is off or an ask fails, this body comes back with one line saying so and answers
 * the question that failed (ui/ask-chat.js `fallback`).
 *
 * Accessibility: the box opens with its toggle button (closed by default; whether it is open is
 * this browser's preference) and then puts focus in its text box; Escape inside the box closes
 * it and gives focus back to the toggle; the text box has a label; Enter asks, Shift+Enter
 * starts a new line, and Enter while an input method is composing is left to it; suggested
 * questions are buttons; the answer is read out through a polite live region; the steps pill
 * and "Show the record" are disclosure buttons. With reduced motion nothing fades or slides.
 */
import { Gap } from "./gap.js";
import table from "../content/answers.json";
import { api, budgetGrid, implementationRows, runBody } from "../lib/api.js";
import { resolve, UnavailableError } from "../lib/answers.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { prefs, route, scenario, setPref } from "../state/store.js";
import { viewScenario } from "./actions.js";
import { Icon } from "./icons.js";
import { ChatBody, fallback, useAssistantOn } from "./ask-chat.js";
import "../../css/ask.css";

/** Anything the build cannot read becomes "not in this run" for the resolver. */
function held(promise) {
  return Promise.resolve(promise).catch((err) => {
    throw new UnavailableError(err?.message || "");
  });
}

/** The resolver's reader over lib/api.js (live back end or static files, as this build is). */
export const apiReader = {
  run: (sc, drivers) => held(api.run(runBody(sc, drivers ? { drivers: true } : {}))),
  validation: (st) => held(api.validation(st)),
  permitYears: (st) => held(api.permitYears(st)),
  implementation: (st, reform, geoid) => held(implementationRows(st, reform, geoid)),
  dials: (st) => held(api.comparisons(st, "dials")),
  reportCard: (st) => held(api.reportCard(st)),
  budgetGrid: (st) => held(budgetGrid(st)),
  ranking: (st) => held(api.comparisons(st, "ranking")),
  ledger: (st) => held(api.ledger({ state: st })),
  download: (sc) => Promise.resolve(api.exportUrl("csv", sc)).catch(() => ""),
};

/**
 * The words for each lookup the reader makes (`n` calls of the same kind are one step). The
 * download link is made, not looked up, so it is not a step.
 */
const LOOKUP_WORDS = {
  run: (n) => (n > 1 ? `Read ${n} saved runs` : "Read this run"),
  validation: () => "Read the baseline back-test",
  permitYears: () => "Read the permits by year",
  implementation: () => "Read the local rules table",
  dials: () => "Read the policy dials",
  reportCard: () => "Read the data report card",
  budgetGrid: () => "Read the budget grid",
  ranking: () => "Read the reform ranking",
  ledger: () => "Checked the assumptions ledger",
};

/**
 * Wrap `reader` so each lookup becomes a step: `onSteps` gets the list after every change, as
 * [{kind, label, n, pending, missing}]. Only what the resolver really asks for is listed.
 */
export function tracedReader(reader, onSteps) {
  const rows = [];
  const push = () => onSteps(rows.map((r) => ({ ...r, label: LOOKUP_WORDS[r.kind](r.n) })));
  const out = { ...reader };
  for (const kind of Object.keys(LOOKUP_WORDS)) {
    if (typeof reader[kind] !== "function") continue;
    out[kind] = (...args) => {
      let row = rows.find((r) => r.kind === kind);
      if (!row) {
        row = { kind, n: 0, pending: 0, missing: false };
        rows.push(row);
      }
      row.n += 1;
      row.pending += 1;
      push();
      const settle = (missing) => {
        row.pending -= 1;
        row.missing = row.missing || missing;
        push();
      };
      return Promise.resolve(reader[kind](...args)).then(
        (v) => {
          settle(false);
          return v;
        },
        (err) => {
          settle(true);
          throw err;
        },
      );
    };
  }
  return out;
}

const STATUS_WORD = {
  answered: "From this run",
  unknown: "Not known from this run",
  out_of_range: "Out of range",
  unavailable: "Not in this run",
  unsupported: "Can't answer",
};

/** Answers with no number take the app-wide gap word and mark (ui/gap.js). */
const GAP_OF = { unknown: "unknown", unavailable: "not_built", out_of_range: "not_applicable" };

/** A record's shown value as text (it is already text in the record; only joined here). */
function shownText(shown) {
  if (typeof shown === "string") return shown;
  if (Array.isArray(shown)) return shown.map((x) => (x && typeof x === "object" ? `${x.year}: ${x.shown}` : String(x))).join("; ");
  if (shown && typeof shown === "object") return Object.entries(shown).map(([k, v]) => `${k.toUpperCase()} ${v}`).join(" · ");
  return "";
}

function Record({ rec }) {
  const extra = [
    rec.unit && `unit: ${rec.unit}`,
    rec.start && `start: ${rec.start}`,
    rec.verified_on && `checked: ${rec.verified_on}`,
    rec.value_state && `value state: ${rec.value_state}`,
  ].filter(Boolean);
  return html`<li class="ask-record">
    <code class="ask-record-id">${rec.id}</code>
    ${rec.name && html`<span class="ask-record-name">${rec.name}</span>`}
    ${shownText(rec.shown) && html`<span class="ask-record-shown">${shownText(rec.shown)}</span>`}
    ${extra.length > 0 && html`<span class="ask-record-meta">${extra.join(" · ")}</span>`}
    ${rec.formula && html`<span class="ask-record-formula">${rec.formula}</span>`}
    ${(rec.source_ids || []).length > 0 && html`<span class="ask-record-meta">sources: ${rec.source_ids.join(", ")}</span>`}
    ${(rec.urls || []).map((u) => html`<a class="ask-link" href=${u} target="_blank" rel="noopener noreferrer">${u}</a>`)}
  </li>`;
}

/**
 * The lookups of one answer: a pill "Looked up N records ›" that opens a short timeline. While
 * the answer is being read the timeline is open and each step shows a dot until it is read.
 */
function Steps({ steps, busy }) {
  const [open, setOpen] = useState(false);
  if (!steps.length) return null;
  const n = steps.reduce((k, s) => k + s.n, 0);
  const shown = busy || open;
  const word = busy ? "Looking up the records" : `Looked up ${n} ${n === 1 ? "record" : "records"}`;
  return html`<div class=${`ask-steps ${shown ? "is-open" : ""}`} data-testid="ask-steps">
    <button type="button" class="ask-steps-pill" aria-expanded=${shown ? "true" : "false"} aria-controls="ask-steps-list"
        disabled=${busy} onClick=${() => setOpen(!open)}>
      <span>${word}</span><${Icon} name="chevronRight" size=${13} />
    </button>
    <ol class="ask-steps-list" id="ask-steps-list" hidden=${!shown}>
      ${steps.map((s, i) => html`<li class=${`ask-step ${s.pending ? "is-busy" : s.missing ? "is-missing" : "is-done"}`}
          style=${`--i: ${i}`} data-kind=${s.kind}>
        <span class="ask-step-mark" aria-hidden="true">${s.pending ? "" : s.missing ? "–" : html`<${Icon} name="check" size=${11} />`}</span>
        <span class="ask-step-text">${s.label}${!s.pending && s.missing ? " (not in this build)" : ""}</span>
        <span class="visually-hidden">${s.pending ? ": reading" : s.missing ? "" : ": done"}</span>
      </li>`)}
    </ol>
  </div>`;
}

function AnswerCard({ answer, onAsk }) {
  const [open, setOpen] = useState(false);
  const id = "ask-records";
  return html`<article class=${`ask-answer is-${answer.status}`} data-testid="ask-answer" data-intent=${answer.intent}
      data-status=${answer.status} aria-labelledby="ask-answer-title">
    <header class="ask-answer-head">
      <h3 id="ask-answer-title" class="ask-answer-title">${answer.title}</h3>
      <span class="ask-status">${GAP_OF[answer.status]
        ? html`<${Gap} kind=${GAP_OF[answer.status]} testid="ask-gap">${STATUS_WORD[answer.status].toLowerCase()}<//>`
        : STATUS_WORD[answer.status] || answer.status}</span>
    </header>
    <div class="ask-answer-text" data-testid="ask-answer-text">
      ${answer.lines.map((line) => html`<p>${line}</p>`)}
    </div>
    ${answer.status !== "unsupported" && answer.status !== "unavailable" && html`<p class="ask-meta">
      <a class="ask-link" href=${answer.link}>Open this exact view</a>
      ${answer.download && html` · <a class="ask-link" href=${answer.download} download>Download the table</a>`}
    </p>`}
    ${answer.run_id && html`<div class="ask-note">
      <span>From this run's records${answer.period ? ` · ${answer.period}` : ""}</span>
      <details class="ask-details">
        <summary>Run details</summary>
        <p class="ask-meta">Run id <code data-testid="ask-run-id">${answer.run_id}</code></p>
      </details>
    </div>`}
    ${answer.records.length > 0 && html`<button type="button" class="btn btn-quiet btn-xs ask-show" aria-expanded=${open ? "true" : "false"}
        aria-controls=${id} onClick=${() => setOpen(!open)}>${open ? "Hide the record" : "Show the record"}</button>`}
    ${answer.records.length > 0 && html`<div id=${id} class="ask-records" hidden=${!open}>
      <ul>${answer.records.map((rec) => html`<${Record} rec=${rec} />`)}</ul>
      ${answer.sources.length > 0 && html`<p class="ask-sources-title">Sources</p>
      <ul class="ask-sources">${answer.sources.map((s) => html`<li>
        ${s.url ? html`<a class="ask-link" href=${s.url} target="_blank" rel="noopener noreferrer">${s.citation}</a>` : s.citation}
      </li>`)}</ul>`}
    </div>`}
    ${answer.offers.length > 0 && html`<div class="ask-offers" role="group" aria-label="Questions this box can answer">
      ${answer.offers.map((o) => html`<button type="button" class="btn btn-quiet btn-xs ask-chip" onClick=${() => onAsk(o)}>${o}</button>`)}
    </div>`}
  </article>`;
}

/**
 * The view on screen, as the resolver reads it: the same scenario the exports use
 * (ui/actions.js `viewScenario`), so on Reform the question box answers for the reform shown
 * (a benchmark, a state bill or an extra scenario) and on Compare for the five together.
 */
export function contextOf(county) {
  const r = route.value;
  const sc = viewScenario(scenario.value, r);
  return {
    state: sc.state,
    reforms: [...(sc.reforms || [])],
    overrides: { ...(sc.overrides || {}) },
    preset: sc.preset || "central",
    route: r.name || "state",
    param: r.param || "",
    county: r.name === "place" ? String(r.param || "").slice(0, 5) : county || "",
  };
}

/** The text box grows with its text, from two lines to five (64 to 120 px, css/ask.css). */
function useGrow(ref, value) {
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(120, Math.max(64, el.scrollHeight))}px`;
  }, [value]);
}

export function AskBox({ county = "" }) {
  const open = prefs.value.chatOpen;
  const st = scenario.value.state;
  const [question, setQuestion] = useState("");
  const [shown, setShown] = useState("");
  const [answer, setAnswer] = useState(null);
  const [steps, setSteps] = useState([]);
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  const asked = useRef(0);
  // The optional Ask assistant (ui/ask-chat.js): on only when the live server says so; the
  // reader can switch back to the fixed-rule answers at any time.
  const ai = useAssistantOn();
  const [fixed, setFixed] = useState(false);
  const chat = ai && !fixed;
  const switching = useRef(false);
  const toggle = useRef(null);
  const input = useRef(null);
  const thread = useRef(null);
  const bubble = useRef(null);
  useGrow(input, question);
  // The open box's height, for the left panel to make room above it (css/ask.css).
  const root = useRef(null);
  useLayoutEffect(() => {
    const el = root.current;
    const hud = el?.closest(".hud");
    if (!el || !hud) return undefined;
    const put = () => hud.style.setProperty("--ask-h", `${Math.round(el.getBoundingClientRect().height)}px`);
    put();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(put);
    ro?.observe(el);
    return () => ro?.disconnect();
  }, []);
  // Set when the toggle opens the box, so focus moves to the text box once it is shown.
  const opening = useRef(false);
  useEffect(() => {
    if (open && opening.current) input.current?.focus();
    opening.current = false;
  }, [open]);
  // Switching between the assistant and the fixed-rule answers keeps focus in the text box.
  useEffect(() => {
    if (switching.current) input.current?.focus();
    switching.current = false;
  }, [chat]);
  const pickFixed = (on) => {
    switching.current = true;
    setFixed(on);
  };
  // A new exchange starts at its question.
  useLayoutEffect(() => {
    const box = thread.current;
    const q = bubble.current;
    if (box && q) box.scrollTop = Math.max(0, q.offsetTop - box.offsetTop - 4);
  }, [shown, answer]);
  const onKey = (e) => {
    if (e.key !== "Escape" || !open) return;
    e.preventDefault();
    setPref({ chatOpen: false });
    toggle.current?.focus();
  };
  const suggestions = table.suggestions[st] || table.suggestions.default;

  const ask = async (text) => {
    const q = String(text || "").trim();
    if (!q || busy) return;
    setShown(q);
    setQuestion("");
    setAnswer(null);
    setSteps([]);
    const n = ++asked.current;
    const mine = (fn) => (v) => n === asked.current && fn(v);
    setBusy(true);
    setSaid("Working on the answer from this run's records.");
    try {
      const reply = await resolve(q, contextOf(county), tracedReader(apiReader, mine(setSteps)), table);
      if (n !== asked.current) return;
      setAnswer(reply);
      setSaid(`${reply.title}. ${reply.text}`);
    } catch {
      if (n !== asked.current) return;
      setAnswer(null);
      setSaid("The answer could not be built. Try again.");
    } finally {
      if (n === asked.current) setBusy(false);
    }
  };
  // Hosted site: a failed AI ask comes back here; the fixed rules answer the same question.
  const waiting = fallback.value.question;
  useEffect(() => {
    if (chat || !waiting) return;
    fallback.value = { ...fallback.value, question: "" };
    ask(waiting);
  }, [chat, waiting]);
  // Stop: the answer being read is dropped (its lookups finish unseen); the question comes back.
  const stop = () => {
    asked.current += 1;
    setBusy(false);
    setQuestion(shown);
    setShown("");
    setSteps([]);
    setSaid("Stopped.");
    input.current?.focus();
  };
  const onEnter = (e) => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing || e.keyCode === 229) return;
    e.preventDefault();
    ask(question);
  };

  // The send and Stop buttons carry separate keys. A reused button would already be the
  // submit button when a real click's default action runs, and the form would ask again
  // right after Stop.
  return html`<section class=${`chat ask ${open ? "is-open" : ""}`} data-zone="chat" aria-label="Ask about this run" onKeyDown=${onKey}
      ref=${root}>
    <button type="button" class="chat-toggle" aria-expanded=${open ? "true" : "false"} aria-controls="chat-body" ref=${toggle}
        onClick=${() => {
          opening.current = !open;
          setPref({ chatOpen: !open });
        }}>
      <${Icon} name="chat" size=${16} /><span class="chat-title">Ask<span class="chat-more"> about this run</span></span>
      ${chat
        ? html`<span class="ask-badge ask-badge-ai" title="AI assistant: answers only from this run's records"><span>AI</span>
            <span class="ask-badge-room" aria-hidden="true">Fixed answers</span></span>`
        : html`<span class="ask-badge" title="Answers come from fixed rules and this run's records; no AI model writes them">Fixed answers</span>`}
      <${Icon} name=${open ? "chevronDown" : "chevronUp"} size=${14} />
    </button>
    ${chat
      ? html`<${ChatBody} open=${open} inputRef=${input} context=${() => contextOf(county)} onFixed=${() => pickFixed(true)} />`
      : html`<div class="chat-body ask-body" id="chat-body" hidden=${!open}>
      ${fallback.value.notice && html`<p class="ask-fallback" role="note" data-testid="ask-fallback">${fallback.value.notice}</p>`}
      <div class="ask-thread" ref=${thread}>
        ${shown && html`<p class="ask-q" ref=${bubble} data-testid="ask-question"><span class="visually-hidden">You asked: </span>${shown}</p>`}
        ${shown && html`<${Steps} key=${asked.current} steps=${steps} busy=${busy} />`}
        ${busy && !steps.length && html`<p class="ask-busy">Reading this run's records…</p>`}
        ${answer && !busy && html`<${AnswerCard} key=${asked.current} answer=${answer} onAsk=${ask} />`}
        ${!answer && !busy && html`<div class="ask-offers" role="group" aria-label="Suggested questions">
          ${suggestions.map((s) => html`<button type="button" class="btn btn-quiet btn-xs ask-chip" onClick=${() => ask(s)}>${s}</button>`)}
        </div>`}
      </div>
      <form class="ask-form" role="search" aria-label="Ask a question about this run" onSubmit=${(e) => {
        e.preventDefault();
        ask(question);
      }}>
        <label class="visually-hidden" for="chat-input">Your question about this run</label>
        <textarea id="chat-input" ref=${input} class="chat-input ask-input" rows="2" maxlength="500" autocomplete="off"
          placeholder="Ask about this run" value=${question} onInput=${(e) => setQuestion(e.currentTarget.value)}
          onKeyDown=${onEnter} aria-describedby="ask-privacy"></textarea>
        ${busy
          ? html`<button type="button" key="stop" class="ask-go ask-send is-stop" aria-label="Stop" title="Stop" onClick=${stop}>
              <span class="ask-stop" aria-hidden="true"></span></button>`
          : html`<button type="submit" key="ask" class="ask-go ask-send" aria-label="Ask" title="Ask (Enter)" disabled=${!question.trim()}>
              <${Icon} name="arrowUp" size=${16} /></button>`}
      </form>
      <p class="ask-privacy" id="ask-privacy">Answered in this page from this run's records by fixed rules (no AI).
        Your question is not sent anywhere or kept. Enter asks; Shift+Enter starts a new line.</p>
      ${ai && html`<button type="button" class="ask-chat-link ask-use-ai" data-testid="ask-use-ai" onClick=${() => pickFixed(false)}>Use the AI assistant</button>`}
      <p class="visually-hidden" role="status" aria-live="polite" data-testid="ask-live">${said}</p>
    </div>`}
  </section>`;
}
