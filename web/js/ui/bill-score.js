/**
 * "Score a bill": a folded section in the State screen's left panel (controls), and a card at
 * the top of the right panel (results) while the scored bill's scenario is on.
 *
 * Steps, left panel:
 *   1  Bill text: pick an example bill or type an address on an official legislature site
 *      (the server's list, GET /bill/status `sources`) and press "Get the text"; or paste the
 *      text. States whose text is not fetched here (PDF only, or a site that asks AI services
 *      not to read it) show their official page to copy from.
 *   2  "Propose levers": the server sends the text to the AI service once; a script checks
 *      every quoted passage word for word against the bill. Proposals whose quote is not found
 *      are listed apart as "Not checked" and cannot be run.
 *   3  Each checked lever shows the bill's own words, what the engine runs, the number read
 *      from the quote (only when it is written there and within the lever's bounds), and the
 *      AI's short note, labelled as such. The reader confirms or unticks each one.
 *   4  "Run the confirmed levers": the server checks the picks again and answers the engine's
 *      reforms and assumption settings; two reforms that reach the same lots are named and
 *      nothing runs until one is unticked. Otherwise the State screen opens on the scenario
 *      (it is in the address, so the link can be shared), and
 *      the usual results (likely range, counties, map) come from the engine as for any
 *      scenario. The AI never makes a number.
 *
 * Off states: the static site says "Live app only"; a live server without the AI key still
 * fetches and shows the text, and says the AI part is off. Privacy: the footer says what is
 * sent before the first proposal; nothing is kept in the address or in browser storage.
 *
 * Accessibility: every field has a label; progress and errors are read out by a polite live
 * region; levers are real checkboxes; the quote is a blockquote.
 */
import { signal } from "@preact/signals";
import "../../css/bill-score.css";
import { STATES } from "../content/states.js";
import { ASSISTANT_OFF, IS_STATIC } from "../lib/api.js";
import { billFetch, billPropose, billScenario, billStatus } from "../lib/bill-api.js";
import { html, useEffect, useId, useState } from "../lib/html.js";
import { backToBaseline, hrefFor, scenario } from "../state/store.js";

/** The bill scenario last run from this panel (the right panel's card reads it). */
export const billRun = signal(null);

const REASONS = {
  not_found: "the quoted words are not in the bill text",
  too_short: "the quote is too short to check",
  too_long: "the quote is too long",
};

const KNOWN = new Set(STATES.map(([code]) => code));

function sameScenario(sc, run) {
  if (!run) return false;
  const a = [...sc.reforms].sort().join(",");
  const b = [...run.reforms].sort().join(",");
  const oa = Object.entries(sc.overrides || {}).map(([k, v]) => `${k}=${Number(v)}`).sort().join(",");
  const ob = Object.entries(run.overrides || {}).map(([k, v]) => `${k}=${Number(v)}`).sort().join(",");
  return a === b && oa === ob && sc.state === run.state;
}

function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}

