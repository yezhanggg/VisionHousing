/**
 * What each input and result rests on: the six evidence classes, one mark each (a shape and a
 * colour, so the marks read without colour too).
 *
 *   EvidenceMark     the mark of one class (decorative; the label always sits beside it)
 *   EvidenceLegend   the six labels with their marks; with `counts`, each label's count; with
 *                    `onPick`, each label is a filter button (the Methods ledger)
 *   EvidenceStrip    for the scenario on screen: each reform's counts of its inputs by class
 *                    (the run reply's `evidence.reforms.<key>.evidence_mix`), its top three
 *                    drivers by name with the homes at each one's low and high value (the run's
 *                    drivers, when it carries them; else each driver's class), and the kind of
 *                    its likely range; a press on a count
 *                    opens the Methods ledger filtered to that class. One reform: one aligned
 *                    row per class (the mark and label, the count right-aligned). Several (with
 *                    no drivers to list): one compact table, a row per reform and a column per
 *                    class (`StripTable`), with the marks' key under it
 *   EvidencePortal   draws the strip into the right panel's evidence slot (`data-slot="evidence"`)
 *
 * Every label, meaning and count is the export's: the ledger rows carry `evidence_class` and
 * `evidence_words`, the run reply its `evidence` block. Where an older export has no such field,
 * nothing is drawn (never a guess).
 */
import "../../css/evidence-legend.css";
import { signal } from "@preact/signals";
import { createPortal } from "preact/compat";
import { reformById } from "../content/reforms.js";
import { html, useEffect, useState } from "../lib/html.js";
import { hrefFor } from "../state/store.js";
import { methodJump } from "./spine.js";

/**
 * The six classes in reading order. `label` is the rule file's own label
 * (assumptions/evidence_classes.yaml `classes.<id>.label`); it is used only for a class no row
 * of the export names (the ledger never holds "not measured", a result class), and a test holds
 * the two equal.
 */
export const EVIDENCE_CLASSES = [
  { id: "local_evidence", label: "Local evidence" },
  { id: "official_law", label: "Official law" },
  { id: "transferred", label: "Transferred data" },
  { id: "judgement", label: "Judgement" },
  { id: "not_measured", label: "Not measured" },
  { id: "challenge_setting", label: "Set by the Challenge" },
];
const IDS = EVIDENCE_CLASSES.map((c) => c.id);

/** The class the Methods ledger is filtered to ("" = all); set by a press on a strip chip. */
export const ledgerClass = signal("");

/** Each class's words `{label, meaning}`, from the ledger rows' own `evidence_words`. */
export function classWords(rows = []) {
  const out = Object.fromEntries(EVIDENCE_CLASSES.map((c) => [c.id, { label: c.label, meaning: "" }]));
  for (const r of rows) {
    if (r?.evidence_class && r.evidence_words?.label) out[r.evidence_class] = r.evidence_words;
  }
  return out;
}

/** How many ledger rows fall in each class (null when the export carries no class). */
export function classCounts(rows = []) {
  if (!rows.length || !rows.every((r) => r?.evidence_class)) return null;
  const out = Object.fromEntries(IDS.map((id) => [id, 0]));
  for (const r of rows) out[r.evidence_class] = (out[r.evidence_class] || 0) + 1;
  return out;
}

/** One class's mark: circle, square, triangle, diamond, hollow ring, star. */
const SHAPES = {
  local_evidence: html`<circle cx="6" cy="6" r="4.5" />`,
  official_law: html`<rect x="1.75" y="1.75" width="8.5" height="8.5" />`,
  transferred: html`<path d="M6 1.2 L11 10.6 L1 10.6 Z" />`,
  judgement: html`<path d="M6 0.8 L11.2 6 L6 11.2 L0.8 6 Z" />`,
  not_measured: html`<circle cx="6" cy="6" r="4" class="ev-hollow" /><path d="M2.5 9.5 L9.5 2.5" class="ev-hollow" />`,
  challenge_setting: html`<path d="M6 0.6 L7.6 4.3 L11.5 4.5 L8.5 7 L9.5 11 L6 8.8 L2.5 11 L3.5 7 L0.5 4.5 L4.4 4.3 Z" />`,
};

export function EvidenceMark({ cls }) {
  if (!SHAPES[cls]) return null;
  return html`<svg class="ev-mark" data-class=${cls} viewBox="0 0 12 12" width="12" height="12" aria-hidden="true" focusable="false">${SHAPES[cls]}</svg>`;
}

