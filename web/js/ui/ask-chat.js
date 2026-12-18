/**
 * The Ask assistant's chat panel: the body of the "Ask" box (ui/ask.js). There is no other
 * form of the box and no list of ready-made questions: the reader types a question.
 *
 * What it does: the reader types a question; the panel sends it with the earlier turns of this
 * chat and the view on screen (state, reforms, overrides, preset, screen, county: `contextOf`
 * in ui/ask.js) to POST /api/v1/ask. The server runs the model and its tools; the panel shows
 * the answer as plain text, the screens and sources its tool steps cite as chips, a note when
 * the answer was cut short (`stop`), and "Explain more" under the last answer. "How it was
 * answered" lists the steps (tool, sources, run id). Errors with a meaning of their own (too
 * many questions, today's limit, the model service) are plain words with "Try again" where it
 * helps.
 *
 * Off or out of reach: when the status says the assistant is off (no model key, the hosted
 * function's ASK_LIVE=off, the assistant setting off, a static build without the hosted
 * function) or an ask cannot reach it (no assistant address, no connection), the panel shows
 * one line, "The assistant is not available right now." (lib/ask-links.js NOT_AVAILABLE), and
 * gives the question back to the text box, so Enter tries again. There is no other answer.
 *
 * The hosted site (lib/api.js ASK_HOSTED): the static site asks its own /api/ask function,
 * which runs the same assistant over the run files the site serves.
 *
 * Every answer carries the line "AI answer".
 *
 * Safety: the answer is never read as HTML. Every link is built by lib/ask-links.js from the
 * steps the server reports (tool name, checked input, source ids), and only to a screen of
 * this page.
 *
 * Privacy: the question and the context are sent to this site's own server, which sends them
 * to the model provider; the footer says so before the first question. The chat lives in this
 * page only (a module signal, so it survives a move between screens); it is not kept in the
 * address or in browser storage, and a reload clears it.
 *
 * Accessibility: the text box has a label; Enter asks, Shift+Enter starts a new line; the
 * answer (or the error, or the "not available" line) is read out through a polite live
 * region; chips are links, steps a disclosure; "Explain more" and "Try again" put focus back
 * in the text box. Reduced motion: nothing fades or pulses.
 */
import { signal } from "@preact/signals";
import { reformById, REFORM_IDS } from "../content/reforms.js";
import { STATE_CODES } from "../content/states.js";
import { CAN_ASK, askChat, askStatus } from "../lib/api.js";
import {
  NOT_AVAILABLE, blocks, cutWords, errorWords, messagesFor, paragraphs, screenLinks, shortRun, sourceChips, toolWords,
} from "../lib/ask-links.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { hrefFor } from "../state/store.js";
import { reducedMotion } from "./motion.js";
import { Icon } from "./icons.js";
import "../../css/ask-chat.css";

/**
 * "pending" until the status reply, then "on" or "off"; always "off" in a build that cannot
 * ask (CAN_ASK false). An answered ask makes it "on"; an ask that cannot reach the assistant
 * makes it "off".
 */
export const assistant = signal(CAN_ASK ? "pending" : "off");
let statusAsked = false;

/**
 * Ask the server once whether the assistant is on, and return "pending", "on" or "off"
 * (re-renders on change). A build that cannot ask never asks.
 */
export function useAssistant() {
  useEffect(() => {
    if (!CAN_ASK || statusAsked) return;
    statusAsked = true;
    askStatus().then((s) => {
      if (assistant.value === "pending") assistant.value = s.available ? "on" : "off";
    });
  }, []);
  return assistant.value;
}

/** This page's chat: [{id, q, ctx, reply, error, pending}], oldest first. Never stored. */
const turns = signal([]);
let nextId = 1;

const KNOWN = {
  states: STATE_CODES,
  reforms: REFORM_IDS,
  name: (id) => reformById(id)?.short || reformById(id)?.name || id,
};

