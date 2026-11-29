/**
 * Patterns: pairs of county measures set side by side, inside the Place context area.
 *
 * It prints the reply of `/context/patterns?state=` (live) or the saved
 * `data/<ST>/context_patterns.json` (static site). Every word and every number comes from that
 * reply: the declared pairs, their fingerprint and date, rho with its 90% interval, the number
 * of counties, the critical value computed for that number, the value with the most
 * influential county left out, and the fixed sentence. This file only formats numbers and
 * places dots.
 *
 * Rules kept here:
 * - Every declared pair is shown, in the matrix and as a card; a pair whose measure is not
 *   built says so, it is never left out.
 * - The dot chart places each county by its rank on the two measures. No line is fitted.
 * - A pair with a modeled side carries the "Modeled" badge and the server's note.
 *
 * Mount: `<PatternsView state=${st} />` (the Place context area places it).
 */
import "../../css/patterns.css";
import { API_BASE, DATA_BASE, IS_STATIC } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html, useState } from "../lib/html.js";

/** Shown only when the static site has no saved patterns file (the server is not there to say it). */
const STATIC_MISSING = "Context is in the local app";

async function loadPatterns(st) {
  const url = IS_STATIC ? `${DATA_BASE}/${st}/context_patterns.json` : `${API_BASE}/context/patterns?state=${encodeURIComponent(st)}`;
  const res = await fetch(url, { headers: { accept: "application/json" } });
  const type = res.headers.get("content-type") || "";
  if (!res.ok || !type.includes("json")) {
    if (IS_STATIC) return { status: "static_missing", message: STATIC_MISSING };
    throw new Error(`patterns: ${res.status}`);
  }
  return res.json();
}

/** Two decimals, with a true minus sign; a dash for no number. */
export function fmtRho(v) {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  const t = Math.abs(v).toFixed(2);
  return v < 0 && t !== "0.00" ? `−${t}` : t;
}

function fill(text, values) {
  return String(text || "").replace(/\{(\w+)\}/g, (m, k) => (k in values ? values[k] : m));
}

function percent(a) {
  return `${Math.round(Number(a) * 100)}%`;
}

function ModeledBadge({ view }) {
  return html`<span class="pt-badge pt-badge-modeled">${view.modeled_badge}</span>`;
}

function Matrix({ reply, pick, picked }) {
  const { matrix, view } = reply;
  const byId = Object.fromEntries(reply.patterns.map((p) => [p.id, p]));
  return html`<div class="pt-matrix-wrap">
    <table class="pt-matrix">
      <caption>${view.matrix_title}</caption>
      <thead>
        <tr>
          <td></td>
          ${matrix.columns.map(
            (c) => html`<th scope="col">${c.title}${c.modeled ? html` <${ModeledBadge} view=${view} />` : null}</th>`,
          )}
        </tr>
      </thead>
      <tbody>
        ${matrix.rows.map(
          (r, i) => html`<tr>
            <th scope="row">${r.title}</th>
            ${matrix.cells[i].map((id) => {
              if (!id) return html`<td class="pt-cell pt-cell-none" aria-label=${view.cell_not_declared}>–</td>`;
              const p = byId[id];
              const ok = p.status === "ok";
              return html`<td class=${`pt-cell ${ok && p.direction ? "pt-cell-moves" : ""}`}>
                <button type="button" class="pt-cell-btn" aria-pressed=${picked === id} onClick=${() => pick(id)}>
                  <span class="pt-cell-rho">${ok ? fmtRho(p.rho) : "–"}</span>
                  <span class="pt-cell-word">${ok ? [p.verdict, p.direction].filter(Boolean).join(", ") : view.cell_not_built}</span>
                </button>
              </td>`;
            })}
          </tr>`,
        )}
      </tbody>
    </table>
    <p class="pt-note">${view.matrix_note}</p>
  </div>`;
}