/**
 * The legend: the six labels with their marks. `words` from `classWords`; `counts` (optional)
 * from `classCounts`; `onPick` (optional) makes each label a filter button, `active` the one on.
 */
export function EvidenceLegend({ words, counts = null, onPick = null, active = "", testid = "evidence-legend" }) {
  const w = words || classWords();
  const item = (c) => {
    const n = counts ? counts[c.id] ?? 0 : null;
    const body = html`<${EvidenceMark} cls=${c.id} /><span class="ev-label">${w[c.id].label}</span>${n !== null && html`<span class="ev-n" data-testid="ev-count">${n}</span>`}`;
    return html`<li key=${c.id} data-class=${c.id}>
      ${onPick
        ? html`<button type="button" class="ev-item" aria-pressed=${active === c.id ? "true" : "false"} title=${w[c.id].meaning || undefined}
            onClick=${() => onPick(active === c.id ? "" : c.id)}>${body}</button>`
        : html`<span class="ev-item" title=${w[c.id].meaning || undefined}>${body}</span>`}
    </li>`;
  };
  return html`<ul class="ev-legend" data-testid=${testid} aria-label="Evidence classes">${EVIDENCE_CLASSES.map(item)}</ul>`;
}

/** The shown text of a cited field in a driver's sentence ("about 29 homes" -> "29"). */
function cited(item, field) {
  return item?.text?.cites?.find((c) => c.field === field)?.shown || "";
}

/** Open the Methods ledger filtered to `cls`. */
function openLedger(cls) {
  ledgerClass.value = cls;
  methodJump.value = "ledger";
}

/** One reform's line of the strip. `words` are the class words (labels only here). */
function StripRow({ k, ev, run, named, words }) {
  const mix = ev?.evidence_mix;
  if (!mix) return null;
  const counts = Object.entries(mix.counts || {}).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]);
  const drivers = run?.explanation?.drivers?.[k]?.items || [];
  const labelOf = (pid) => drivers.find((d) => d.parameter === pid)?.label || pid;
  const off = mix.result_class === "not_measured";
  return html`<li class="ev-row" data-reform=${k} data-testid="evidence-row">
    ${named && html`<span class="ev-row-name">${reformById(k)?.name || k}</span>`}
    ${off && html`<span class="not-measured" data-testid="ev-not-measured" title=${words.not_measured.meaning || undefined}>${words.not_measured.label}</span>`}
    <span class="ev-chips">
      ${counts.map(([cls, n]) => html`<a key=${cls} class="ev-chip" href=${hrefFor("method")} data-class=${cls} data-testid="ev-chip"
          title=${`${words[cls]?.label || cls}: ${n}. Open the Assumption Ledger at this class.`} onClick=${() => openLedger(cls)}>
        <${EvidenceMark} cls=${cls} /><span class="ev-label">${words[cls]?.label || cls}</span> <span class="ev-n">${n}</span></a>`)}
    </span>
    ${mix.top_inputs?.length > 0 &&
    html`<span class="ev-top" data-testid="ev-top">
      <span class="ev-top-head">What moves it most</span>
      <ol class="ev-top-list">
        ${mix.top_inputs.map((t, i) => {
          // The driver's own name and its homes at the input's low and high value (the run's
          // drivers, when it carries them); else the class word, as before.
          const d = drivers.find((x) => x.parameter === t.parameter);
          const lo = d ? cited(d, "total_low") : "";
          const hi = d ? cited(d, "total_high") : "";
          const cls = words[t.evidence_class]?.label || "—";
          return html`<li key=${i} class="ev-top-item" data-class=${t.evidence_class || ""} title=${`${labelOf(t.parameter)} (${cls})`}>
            <${EvidenceMark} cls=${t.evidence_class} />
            <span class="ev-top-name">${d ? d.label : cls}</span>
            ${lo && hi && html`<span class="ev-top-range" data-testid="ev-top-range">${lo} homes at its low end, ${hi} at its high end</span>`}
          </li>`;
        })}
      </ol>
    </span>`}
  </li>`;
}

/**
 * Several reforms as one compact table: a row per reform (its short name; "not measured" where
 * the run says so), a column per class any of them uses (its mark; the label for screen
 * readers and as the column's tooltip), the counts right-aligned (each a link to the ledger at
 * that class, as in the rows), and the marks' key under the table.
 */
