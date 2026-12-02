/**
 * The Current law card (answer 1, "The question": what current law already allows).
 *
 * One card that regroups pieces that used to sit apart (PRODUCT_SPINE.md §3). It reuses the
 * existing components as they are; nothing is rewritten:
 *   - What this law changes: the map mode's switch (ui/law-changes.js `LawToggle`) and, while
 *     it is on, its summary and "Read next" list (`ReadNext`). "This rule changed here" stays
 *     on the county card and on each municipal row the mode opens.
 *   - Transit status: the per-stop status table of a transit reform (ui/tod-status.js
 *     `StatusTable`).
 *   - Implementation: who acts and by when (ui/implementation.js `ImplementationRows`).
 *   - The state's bills (Pennsylvania): shown as what-ifs that did not pass, with the session
 *     end date from content/reforms.js (`BILL_STATUS`); each opens on the Reform screen.
 *
 * `CurrentLawCard` is the full card on the Reform screen's Decision tab; `CurrentLawNote` is
 * the short form for the State screen's left panel (the bills as what-ifs and where the full
 * card lives). Every value shown is the API's; the dates are the law table's own words.
 */
import { BILL_STATUS, BENCHMARK_IDS, reformsFor } from "../content/reforms.js";
import { html } from "../lib/html.js";
import { hrefFor } from "../state/store.js";
import { ImplementationRows } from "./implementation.js";
import { LAW_REFORMS, LawToggle, ReadNext } from "./law-changes.js";
import { StatusTable, statusView } from "./tod-status.js";

/** The state's bills, each with its status line. */
function billsOf(state) {
  return reformsFor(state).filter((r) => r.group === "bill");
}

/** The bills as what-ifs: "PA House Bill 2186: did not pass (session ended 30 Nov 2026). What-if →". */
function BillWhatIfs({ state, current = "" }) {
  const bills = billsOf(state);
  if (!bills.length) return null;
  return html`<div class="law-bills" data-testid="law-bills">
    <p class="field-label">State bills, as what-ifs</p>
    <ul class="bill-whatifs">
      ${bills.map((b) => html`<li key=${b.id} data-bill=${b.id}>
        ${b.id === current ? html`<strong>${b.name}</strong>` : html`<a href=${hrefFor("reform", b.id)}>${b.name}</a>`}:
        <span class="bill-status">${b.status || BILL_STATUS}</span>. ${b.line}
      </li>`)}
    </ul>
  </div>`;
}

/**
 * The full card (Reform screen, Decision tab). `run` is the reform's run reply, `names` maps
 * a county code to its name (for the transit table), `lawOn` says the law map mode is on.
 */
export function CurrentLawCard({ state, id, run, names = {}, lawOn = false }) {
  const lawHere = LAW_REFORMS.includes(id);
  const impl = BENCHMARK_IDS.includes(id) || billsOf(state).some((b) => b.id === id);
  const status = statusView(run, id);
  return html`<section class="card current-law" aria-labelledby="current-law-title" data-testid="current-law">
    <header class="card-head"><div>
      <h2 class="card-title" id="current-law-title">Current law</h2>
      <p class="card-sub">What the law in force already allows, what this rule changes, and how it would be put in place. The baseline is current law.</p>
    </div></header>
    <div class="card-body">
      ${lawHere && html`<p class="law-toggle-row"><${LawToggle} /></p>`}
      ${lawOn && html`<${ReadNext} state=${state} reform=${id} />`}
      <${StatusTable} view=${status} names=${names} />
      ${impl && html`<${ImplementationRows} state=${state} reform=${BENCHMARK_IDS.includes(id) ? id : "adu"} h=${3} />`}
      <${BillWhatIfs} state=${state} current=${id} />
    </div>
  </section>`;
}

/** The short form on the State screen: the bills as what-ifs, and where the full card is. */
export function CurrentLawNote({ state }) {
  return html`<details class="spine-fold current-law-note" data-testid="current-law-note">
    <summary>Current law <span class="spine-fold-tag">the baseline</span></summary>
    <div class="spine-fold-body">
      <p class="card-sub">The baseline is current law. Open a reform on the Reform screen for its Current law card: what the law changes, implementation and transit status.</p>
      <${BillWhatIfs} state=${state} />
    </div>
  </details>`;
}
