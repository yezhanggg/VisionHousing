/**
 * Pure helpers for the Ask assistant's chat panel (ui/ask-chat.js): what an answer links to,
 * how its text is split into paragraphs, which earlier turns are sent back, and the plain
 * words for a cut-short answer or a failed ask.
 *
 * Safety rule: the model's words are only ever text. No link is taken from the answer. Every
 * link is built here from what the server's tool steps report (the tool's name, its checked
 * input and its source ids), and only to a screen of this page; a source id that is not a
 * plain id becomes plain text, never a link. A document path becomes a plain-text chip,
 * because this site does not serve the project's documents.
 *
 * No browser globals and no imports, so the same file runs in Node for the unit tests
 * (tests/js/ask_links.mjs).
 */

/** Plain words for each tool, as the "How it was answered" list shows it. */
export const TOOL_WORDS = {
  list_states_and_reforms: "Listed the states and reforms",
  get_reform_result: "Read the reform result",
  get_baseline: "Read the baseline",
  compare_reforms: "Compared the reforms",
  get_drivers: "Read what drives the result",
  get_alternatives: "Read the alternatives",
  get_lever_card: "Read the lever card",
  get_adu_budget: "Read the ADU budget grid",
  get_limits: "Read the limits",
  get_confidence: "Read the confidence card",
  get_law_status: "Read the law status",
  get_state_evidence: "Read the state evidence",
  get_place_profile: "Read the place profile",
  get_place_context: "Read the place context",
  get_county_model: "Read the county model check",
  get_takeup_fit: "Read the take-up fit",
  get_assumption: "Read the assumptions ledger",
  get_data_sources: "Read the data sources",
  search_docs: "Searched the project's documents",
  ping_context: "Read what is on screen",
};

/** A tool name the list does not know, in plain words ("get_x_y" -> "Used x y"). */
export function toolWords(tool) {
  const name = String(tool || "");
  if (TOOL_WORDS[name]) return TOOL_WORDS[name];
  const words = name.replace(/^get_/, "").replace(/[^a-z0-9]+/gi, " ").trim().slice(0, 40);
  return words ? `Used ${words}` : "Used a tool";
}

/**
 * Which screen a tool's numbers are shown on: `[route, Methods & GitHub section or ""]`.
 * Tools missing here (lists, document search) link to no screen.
 */
const TOOL_SCREEN = {
  get_reform_result: ["reform", ""],
  get_drivers: ["reform", ""],
  get_alternatives: ["reform", ""],
  get_lever_card: ["reform", ""],
  get_limits: ["reform", ""],
  get_adu_budget: ["reform", ""],
  compare_reforms: ["compare", ""],
  get_baseline: ["state", ""],
  get_law_status: ["state", ""],
  get_state_evidence: ["state", ""],
  get_place_context: ["state", ""],
  get_place_profile: ["place", ""],
  get_confidence: ["method", "validation"],
  get_county_model: ["method", "county-model"],
  get_takeup_fit: ["method", "takeup"],
  get_assumption: ["method", "ledger"],
  get_data_sources: ["method", "provenance"],
};

const SCREEN_WORDS = {
  state: "State screen",
  compare: "Compare screen",
  place: "County on the Answer",
  method: "Methods & GitHub",
};

const SECTION_WORDS = {
  validation: "Validation",
  "county-model": "County model check",
  takeup: "Take-up",
  ledger: "Assumption Ledger",
  provenance: "Sources",
};