const STATUS_WORDS = { ok: "read", not_found: "not in its data", unavailable: "not available", busy: "still working" };

/**
 * After a chip opens the Methods & GitHub page, bring the named section into view and put
 * focus on its heading (a folded section is opened first). The screen's cards load on their
 * own, so this looks for the section for a few seconds.
 */
function focusSection(id) {
  const end = performance.now() + 6000;
  const tick = () => {
    const el = document.getElementById(id);
    if (el && el.getBoundingClientRect().height > 0) {
      if (el.tagName === "DETAILS") el.open = true;
      el.scrollIntoView({ block: "start", behavior: reducedMotion() ? "auto" : "smooth" });
      const head = el.tagName === "DETAILS" ? el.querySelector("summary") : el.querySelector("h2");
      if (head && el.tagName !== "DETAILS") head.setAttribute("tabindex", "-1");
      head?.focus({ preventScroll: true });
      return;
    }
    if (performance.now() < end) setTimeout(tick, 150);
  };
  setTimeout(tick, 0);
}

function Chips({ reply, ctx }) {
  const links = screenLinks(reply.steps, ctx, KNOWN);
  const sources = sourceChips(reply.steps);
  if (!links.length && !sources.length) return null;
  const sourcesHref = hrefFor("method", "", { ...ctx, reforms: (ctx.reforms || []).filter((r) => REFORM_IDS.includes(r)) });
  return html`<ul class="ask-chat-chips" aria-label="Screens and sources" data-testid="ask-chat-chips">
    ${links.map((l) => html`<li key=${l.key}>
      <a class="ask-chat-chip is-screen" href=${hrefFor(l.route, l.param, l.scenario)} data-route=${l.route}
          onClick=${() => l.section && focusSection(l.section)}>
        <${Icon} name="link" size=${12} /><span>${l.label}</span>
      </a></li>`)}
    ${sources.map((s) => html`<li key=${`s:${s.id}`}>${s.kind === "source"
      ? html`<a class="ask-chat-chip is-source" href=${sourcesHref} data-source=${s.id} title="Open Sources on Methods & GitHub"
          onClick=${() => focusSection("provenance")}><${Icon} name="book" size=${12} /><span>${s.id}</span></a>`
      : html`<span class="ask-chat-chip is-doc" data-source=${s.id}><${Icon} name="page" size=${12} /><span>${s.id}</span></span>`}
    </li>`)}
  </ul>`;
}

function Steps({ reply }) {
  const steps = Array.isArray(reply.steps) ? reply.steps : [];
  return html`<details class="ask-details ask-chat-how">
    <summary>How it was answered</summary>
    <ol class="ask-chat-steps">
      ${steps.length === 0 && html`<li>No lookup: answered from the chat so far.</li>`}
      ${steps.map((s) => html`<li data-tool=${s.tool}>
        <span>${toolWords(s.tool)}${STATUS_WORDS[s.status] && s.status !== "ok" ? ` (${STATUS_WORDS[s.status]})` : ""}</span>
        ${s.run_id && html` <code title=${s.run_id}>${shortRun(s.run_id)}</code>`}
      </li>`)}
    </ol>
    ${(reply.runs || []).length > 0 && html`<p class="ask-meta">Run id <code data-testid="ask-chat-run">${reply.runs[0]}</code></p>`}
    ${reply.model && html`<p class="ask-meta">Model ${reply.model}</p>`}
  </details>`;
}

