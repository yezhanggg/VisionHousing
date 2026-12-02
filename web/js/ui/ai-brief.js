/**
 * The AI draft of the hearing brief and story (src/visionhousing/ask/brief/), shown in the right
 * panel BESIDE the fixed-rule brief, never in its place.
 *
 *   - Folded by default ("AI draft (beside the fixed-rule brief)"). "Write an AI draft" sends the
 *     scenario on screen to POST /ai-brief; the server runs it through the engine, asks the model
 *     once, and checks every number in the draft against the engine's own text for that run.
 *   - The page shows the checked draft (brief sections, then the story pages), how many numbers
 *     were checked, the sentences the check removed (with the numbers that failed, in a closed
 *     fold), the limit of the check, and a link to the fixed-rule brief.
 *   - Not shown at all when the assistant setting is off (ASSISTANT_OFF), on the static site, or
 *     when the server has no model key (and no recorded replies).
 *
 * No number is made here: every number on screen is text the server checked against the engine.
 */
import "../../css/ai-brief.css";
import { API_BASE, ASSISTANT_OFF, IS_STATIC, hearingBrief } from "../lib/api.js";
import { html, useEffect, useState } from "../lib/html.js";

async function send(method, path, payload) {
  try {
    const reply = await fetch(`${API_BASE}${path}`, {
      method,
      headers: { accept: "application/json", ...(payload ? { "content-type": "application/json" } : {}) },
      body: payload ? JSON.stringify(payload) : undefined,
    });
    const json = await reply.json().catch(() => null);
    return reply.ok && json ? { ok: true, body: json } : { ok: false, message: String(json?.message || "") };
  } catch {
    return { ok: false, message: "" };
  }
}

let statusOnce = null;
/** The server's answer to GET /ai-brief/status, asked once per page load. */
function aiBriefStatus() {
  if (ASSISTANT_OFF || IS_STATIC) return Promise.resolve(null);
  statusOnce ??= send("GET", "/ai-brief/status").then((r) => (r.ok && r.body.available ? r.body : null));
  return statusOnce;
}

const key = (sc) => JSON.stringify([sc.state, [...sc.reforms].sort(), sc.overrides || {}, sc.preset || "central"]);

export function AiBrief({ sc }) {
  if (ASSISTANT_OFF || IS_STATIC) return null;
  const [status, setStatus] = useState(null);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fixed, setFixed] = useState("");
  useEffect(() => { aiBriefStatus().then(setStatus); }, []);
  useEffect(() => { hearingBrief(sc).then((b) => setFixed(b.url || "")).catch(() => setFixed("")); }, [key(sc)]);
  useEffect(() => { setDraft(null); setError(""); }, [key(sc)]);
  if (!status) return null;
  const w = status.words || {};
  const write = async () => {
    setBusy(true);
    setError("");
    const r = await send("POST", "/ai-brief", {
      state: sc.state, reforms: sc.reforms, overrides: sc.overrides || {}, preset: sc.preset || "central",
    });
    setBusy(false);
    if (r.ok) setDraft(r.body);
    else setError(r.message || (w.messages || {}).failed || "");
  };
  return html`<details class="card ai-brief" data-testid="ai-brief">
    <summary class="card-title"><span class="ai-brief-badge">${w.badge}</span> ${w.title}</summary>
    <p class="card-sub">${w.intro}</p>
    <div class="ai-brief-actions">
      <button type="button" class="btn btn-quiet btn-xs" data-testid="ai-brief-write" disabled=${busy}
        onClick=${write}>${draft ? w.again : w.button}</button>
      ${fixed ? html`<a class="btn btn-ghost btn-xs" href=${fixed} target="_blank" rel="noopener noreferrer"
        data-testid="ai-brief-fixed">${w.fixed_link}</a>` : null}
    </div>
    ${busy ? html`<p class="card-sub" role="status">…</p>` : null}
    ${error ? html`<p class="ai-brief-error" role="alert">${error}</p>` : null}
    ${draft ? html`<div class="ai-brief-draft" data-testid="ai-brief-draft">
      ${draft.mode === "recorded" ? html`<p class="card-sub">${w.recorded}</p>` : null}
      <p class="ai-brief-count" data-testid="ai-brief-count">${(w.checked || "").replace("{n}", draft.counts.numbers_checked)}</p>
      <h3>${w.brief_heading}</h3>
      ${draft.brief.map((s) => html`<section>
        ${s.heading ? html`<h4>${s.heading}</h4>` : null}
        ${s.paragraphs.map((p) => html`<p>${p.text}</p>`)}
      </section>`)}
      <h3>${w.story_heading}</h3>
      <ol class="ai-brief-story">${draft.story.map((p) => html`<li><strong>${p.title}</strong> ${p.text}</li>`)}</ol>
      <details class="ai-brief-removed" data-testid="ai-brief-removed">
        <summary>${(w.removed_heading || "").replace("{n}", draft.removed.length)}</summary>
        ${draft.removed.length
          ? html`<ul>${draft.removed.map((r) => html`<li><s>${r.text}</s>
              <span class="card-sub">${(w.removed_reason || "").replace("{tokens}", r.unchecked.join(", "))}</span></li>`)}</ul>`
          : html`<p class="card-sub">${w.none_removed}</p>`}
      </details>
      <p class="card-sub">${w.limits}</p>
    </div>` : null}
  </details>`;
}