function StripTable({ keys, ev, words }) {
  const used = IDS.filter((cls) => cls !== "not_measured" && keys.some((k) => (ev[k]?.evidence_mix?.counts?.[cls] || 0) > 0));
  return html`<div class="ev-table-wrap">
    <table class="ev-table" data-testid="evidence-table">
      <caption class="visually-hidden">Inputs of each reform by evidence class</caption>
      <thead><tr><th scope="col">Reform</th>${used.map((cls) => html`<th scope="col" class="num" key=${cls} title=${words[cls]?.label || cls}>
        <${EvidenceMark} cls=${cls} /><span class="visually-hidden">${words[cls]?.label || cls}</span></th>`)}</tr></thead>
      <tbody>${keys.map((k) => {
        const mix = ev[k].evidence_mix;
        const off = mix.result_class === "not_measured";
        return html`<tr key=${k} data-reform=${k} data-testid="evidence-row">
          <th scope="row" title=${reformById(k)?.name || k}>${reformById(k)?.short || k}
            ${off && html`<span class="not-measured" data-testid="ev-not-measured" title=${words.not_measured.meaning || undefined}>${words.not_measured.label}</span>`}</th>
          ${used.map((cls) => {
            const n = mix.counts?.[cls] || 0;
            return html`<td class="num" key=${cls}>${n > 0
              ? html`<a class="ev-chip" href=${hrefFor("method")} data-class=${cls} data-testid="ev-chip"
                  title=${`${words[cls]?.label || cls}: ${n}. Open the Assumption Ledger at this class.`} onClick=${() => openLedger(cls)}>
                  <span class="ev-n">${n}</span></a>`
              : html`<span class="ev-none" aria-label="None">–</span>`}</td>`;
          })}
        </tr>`;
      })}</tbody>
    </table>
    <ul class="ev-key" aria-hidden="true">${used.map((cls) => html`<li key=${cls}><${EvidenceMark} cls=${cls} />${words[cls]?.label || cls}</li>`)}</ul>
  </div>`;
}

/**
 * The strip for the run on screen: each reform's evidence mix, then the kind of its likely
 * range (`range_tag`, small). Nothing when the reply has no `evidence` block (older export).
 */
export function EvidenceStrip({ run, reforms, words = null }) {
  const ev = run?.evidence;
  if (!ev?.reforms || !reforms?.length) return null;
  const w = words || classWords();
  const keys = reforms.filter((k) => ev.reforms[k]);
  if (!keys.length) return null;
  const tag = (reforms.length > 1 ? ev.package : null) || ev.reforms[keys[0]];
  const table = keys.length > 1 && keys.every((k) => ev.reforms[k]?.evidence_mix && !ev.reforms[k].evidence_mix.top_inputs?.length);
  return html`<div class=${`ev-strip ${table ? "is-table" : ""}`} data-testid="evidence-strip">
    ${table
      ? html`<${StripTable} keys=${keys} ev=${ev.reforms} words=${w} />`
      : html`<ul class="ev-rows">${keys.map((k) => html`<${StripRow} key=${k} k=${k} ev=${ev.reforms[k]} run=${run} named=${keys.length > 1} words=${w} />`)}</ul>`}
    ${tag?.range_tag && html`<p class="ev-kind" data-testid="range-kind" title=${tag.range_words || undefined}>Likely range: ${tag.range_tag}</p>`}
  </div>`;
}

/** The right panel's evidence slots now in the page (found again whenever the page changes). */
function useSlots(on) {
  const [slots, setSlots] = useState([]);
  useEffect(() => {
    if (!on) {
      setSlots([]);
      return undefined;
    }
    const look = () => {
      const found = [...document.querySelectorAll('[data-slot="evidence"]')];
      setSlots((old) => (old.length === found.length && old.every((s, i) => s === found[i]) ? old : found));
    };
    look();
    const watch = new MutationObserver(look);
    watch.observe(document.body, { childList: true, subtree: true });
    return () => watch.disconnect();
  }, [on]);
  return slots;
}

/** The strip, drawn into each evidence slot of the right panel. */
export function EvidencePortal({ run, reforms, words = null }) {
  const on = Boolean(run?.evidence && reforms?.length);
  const slots = useSlots(on);
  if (!on) return null;
  return html`${slots.map((el) => createPortal(html`<${EvidenceStrip} run=${run} reforms=${reforms} words=${words} />`, el))}`;
}