function Answer({ turn, last, busy, onMore }) {
  const reply = turn.reply;
  const cut = cutWords(reply.stop);
  return html`<article class="ask-answer ask-chat-answer" data-testid="ask-chat-answer" data-stop=${reply.stop || "end_turn"}>
    <div class="ask-answer-text ask-bubble">${blocks(reply.answer).map((b) =>
      b.list ? html`<ul>${b.items.map((i) => html`<li>${i}</li>`)}</ul>` : html`<p>${b.text}</p>`)}</div>
    <p class="ask-meta ask-chat-ai" data-testid="ask-chat-ai">AI answer. Check the cited record.</p>
    ${cut && html`<p class="ask-chat-cut" data-testid="ask-chat-cut">${cut}</p>`}
    <${Chips} reply=${reply} ctx=${turn.ctx} />
    <div class="ask-chat-foot">
      ${last && html`<button type="button" class="btn btn-quiet btn-xs ask-chat-more" disabled=${busy} onClick=${onMore}>Explain more</button>`}
      <${Steps} reply=${reply} />
    </div>
  </article>`;
}

function Failure({ turn, last, busy, onRetry }) {
  const w = errorWords(turn.error);
  return html`<div class="ask-chat-error" data-testid="ask-chat-error" data-code=${w.code}>
    <p>${w.text}${w.wait ? ` ${w.wait}` : ""}</p>
    ${last && w.retry && html`<div class="ask-chat-foot">
      <button type="button" class="btn btn-quiet btn-xs" disabled=${busy} onClick=${onRetry}>Try again</button>
    </div>`}
  </div>`;
}

/**
 * The chat body. `inputRef` is the box's text-box ref (the toggle focuses it on open);
 * `context()` returns the view on screen.
 */