/** Each county a dot at (rank on x, rank on y). No fitted line, by rule. */
function RankDots({ p, reply }) {
  const { view, measures } = reply;
  const pts = p.points || [];
  if (!pts.length) return null;
  const n = pts.length;
  const size = 160;
  const pad = 8;
  const at = (r) => pad + ((r - 1) / Math.max(n - 1, 1)) * (size - 2 * pad);
  const xt = measures[p.x]?.title || p.x;
  const yt = measures[p.y]?.title || p.y;
  const loo = p.leave_one_out?.geoid;
  return html`<figure class="pt-chart">
    <svg viewBox=${`0 0 ${size} ${size}`} role="img" aria-label=${`${p.caption} ${view.chart_note}`}>
      <rect class="pt-frame" x="0.5" y="0.5" width=${size - 1} height=${size - 1} />
      ${pts.map(
        (d) => html`<circle class=${d.geoid === loo ? "pt-dot pt-dot-loo" : "pt-dot"} cx=${at(d.rx)} cy=${size - at(d.ry)} r="3">
          <title>${reply.names?.[d.geoid] || d.geoid}</title>
        </circle>`,
      )}
    </svg>
    <figcaption>
      <span class="pt-axis">→ ${fill(view.rank_x, { x: xt })}</span>
      <span class="pt-axis">↑ ${fill(view.rank_y, { y: yt })}</span>
      <span>${view.chart_note}</span>
    </figcaption>
  </figure>`;
}

function PairCard({ p, reply, open }) {
  const { view } = reply;
  const ok = p.status === "ok";
  return html`<article class=${`pt-card ${open ? "pt-card-open" : ""}`} id=${`pt-${p.id}`}>
    <header class="pt-card-head">
      <h6 class="pt-q">${p.question}</h6>
      ${p.modeled ? html`<${ModeledBadge} view=${view} />` : null}
    </header>
    ${!ok
      ? html`<p class="pt-missing">${p.message}</p>`
      : html`
          <p class="pt-sentence">${p.sentence}</p>
          ${p.modeled_note ? html`<p class="pt-modeled-note">${p.modeled_note}</p>` : null}
          <dl class="pt-stats">
            <div><dt>${view.rho}</dt><dd>${fmtRho(p.rho)}</dd></div>
            <div><dt>${view.interval}</dt><dd>${p.interval ? `${fmtRho(p.interval[0])} ${view.interval_to} ${fmtRho(p.interval[1])}` : "–"}</dd></div>
            <div><dt>${view.counties}</dt><dd>${p.n}</dd></div>
            <div>
              <dt>${fill(view.critical, { n: p.n, alpha: percent(p.critical_alpha ?? reply.settings.critical_alpha) })}</dt>
              <dd>${p.critical_value === null || p.critical_value === undefined ? "–" : `±${fmtRho(p.critical_value)}`}</dd>
            </div>
            ${p.leave_one_out?.geoid
              ? html`<div class="pt-wide"><dt>${view.leave_one_out}</dt><dd>${p.leave_one_out.sentence}</dd></div>`
              : null}
          </dl>
          <${RankDots} p=${p} reply=${reply} />
        `}
    ${p.why ? html`<p class="pt-why"><strong>${view.why}:</strong> ${p.why}</p>` : null}
    ${ok ? html`<p class="pt-caption">${p.caption}</p>` : null}
  </article>`;
}

/**
 * The Patterns view for one state.
 * @param {{state: string}} props
 */
export function PatternsView({ state }) {
  const res = useJson(state ? `context-patterns:${state}` : "", () => loadPatterns(state), state);
  const [picked, setPicked] = useState("");
  if (res.loading && !res.data) return html`<section class="pt" aria-busy="true"><div class="pt-skeleton"></div></section>`;
  if (res.error) return html`<section class="pt"><p class="pt-missing">${res.error}</p></section>`;
  const reply = res.data;
  if (!reply) return null;
  if (reply.status !== "ok") return html`<section class="pt"><p class="pt-missing">${reply.message}</p></section>`;
  const { view } = reply;
  const pick = (id) => {
    setPicked(id);
    document.getElementById(`pt-${id}`)?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  };
  return html`<section class="pt" aria-labelledby="pt-title">
    <header class="pt-head">
      <h5 id="pt-title">${view.title}</h5>
      <span class="pt-badge">${reply.badge}</span>
    </header>
    <p class="pt-intro">${view.intro}</p>
    <p class="pt-declared">${fill(view.declared, { date: reply.declared_on, sha: String(reply.sha256).slice(0, 12) })}</p>
    ${reply.rule_note &&
    html`<p class="pt-declared pt-rule" data-testid="pt-rule">${reply.rule_note}${reply.rule_declared_on && !reply.rule_note.includes(reply.rule_declared_on) ? ` (${reply.rule_declared_on})` : ""}</p>`}
    <${Matrix} reply=${reply} pick=${pick} picked=${picked} />
    <div class="pt-cards">
      ${reply.patterns.map((p) => html`<${PairCard} key=${p.id} p=${p} reply=${reply} open=${picked === p.id} />`)}
    </div>
  </section>`;
}