/** The left panel's folded "Score a bill" section. */
export function BillScore() {
  if (ASSISTANT_OFF) return null; // the assistant setting is off: no AI part is shown
  const [status, setStatus] = useState(null);
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [paste, setPaste] = useState("");
  const [page, setPage] = useState(null);
  const [busy, setBusy] = useState("");
  const [said, setSaid] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [ticks, setTicks] = useState({});
  const [conflicts, setConflicts] = useState([]);
  const ids = useId();
  useEffect(() => {
    if (!open || status) return;
    billStatus().then((r) => setStatus(r.ok ? r.body : { live: true, failed: true }));
  }, [open]);

  const live = status?.live !== false;
  const levers = Object.fromEntries((status?.levers || []).map((lv) => [lv.id, lv]));
  const sources = status?.sources || [];
  const fetchable = sources.filter((s) => s.fetch);
  const pasteOnly = sources.filter((s) => !s.fetch);
  const text = page ? null : paste.trim();
  const ready = Boolean(page) || (text && text.length >= (status?.limits?.min_text_chars || 1));

  const fail = (r) => {
    const words = r.message || (r.status === 0 ? "No connection to the server." : "Something went wrong.");
    const wait = r.retryAfter ? ` Try again in about ${Math.ceil(r.retryAfter)} seconds.` : "";
    setError(words + wait);
    setSaid(words + wait);
  };

  const getText = async (address) => {
    setBusy("fetch");
    setError("");
    setResult(null);
    setSaid("Reading the official page…");
    const r = await billFetch(address);
    setBusy("");
    if (!r.ok) return fail(r);
    setPage(r.body);
    setPaste("");
    setSaid(`Read ${r.body.chars.toLocaleString("en-US")} characters from ${r.body.source}.`);
    if (r.body.too_long) setError(r.body.message || "");
  };

  const proposeLevers = async () => {
    setBusy("propose");
    setError("");
    setConflicts([]);
    setSaid("Asking the AI service, then checking every quote…");
    const body = page ? { text_id: page.text_id, state: page.state } : { text, state: scenario.value.state };
    const r = await billPropose(body);
    setBusy("");
    if (!r.ok) return fail(r);
    setResult(r.body);
    setTicks(Object.fromEntries(r.body.proposals.map((p) => [p.lever, true])));
    setSaid(`${plural(r.body.proposals.length, "lever", "levers")} checked word for word; ${r.body.not_checked.length} not checked.`);
  };

  const runPicks = async () => {
    const picks = result.proposals
      .filter((p) => ticks[p.lever])
      .map((p) => ({ lever: p.lever, quote: p.quote, value: p.value_status === "checked" ? p.value : null }));
    setBusy("run");
    setError("");
    const state = (page?.state && KNOWN.has(page.state) ? page.state : scenario.value.state) || scenario.value.state;
    const body = page ? { text_id: page.text_id, state, picks } : { text, state, picks };
    const r = await billScenario(body);
    setBusy("");
    if (!r.ok) return fail(r);
    if (r.body.conflicts.length) {
      setConflicts(r.body.conflicts.map((c) => c.message));
      setSaid(r.body.conflicts.map((c) => c.message).join(" "));
      return;
    }
    setConflicts([]);
    const run = {
      state,
      reforms: r.body.reforms,
      overrides: r.body.overrides,
      picks: r.body.picks,
      title: page?.title || "Pasted bill text",
      url: page?.url || "",
      source: page?.source || "",
    };
    billRun.value = run;
    // Open the State screen on the scenario (a history entry, so Back returns to the screen before).
    location.hash = hrefFor("state", "", { ...scenario.value, state, reforms: run.reforms, overrides: run.overrides });
    setSaid(`Running ${plural(run.reforms.length, "reform", "reforms")} in the engine. The results are in the right panel.`);
  };

  const reset = () => {
    setPage(null);
    setResult(null);
    setError("");
    setConflicts([]);
  };

  const picked = result ? result.proposals.filter((p) => ticks[p.lever]).length : 0;
  return html`<details class="extra-group bill-score" data-testid="bill-score" open=${open}
      onToggle=${(e) => setOpen(e.currentTarget.open)}>
    <summary><span>Score a bill</span><span class="limit-count">${IS_STATIC ? "Live app only" : "AI"}</span></summary>
    ${open && !live && html`<p class="card-sub bill-live-only" data-testid="bill-live-only">Live app only. Scoring a bill
      needs the app's server and its AI service (make app).</p>`}
    ${open && live && !status && html`<p class="card-sub bill-lead">Loading…</p>`}
    ${open && live && status && html`<div class="bill-body">
      <p class="card-sub bill-lead">An AI proposes which of the engine's levers a bill's provisions match. A script checks
        every quoted passage word for word against the bill. You confirm each lever; the engine makes every number.</p>
      ${status.failed && html`<p class="bill-error" role="alert">The server did not answer. Try again later.</p>`}
      ${!status.available && !status.failed && html`<p class="bill-off" data-testid="bill-ai-off">${status.messages?.unavailable}</p>`}

      <fieldset class="bill-step" disabled=${Boolean(busy)}>
        <legend>1. The bill text</legend>
        ${page
          ? html`<div class="bill-page" data-testid="bill-page">
              <p class="bill-page-title">${page.title || page.url}</p>
              <p class="card-sub">${page.source} · ${page.chars.toLocaleString("en-US")} characters ·
                <a href=${page.url} target="_blank" rel="noopener noreferrer">official page</a></p>
              <button type="button" class="btn btn-ghost btn-xs" onClick=${reset}>Use another bill</button>
            </div>`
          : html`<label class="field-label" for=${`${ids}-ex`}>An example bill</label>
            <select id=${`${ids}-ex`} class="bill-select" onChange=${(e) => e.currentTarget.value && setUrl(e.currentTarget.value)}>
              <option value="">Pick one…</option>
              ${fetchable.map((s) => html`<optgroup label=${s.name}>
                ${s.examples.map((x) => html`<option value=${x.url}>${x.label}</option>`)}</optgroup>`)}
            </select>
            <label class="field-label" for=${`${ids}-url`}>Or an address on an official legislature site</label>
            <input id=${`${ids}-url`} class="bill-input" type="url" inputmode="url" value=${url}
              placeholder=${fetchable[0]?.example || "https://"} onInput=${(e) => setUrl(e.currentTarget.value.trim())} />
            <button type="button" class="btn btn-quiet btn-xs" disabled=${!url} onClick=${() => getText(url)}>Get the text</button>
            <p class="card-sub bill-sites">Official sites read here: ${fetchable.map((s) => s.host).join(", ")}.
              ${pasteOnly.map((s) => html` ${s.name}: copy the text from <a href=${s.example} target="_blank" rel="noopener noreferrer">its official page</a> and paste it.`)}</p>
            <label class="field-label" for=${`${ids}-paste`}>Or paste the bill text</label>
            <textarea id=${`${ids}-paste`} class="bill-paste" rows="5" maxlength=${status.limits?.max_paste_chars}
              value=${paste} onInput=${(e) => setPaste(e.currentTarget.value)}></textarea>`}
      </fieldset>

      <fieldset class="bill-step" disabled=${Boolean(busy) || !status.available || !ready}>
        <legend>2. Proposed levers</legend>
        <button type="button" class="btn btn-primary btn-xs" data-testid="bill-propose" onClick=${proposeLevers}>
          ${busy === "propose" ? "Checking…" : "Propose levers"}</button>
        <p class="card-sub bill-footer" data-testid="bill-footer">${status.footer}</p>
      </fieldset>

      ${result && html`<fieldset class="bill-step" disabled=${Boolean(busy)} data-testid="bill-proposals">
        <legend>3. Confirm each lever</legend>
        ${!result.proposals.length && html`<p class="card-sub">No proposed lever was found word for word in the bill.</p>`}
        <ul class="bill-levers">
          ${result.proposals.map((p) => {
            const lv = levers[p.lever];
            const id = `${ids}-${p.lever}`;
            return html`<li class="bill-lever" data-lever=${p.lever}>
              <label class="bill-tick" for=${id}>
                <input id=${id} type="checkbox" checked=${Boolean(ticks[p.lever])}
                  onChange=${(e) => setTicks({ ...ticks, [p.lever]: e.currentTarget.checked })} />
                <span class="bill-lever-label">${p.label}</span>
                <span class="bill-checked">Quote checked word for word</span>
              </label>
              <blockquote class="bill-quote">${p.quote}</blockquote>
              ${lv?.value && html`<p class="bill-value">${p.value_status === "checked"
                ? html`Setting read from the quote: <strong>${p.value} ${lv.value.unit}</strong> (allowed ${lv.value.low} to ${lv.value.high}).`
                : `No number from the quote is used (allowed ${lv.value.low} to ${lv.value.high} ${lv.value.unit}); the engine's own setting runs.`}</p>`}
              <p class="card-sub bill-engine">${p.engine_note}</p>
              ${p.note && html`<p class="card-sub bill-ai-note"><span class="bill-ai-tag">AI note</span> ${p.note}</p>`}
            </li>`;
          })}
        </ul>
        ${result.not_checked.length > 0 && html`<details class="bill-fold" data-testid="bill-not-checked">
          <summary>Not checked (${result.not_checked.length})</summary>
          <p class="card-sub">${result.not_checked_words} These cannot be run.</p>
          <ul class="bill-aside">${result.not_checked.map((p) => html`<li>
            <span class="bill-lever-label">${p.label}</span>: "${p.quote}" <span class="card-sub">(${REASONS[p.reason] || p.reason})</span></li>`)}</ul>
        </details>`}
        ${result.not_mapped.length > 0 && html`<details class="bill-fold">
          <summary>Provisions with no lever (${result.not_mapped.length})</summary>
          <ul class="bill-aside">${result.not_mapped.map((p) => html`<li>"${p.quote}" <span class="card-sub">AI note: ${p.note}</span></li>`)}</ul>
        </details>`}
        ${conflicts.map((c) => html`<p class="bill-error" role="alert">${c}</p>`)}
        <button type="button" class="btn btn-primary btn-xs" data-testid="bill-run" disabled=${!picked} onClick=${runPicks}>
          ${busy === "run" ? "Checking…" : `Run the confirmed levers (${picked})`}</button>
      </fieldset>`}
      ${error && html`<p class="bill-error" role="alert" data-testid="bill-error">${error}</p>`}
    </div>`}
    <p class="visually-hidden" role="status" aria-live="polite">${said}</p>
  </details>`;
}

/** The right panel's card while the scored bill's scenario is on screen. */
export function BillCard({ sc }) {
  if (ASSISTANT_OFF) return null;
  const run = billRun.value;
  if (!sameScenario(sc, run)) return null;
  return html`<section class="card bill-card" data-testid="bill-card" aria-label="Scored bill">
    <h2 class="card-title">Scored bill</h2>
    <p class="card-sub">${run.title}${run.source ? ` · ${run.source}` : ""}${run.url
      ? html` · <a href=${run.url} target="_blank" rel="noopener noreferrer">official page</a>` : ""}</p>
    <ul class="bill-card-levers">
      ${run.picks.map((p) => html`<li><strong>${p.label}</strong>${p.value_status === "checked" ? ` (${p.value})` : ""}:
        <q>${p.quote}</q></li>`)}
    </ul>
    <p class="card-sub">You confirmed these levers; each quote was checked word for word. The likely range below is
      the engine's, run like any other scenario. The AI made no number. Not legal advice.</p>
    <button type="button" class="btn btn-ghost btn-xs" onClick=${() => { billRun.value = null; backToBaseline(); }}>
      Back to baseline</button>
  </section>`;
}