export function ChatBody({ open, inputRef, context }) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  const thread = useRef(null);
  const asking = useRef(null);
  const list = turns.value;
  const state = useAssistant();

  // The text box grows with its text, from two lines to five (64 to 120 px, as in css/ask.css).
  useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(120, Math.max(64, el.scrollHeight))}px`;
  }, [question, open]);
  // A new exchange starts at its question.
  useLayoutEffect(() => {
    const box = thread.current;
    const all = box ? box.querySelectorAll(".ask-q") : [];
    const q = all[all.length - 1];
    if (box && q) box.scrollTop = Math.max(0, q.offsetTop - box.offsetTop - 4);
  }, [list.length, open]);
  // Leaving the panel (another screen) drops an ask in flight.
  useEffect(() => () => asking.current?.abort(), []);

  const send = async (text) => {
    const q = String(text || "").trim();
    if (!q || busy) return;
    const ctx = context();
    const earlier = turns.value.filter((t) => t.reply);
    const id = nextId++;
    turns.value = [...turns.value, { id, q, ctx, reply: null, error: null, pending: true }];
    setQuestion("");
    setBusy(true);
    setSaid("Looking it up.");
    const ctl = new AbortController();
    asking.current = ctl;
    const settle = (patch) => {
      turns.value = turns.value.map((t) => (t.id === id ? { ...t, ...patch, pending: false } : t));
    };
    try {
      const out = await askChat({ messages: messagesFor(earlier, q), context: ctx }, ctl.signal);
      if (ctl.signal.aborted) return;
      const w = out.ok ? null : errorWords(out);
      if (out.ok) {
        settle({ reply: out.reply });
        assistant.value = "on";
        const cut = cutWords(out.reply.stop);
        setSaid(`Answer: ${paragraphs(out.reply.answer).join(" ")}${cut ? ` ${cut}` : ""}`);
      } else if (w.off) {
        // Off or out of reach: no answer at all. The question goes back to the text box.
        turns.value = turns.value.filter((t) => t.id !== id);
        assistant.value = "off";
        setQuestion((now) => now || q);
        setSaid(NOT_AVAILABLE);
      } else {
        // The assistant answered with a reason (a limit, the model service): it is reachable.
        settle({ error: out });
        assistant.value = "on";
        setSaid(`${w.text}${w.wait ? ` ${w.wait}` : ""}`);
      }
    } catch {
      // Stopped by the reader: `stop` already took the turn away.
    } finally {
      if (asking.current === ctl) {
        asking.current = null;
        setBusy(false);
      }
    }
  };
  // Stop: the ask in flight is dropped and its question comes back to the text box.
  const stop = () => {
    const ctl = asking.current;
    if (!ctl) return;
    inputRef.current?.focus();
    asking.current = null;
    ctl.abort();
    const pending = turns.value.find((t) => t.pending);
    turns.value = turns.value.filter((t) => !t.pending);
    setBusy(false);
    setQuestion(pending?.q || "");
    setSaid("Stopped.");
  };
  const again = (text) => {
    inputRef.current?.focus();
    send(text);
  };
  const retry = (turn) => {
    turns.value = turns.value.filter((t) => t.id !== turn.id);
    again(turn.q);
  };
  const clear = () => {
    inputRef.current?.focus();
    asking.current?.abort();
    asking.current = null;
    turns.value = [];
    setBusy(false);
    setSaid("Chat cleared.");
  };
  const onEnter = (e) => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing || e.keyCode === 229) return;
    e.preventDefault();
    send(question);
  };
  const lastDone = [...list].reverse().find((t) => !t.pending);
  // The send and Stop buttons carry separate keys. A reused element would already be the
  // submit button when a real click's default action runs, and the form would send the
  // question again right after Stop.

  return html`<div class="chat-body ask-body ask-chat" id="chat-body" hidden=${!open} data-testid="ask-chat">
    <div class="ask-thread" ref=${thread} role="region" aria-label="Conversation" tabindex=${list.length ? "0" : undefined}>
      ${list.map((t) => html`<div class="ask-chat-turn" key=${t.id}>
        <p class="ask-q" data-testid="ask-question"><span class="visually-hidden">You asked: </span>${t.q}</p>
        ${t.pending && html`<p class="ask-busy ask-chat-busy" data-testid="ask-chat-busy">
          <span class="ask-chat-dots" aria-hidden="true"><i></i><i></i><i></i></span>Looking it up…</p>`}
        ${t.reply && html`<${Answer} turn=${t} last=${t === lastDone} busy=${busy} onMore=${() => again("Explain more.")} />`}
        ${t.error && html`<${Failure} turn=${t} last=${t === lastDone} busy=${busy} onRetry=${() => retry(t)} />`}
      </div>`)}
      ${state === "off" && !busy && html`<p class="ask-off" data-testid="ask-off">${NOT_AVAILABLE}</p>`}
    </div>
    <form class="ask-form" role="search" aria-label="Ask the assistant" onSubmit=${(e) => {
      e.preventDefault();
      send(question);
    }}>
      <label class="visually-hidden" for="chat-input">Your question for the assistant</label>
      <textarea id="chat-input" ref=${inputRef} class="chat-input ask-input" rows="2" maxlength="500" autocomplete="off"
        placeholder="Ask about this run" value=${question} onInput=${(e) => setQuestion(e.currentTarget.value)}
        onKeyDown=${onEnter} aria-describedby=${CAN_ASK ? "ask-privacy" : undefined}></textarea>
      ${busy
        ? html`<button type="button" key="stop" class="ask-go ask-send is-stop" aria-label="Stop" title="Stop" onClick=${stop}>
            <span class="ask-stop" aria-hidden="true"></span></button>`
        : html`<button type="submit" key="ask" class="ask-go ask-send" aria-label="Ask" title="Ask (Enter)" disabled=${!question.trim()}>
            <${Icon} name="arrowUp" size=${16} /></button>`}
    </form>
    <div class="ask-chat-bar">
      ${CAN_ASK && html`<p class="ask-privacy" id="ask-privacy" data-testid="ask-chat-notice">This tool keeps nothing. Your question, the screen you are on and the tool results go to an AI service (Anthropic). Not legal advice.</p>`}
      ${list.length > 0 && html`<span class="ask-chat-actions">
        <button type="button" class="ask-chat-link" onClick=${clear}>Clear</button>
      </span>`}
    </div>
    <p class="visually-hidden" role="status" aria-live="polite" data-testid="ask-live">${said}</p>
  </div>`;
}