const STATE = /^[A-Z]{2}$/;
const REFORM = /^[a-z0-9_]{1,32}$/;
const PLACE = /^(?:\d{5}|\d{11})$/;
const PLAIN_ID = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/;
const DOC = /^(?:(?:README|DISCLOSURES|DATA_PROVENANCE|LICENSE)(?:\.md)?|docs\/[A-Za-z0-9_./-]{1,120}\.md)(?:#[A-Za-z0-9_-]{1,80})?$/;

/**
 * The screens an answer's steps point to, without repeats, in the order first seen.
 *
 * @param {Array<{tool: string, input?: object, status?: string}>} steps the reply's steps
 * @param {{state: string, reforms?: string[], overrides?: object, preset?: string}} ctx the
 *   context the ask was sent with (the scenario a link keeps)
 * @param {{states: string[], reforms: string[], name?: (id: string) => string}} known the ids
 *   this page knows; anything else is left out, never guessed
 * @returns {Array<{key, label, route, param, section, scenario}>}
 */
export function screenLinks(steps, ctx, known) {
  const out = [];
  const seen = new Set();
  const states = new Set(known?.states || []);
  const reforms = new Set(known?.reforms || []);
  const nameOf = typeof known?.name === "function" ? known.name : (id) => id;
  for (const step of Array.isArray(steps) ? steps : []) {
    if (!step || step.status !== "ok") continue;
    const target = TOOL_SCREEN[step.tool];
    if (!target) continue;
    const [name, section] = target;
    const input = step.input && typeof step.input === "object" ? step.input : {};
    const askedState = String(input.state || "").toUpperCase();
    const state = STATE.test(askedState) && states.has(askedState) ? askedState : ctx?.state;
    if (!state || !states.has(state)) continue;
    const scenario = {
      state,
      reforms: (ctx?.reforms || []).filter((r) => reforms.has(r)),
      overrides: state === ctx?.state ? { ...(ctx?.overrides || {}) } : {},
      preset: ctx?.preset || "central",
    };
    let param = "";
    let label = "";
    if (name === "reform") {
      const reform = step.tool === "get_adu_budget" ? "adu" : String(input.reform || "");
      if (!REFORM.test(reform) || !reforms.has(reform)) continue;
      param = reform;
      if (!scenario.reforms.includes(reform)) scenario.reforms = [...scenario.reforms, reform];
      label = nameOf(reform);
    } else if (name === "compare") {
      const asked = Array.isArray(input.reforms) ? input.reforms.filter((r) => REFORM.test(r) && reforms.has(r)) : [];
      if (asked.length) scenario.reforms = asked.slice(0, 8);
      label = SCREEN_WORDS.compare;
    } else if (name === "place") {
      const geoid = String(input.place || ""); // the tool's own input: a 5- or 11-digit code (or a name: no chip)
      if (!PLACE.test(geoid)) continue;
      param = geoid;
      label = `${SCREEN_WORDS.place} ${geoid}`;
    } else if (name === "method") {
      label = `${SCREEN_WORDS.method}: ${SECTION_WORDS[section] || section}`;
    } else {
      label = SCREEN_WORDS[name];
    }
    if (state !== ctx?.state) label = `${label} (${state})`;
    const key = `${name}|${param}|${section}|${state}|${scenario.reforms.join(",")}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ key, label, route: name, param, section, scenario });
  }
  return out;
}

/**
 * The sources an answer cites, without repeats: `{id, kind}` where kind is "source" (a data
 * source id: links to Methods & GitHub, Sources), "doc" (a project document path: plain text)
 * or "text" (anything else: plain text, cut to 80 characters).
 */
export function sourceChips(steps) {
  const out = [];
  const seen = new Set();
  for (const step of Array.isArray(steps) ? steps : []) {
    for (const raw of Array.isArray(step?.sources) ? step.sources : []) {
      const id = String(raw ?? "").trim();
      if (!id || seen.has(id)) continue;
      seen.add(id);
      if (DOC.test(id)) out.push({ id, kind: "doc" });
      else if (PLAIN_ID.test(id)) out.push({ id, kind: "source" });
      else out.push({ id: id.slice(0, 80), kind: "text" });
    }
  }
  return out;
}

/** A run id's short form: state, scenario key and the first 8 characters of the code hash. */
export function shortRun(runId) {
  const parts = String(runId || "").split("/");
  if (parts.length < 3) return String(runId || "").slice(0, 40);
  return `${parts[0]}/${parts[1]} · ${parts[2].slice(0, 8)}`;
}

/**
 * The answer's text as paragraphs of plain text. Light markdown marks a model may write (bold
 * stars, heading hashes) are dropped; nothing is ever read as HTML.
 */
/**
 * An answer as blocks to draw: its paragraphs, with each run of lines that start with "- ", "• "
 * or "1." drawn as one list (a model writes lists one item per line).
 */
export function blocks(text) {
  return paragraphs(text).flatMap((p) => {
    const out = [];
    for (const line of p.split("\n").map((l) => l.trim()).filter(Boolean)) {
      const item = line.match(/^(?:[-•*]|\d+[.)])\s+(.*)$/);
      const last = out[out.length - 1];
      if (item) {
        if (last?.list) last.items.push(item[1]);
        else out.push({ list: true, items: [item[1]] });
      } else if (last && !last.list) last.text += ` ${line}`;
      else out.push({ list: false, text: line });
    }
    return out;
  });
}

export function paragraphs(text, maxChars = 8000) {
  const clean = String(text || "")
    .slice(0, maxChars)
    .replace(/\r\n?/g, "\n")
    .replace(/\*\*/g, "")
    .replace(/^#{1,6}\s+/gm, "");
  return clean
    .split(/\n{2,}/)
    .map((p) => p.trim())
    .filter(Boolean);
}

/**
 * The messages for the next ask: earlier answered turns (question, then answer) and the new
 * question last. At most `maxPast` earlier messages are sent (the server's limit is 12), and
 * an earlier answer is cut to `maxAnswer` characters (the server's limit is 4,000).
 */
export function messagesFor(turns, question, { maxPast = 12, maxAnswer = 4000 } = {}) {
  const past = [];
  for (const t of Array.isArray(turns) ? turns : []) {
    if (!t?.reply || typeof t.reply.answer !== "string" || !t.q) continue;
    const answer = t.reply.answer.trim().slice(0, maxAnswer);
    if (!answer) continue;
    past.push({ role: "user", text: String(t.q).slice(0, 500) }, { role: "assistant", text: answer });
  }
  return [...past.slice(Math.max(0, past.length - maxPast)), { role: "user", text: String(question) }];
}

/** The note under an answer that stopped early (`stop` in the reply), or "" for a whole one. */
export function cutWords(stop) {
  if (stop === "max_tokens") return "Cut short: the answer hit its length limit. Try “Explain more” or a narrower question.";
  if (stop === "round_limit") return "Cut short: the lookup limit was reached, so some facts may be missing.";
  return "";
}

/** "about 3 minutes" for a Retry-After in seconds ("" when there is none). */
export function waitWords(seconds) {
  const s = Number(seconds);
  if (!Number.isFinite(s) || s <= 0) return "";
  if (s < 90) return `about ${Math.max(1, Math.round(s))} seconds`;
  if (s < 5400) return `about ${Math.round(s / 60)} minutes`;
  return `about ${Math.round(s / 3600)} hours`;
}

/** The one line the box shows while the assistant is off or cannot be reached. */
export const NOT_AVAILABLE = "The assistant is not available right now.";

const ERROR_WORDS = {
  rate_limited: "Too many questions in a short time.",
  daily_cap: "The assistant reached today's limit.",
  ask_unavailable: NOT_AVAILABLE,
  ask_failed: "The AI service did not answer.",
  invalid_request: "That question could not be sent. Keep it under 500 characters.",
  network: "Could not reach the server. Check the connection.",
};

/** Error codes that mean the assistant is off or out of reach ("failed": a reply with no code). */
const OFF_CODES = ["ask_unavailable", "network", "not_found", "failed"];

/**
 * The plain words for a failed ask: `{text, wait, retry, off}`. `text` is the server's own
 * plain message when it sent one (never shown as HTML), else words from the list above;
 * `wait` is the Retry-After in words; `retry` says whether "Try again" makes sense now; `off`
 * says the assistant is off or cannot be reached (switched off, no model key, no connection,
 * or no assistant address at all: a 404 or 405, or a reply that is not the assistant's own,
 * which always names its error), so the box shows its one "not available" line and gives the
 * question back to try again.
 */
export function errorWords(result) {
  const code = String(result?.error || "failed");
  const text = String(result?.message || "").trim().slice(0, 300) || ERROR_WORDS[code] || "Something went wrong.";
  const wait = waitWords(result?.retryAfter);
  const status = Number(result?.status);
  return {
    code,
    text,
    wait: wait ? `Try again in ${wait}.` : "",
    retry: code !== "daily_cap" && code !== "ask_unavailable" && code !== "invalid_request",
    off: OFF_CODES.includes(code) || status === 404 || status === 405,
  };
}
