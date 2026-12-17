/**
 * The left panel ("Controls"): every control of the tool, one panel shared by every tool screen,
 * holding the inputs only, read top to bottom as numbered steps: 1 State → 2 Reforms → 3 Map.
 * Each numbered section sits in its own rounded card with a light border
 * (css/controls.css `.ctl-card`); no section carries a line explaining itself. Which result to
 * read is a row of tabs at the top of the Results panel (`ResultTabs`, drawn by ui/dock.js:
 * the reform's own name, then Why, only while a reform is on), not a control here; the Why
 * tab's own controls (the reform pills, "Add to scenario", the funnel stages for the map) sit
 * at the top of that tab, in the Results panel (screens/reform.js).
 *
 *   1 State     the US as small squares beside the turning wheel of every covered state
 *               (ui/state-chooser.js), then the county search (a county found opens at the
 *               top of the results, in its county section; its census tracts show on the map).
 *   2 Reforms   the five benchmark reforms as one-line switch rows: the name, the switch and a
 *               small "i" that opens the reform's short card (`ReformInfo`). No figures here:
 *               the homes a reform adds are results, at the top of the Results panel. Each
 *               reform's short description is its row's
 *               accessible description, shown as a small tip under the row on keyboard focus,
 *               and its whole description is the row's tooltip. "All five" and "Clear" sit on
 *               the title line.
 *   3 Map       the shell's "Map" section (ui/map-shows.js): Colour by, Show as, the
 *               Districts switch, the basemap.
 *   More        folded: Current law (the baseline), the state's bills and extra scenarios
 *               (never the headline), Score a bill (live app with the assistant on).
 *   Advanced    folded, on the Why tab only: the reform's assumptions (low, central, high and,
 *               in the local app, a value of the reader's own) and the baseline housing cycle
 *               (screens/reform.js `Assumptions`). Changing one changes the results.
 *   foot        one grey line: frozen at <as-of> · run <id> (the same run id the exports and
 *               the question box print), and the guided tour.
 *
 * Nothing here shows or makes a number.
 */
import "../../css/controls.css";
import { BENCHMARK_IDS, BILL_STATUS, offeredIn, reformById, reformsFor } from "../content/reforms.js";
import { api, asOf, canShow, IS_STATIC, rankingStability } from "../lib/api.js";
import { BENCHMARKS, presetOf, runId, runKey } from "../lib/answers.js";
import { shortRun } from "../lib/ask-links.js";
import { useJson, useRun } from "../lib/data.js";
import { createPortal } from "preact/compat";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import {
  attention,
  backToBaseline,
  defaultReform,
  engage,
  hrefFor,
  lastCounty,
  prefs,
  route,
  scenario,
  setPref,
  setReforms,
  toggleReform,
} from "../state/store.js";
import { Switch, useMedia } from "./bits.js";
import { BillScore } from "./bill-score.js";
import { useComparison } from "./comparisons.js";
import { CurrentLawNote } from "./current-law.js";
import { ExtraSwitches, overlapReason, useCatalog } from "./extras.js";
import { Icon } from "./icons.js";
import { EvidencePortal } from "./evidence-legend.js";
import { StateChooser } from "./state-chooser.js";
import { openTour } from "./topbar.js";

/**
 * Static site: why a switch is greyed. Every switch whose press would make a mix this site
 * does not hold is greyed out from the start; this short reason is its tooltip (on the greyed
 * switches only) and, for screen readers, its description (`aria-describedby` on
 * `STATIC_MIXES_ID`, a line kept out of sight), so nothing is added to the panel and nothing
 * changes on focus.
 */
export const STATIC_MIXES_NOTE = "Not on this site: this mix of reforms runs only in the local app.";
const STATIC_MIXES_ID = "static-mixes-why";

/** The folded panel's key words: "Baseline", "1 reform on", "3 reforms on". */
export function reformsOnWords(n) {
  return n ? `${n} ${n === 1 ? "reform" : "reforms"} on` : "Baseline";
}

/** The reforms a press on `id` would leave on (the same rule as `toggleReform` in state/store.js). */
function afterToggle(reforms, id) {
  if (reforms.includes(id)) return reforms.filter((r) => r !== id);
  const family = reformById(id)?.family;
  return [...reforms.filter((r) => reformById(r)?.family !== family), id];
}

/**
 * Static site only: the switches whose press would leave a mix this export did not save (a
 * set of reform ids). Nothing is greyed while the scenario in view is itself not saved (for
 * example a link with changed assumptions), so the reader can always find a way back.
 */
function useUnsaved(sc, ids) {
  const [blocked, setBlocked] = useState(new Set());
  const key = `${sc.state}|${sc.reforms.join(",")}|${JSON.stringify(sc.overrides)}|${sc.preset || "central"}|${ids.join(",")}`;
  useEffect(() => {
    if (!IS_STATIC) return undefined;
    let live = true;
    (async () => {
      const now = await canShow(sc);
      const out = new Set();
      if (now) {
        const checks = await Promise.all(ids.map((id) => canShow({ ...sc, reforms: afterToggle(sc.reforms, id) })));
        ids.forEach((id, i) => !checks[i] && out.add(id));
      }
      if (live) setBlocked(out);
    })();
    return () => {
      live = false;
    };
  }, [key]);
  return blocked;
}

/**
 * The benchmark reforms not measured statewide here (the ranking check's `not_measured`, e.g.
 * transit-oriented density in Maine): their row keeps the hatched "Not measured" chip, a word,
 * never a figure, with the server's status text as its tooltip. Every other row shows no
 * figure: the homes a reform adds are results (the Results panel).
 */
function useNotMeasured(state) {
  const st = useComparison(state, "ranking");
  const r = rankingStability(st.data);
  const out = {};
  for (const m of r?.not_measured || []) {
    const id = typeof m === "string" ? m : m?.key || m?.reform;
    if (!BENCHMARK_IDS.includes(id)) continue;
    out[id] = { text: html`<span class="not-measured" data-testid="not-measured">Not measured</span>`, title: (typeof m === "object" && (m?.text || m?.reason || m?.label)) || "" };
  }
  return out;
}

/** A section's title: a small grey number, then the name (and its quick buttons, if any). */
function Head({ n, id, children, quick = null }) {
  return html`<div class="ctl-head">
    <h3 class="ctl-title" id=${id}>${n && html`<span class="ctl-n" aria-hidden="true">${n}</span>`}${children}</h3>
    ${quick && html`<span class="group-quick">${quick}</span>`}
  </div>`;
}

/**
 * A reform's short card: a centred dialog over the page (dimmed, with a still blur behind it,
 * never an animated one), saying what the reform is in the app's own words: its one-line
 * description, and the reform's definition from the engine (`GET /reforms/KEY`: the handbook
 * text and the ledger's description). While a reform is on, a link opens its Why view (the Why
 * tab needs a reform on). Esc, the close button
 * or a press outside closes it, and the focus goes back to the "i" that opened it; Tab stays
 * inside while it is open.
 */
function ReformInfo({ reform, onClose }) {
  const detail = useJson(`reform:${reform.id}`, () => api.reform(reform.id));
  const box = useRef(null);
  const close = useRef(null);
  useEffect(() => {
    const back = document.activeElement;
    close.current?.focus({ preventScroll: true });
    const key = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      } else if (e.key === "Tab") {
        const f = [...(box.current?.querySelectorAll("button, [href]") || [])];
        if (!f.length) return;
        const i = f.indexOf(document.activeElement);
        if (e.shiftKey && i <= 0) {
          e.preventDefault();
          f[f.length - 1].focus();
        } else if (!e.shiftKey && i === f.length - 1) {
          e.preventDefault();
          f[0].focus();
        }
      }
    };
    document.addEventListener("keydown", key, true);
    return () => {
      document.removeEventListener("keydown", key, true);
      if (back && back.isConnected) back.focus({ preventScroll: true });
    };
  }, []);
  const d = detail.data?.definition;
  return createPortal(
    html`<div class="ri-veil" data-testid="reform-info-veil" onClick=${(e) => e.target === e.currentTarget && onClose()}>
      <div class="ri-card" role="dialog" aria-modal="true" aria-labelledby="ri-title" aria-describedby="ri-line" ref=${box}
          data-testid="reform-info">
        <div class="ri-head">
          <h2 class="ri-title" id="ri-title">${reform.name}</h2>
          <button type="button" class="btn btn-ghost btn-xs ri-close" ref=${close} onClick=${onClose}>
            <${Icon} name="close" size=${16} /><span class="visually-hidden">Close</span></button>
        </div>
        <p class="ri-line" id="ri-line">${reform.line}</p>
        ${d && html`<div class="ri-def">
          ${d.handbook_text && html`<p>${d.handbook_text}</p>`}
          ${d.description && html`<p class="ri-sub">${d.description}</p>`}
        </div>`}
        ${detail.loading && html`<p class="ri-sub" role="status">Loading the reform's definition…</p>`}
        ${scenario.value.reforms.length > 0 && html`<a class="btn btn-quiet btn-xs ri-more" href=${hrefFor("reform", reform.id)} onClick=${onClose}>
          Why <${Icon} name="chevronRight" size=${14} /></a>`}
      </div>
    </div>`,
    document.body,
  );
}

/** 2 Reforms: the five switches, with each one's middle estimate in the state in view. */
function ReformSwitches({ sc, catalog, unsaved }) {
  const offered = reformsFor(sc.state);
  const bench = offered.filter((r) => r.group === "benchmark");
  const allFive = BENCHMARK_IDS.every((id) => sc.reforms.includes(id)) && sc.reforms.length === BENCHMARK_IDS.length;
  const card = useRef(null);
  const press = (id) => !unsaved.has(id) && toggleReform(id);
  // "Choose on the left" (the results' prompt): open the panel, flash the reforms, focus the first switch.
  const ask = attention.value;
  useEffect(() => {
    if (ask.id !== "scenario") return undefined;
    if (prefs.value.leftMin) setPref({ leftMin: false });
    const t = setTimeout(() => {
      const el = card.current;
      if (!el) return;
      el.classList.remove("is-flash");
      void el.offsetWidth;
      el.classList.add("is-flash");
      el.querySelector(".switch")?.focus();
    }, 80);
    return () => clearTimeout(t);
  }, [ask.n]);
  // A long name keeps one line: when its row is too narrow for the name beside the figure
  // (a five-digit figure, or the "Not measured" chip), the reform's short name shows instead
  // (css/controls.css); the full name stays the switch's name for screen readers.
  const name = (r) =>
    r.short && r.short !== r.name && r.name.length > 20
      ? html`<span class="sw-long">${r.name}</span><span class="sw-short" aria-hidden="true">${r.short}</span>`
      : r.name;
  const [info, setInfo] = useState("");
  const nm = useNotMeasured(sc.state);
  const row = (r) => html`<div key=${r.id} class="sw-row" data-unsaved=${IS_STATIC ? String(unsaved.has(r.id)) : undefined}>
    <${Switch} on=${sc.reforms.includes(r.id)} label=${name(r)} caption=${r.hint || r.line} tip=${unsaved.has(r.id) ? STATIC_MIXES_NOTE : r.line}
      id=${r.id} onToggle=${() => press(r.id)} value=${nm[r.id] ? nm[r.id].text : null} valueTip=${nm[r.id]?.title || ""}
      reason=${(sc.reforms.includes(r.id) ? "" : overlapReason(catalog.blockers(r.id, sc.reforms))) || ""}
      reasonId=${unsaved.has(r.id) ? STATIC_MIXES_ID : ""} />
    <button type="button" class="sw-info" data-testid="reform-info-button" aria-haspopup="dialog"
        aria-label=${`What is ${r.name}?`} onClick=${() => setInfo(r.id)}>
      <${Icon} name="info" size=${15} /></button>
  </div>`;
  return html`<section class="ctl-sec ctl-card ctl-reforms scenario-body" ref=${card} aria-labelledby="ctl-reforms" data-testid="ctl-reforms">
    <${Head} n="2" id="ctl-reforms" quick=${html`
      <button type="button" class="btn btn-ghost btn-xs" aria-label="All five reforms" title="Switch on all five benchmark reforms"
        onClick=${() => setReforms([...BENCHMARK_IDS])} disabled=${allFive}>All five</button>
      <button type="button" class="btn btn-ghost btn-xs" aria-label="Back to baseline" title="Switch every reform off (current law)"
        onClick=${backToBaseline} disabled=${sc.reforms.length === 0 && Object.keys(sc.overrides).length === 0}>
        <${Icon} name="reset" size=${13} /><span>Clear</span></button>`}>Reforms<//>
    ${IS_STATIC && html`<span class="visually-hidden" id=${STATIC_MIXES_ID} data-testid="static-mixes">${STATIC_MIXES_NOTE}</span>`}
    <div class="switches is-compact is-tidy" role="group" aria-labelledby="ctl-reforms">${bench.map(row)}</div>
    ${info && reformById(info) && html`<${ReformInfo} reform=${reformById(info)} onClose=${() => setInfo("")} />`}
  </section>`;
}

/** The state's bills and the extra scenarios: one fold inside More, never the headline. */
function MoreScenarios({ sc, bills, catalog, unsaved }) {
  const n = bills.length + catalog.extras.length;
  if (!n) return null;
  const anyOn = [...bills, ...catalog.extras].some((x) => sc.reforms.includes(x.id));
  const row = (r) => html`<div key=${r.id} data-unsaved=${IS_STATIC ? String(unsaved.has(r.id)) : undefined}>
    <${Switch} on=${sc.reforms.includes(r.id)} label=${r.name} caption=${r.hint || r.line} tip=${unsaved.has(r.id) ? STATIC_MIXES_NOTE : r.line}
      id=${r.id} onToggle=${() => !unsaved.has(r.id) && toggleReform(r.id)}
      reason=${(sc.reforms.includes(r.id) ? "" : overlapReason(catalog.blockers(r.id, sc.reforms))) || ""}
      reasonId=${unsaved.has(r.id) ? STATIC_MIXES_ID : ""} />
  </div>`;
  return html`<details class="extra-group more-scenarios spine-variants" data-testid="extra-scenarios" open=${anyOn}>
    <summary><span>Variants · More scenarios</span><span class="limit-count">${n}</span><span class="spine-fold-tag">never the headline</span></summary>
    ${bills.length > 0 &&
    html`<div class="group" role="group" aria-labelledby="reforms-label-bills">
      <p class="field-label" id="reforms-label-bills">Pennsylvania bills: ${BILL_STATUS}; what-ifs</p>
      <div class="switches is-compact">${bills.map(row)}</div>
    </div>`}
    <${ExtraSwitches} sc=${sc} catalog=${catalog} />
  </details>`;
}

/** More: Current law, variants and bills, Score a bill. Open by itself while a variant is on. */
function MoreFold({ sc, catalog, unsaved }) {
  const offered = reformsFor(sc.state);
  const bills = offered.filter((r) => r.group === "bill");
  const anyOn = sc.reforms.some((id) => !BENCHMARK_IDS.includes(id));
  return html`<details class="ctl-more" data-testid="ctl-more" open=${anyOn}>
    <summary><span class="ctl-title">More</span><span class="ctl-more-tag">current law · bills · variants</span></summary>
    <div class="ctl-more-body">
      <${CurrentLawNote} state=${sc.state} />
      <${MoreScenarios} sc=${sc} bills=${bills} catalog=${catalog} unsaved=${unsaved} />
      <${BillScore} />
    </div>
  </details>`;
}

/**
 * The results' views, in order: the tabs at the top of the Results panel (ui/dock.js).
 * `screen` is the route; `show` the old row id (kept as `data-show`, so saved paths still hold);
 * `hint` the tab's tooltip. The first tab is the results of the reforms switched on, named by
 * them (`answerTab`); one county's result and profile open at its top (screens/state.js), so
 * there is no Place tab. Why reads the reforms switched on, so the row shows only while at
 * least one is on (`tabsFor`); with none on there is no row at all, and an address that names
 * Why (or Compare) opens the results (state/store.js `needsReform`). Comparing reforms is not
 * a tab: "Compare with other reforms" beside Story opens it (ui/compare-menu.js).
 */
export const RESULT_TABS = [
  { id: "answer", screen: "state", label: "Results", show: "answer", hint: "The state's homes added, and where; a county you pick" },
  { id: "why", screen: "reform", label: "Why", show: "how", hint: "Every step, the drivers, the evidence" },
];

/** A name this long or shorter fits the first tab whole; a longer one uses the reform's short name. */
const TAB_NAME_MAX = 26;

/**
 * The first tab's words for the reforms switched on: one reform by its own name ("Accessory
 * dwelling units"; a long name, or any name on a phone (`short`), by its short name); two by
 * their short names when they fit ("ADUs + Parking"); the five benchmarks alone "All five
 * reforms"; else "<n> reforms together". `title` is every full name, for the tooltip.
 */
export function answerTab(sc = scenario.value, short = false) {
  const list = sc.reforms.map((id) => reformById(id)).filter(Boolean);
  const title = list.map((r) => r.name).join(", ");
  if (list.length === 1) {
    const r = list[0];
    return { label: short || r.name.length > TAB_NAME_MAX ? r.short || r.name : r.name, title };
  }
  const five = list.length === BENCHMARK_IDS.length && list.every((r) => BENCHMARK_IDS.includes(r.id));
  if (five) return { label: "All five reforms", title };
  if (list.length === 2) {
    const two = `${list[0].short || list[0].name} + ${list[1].short || list[1].name}`;
    if (two.length <= (short ? 16 : TAB_NAME_MAX)) return { label: two, title };
  }
  return { label: list.length ? `${list.length} reforms together` : "Results", title };
}

/** The tabs to show: the reform's tab and Why while a reform is on, else none. */
export function tabsFor(sc = scenario.value) {
  return sc.reforms.length ? RESULT_TABS : [];
}

/** The tab in view: the screen's (the reform's tab holds an open county too); none on Compare. */
export function tabNow(name = route.value.name) {
  return { state: "answer", reform: "why" }[name] || "";
}

/**
 * A tab's address: Why opens the first reform on (else ADU); the reform's tab keeps its open
 * county and, pressed on another view, opens on the county last opened on it in this state.
 */
export function tabLink(id, sc = scenario.value) {
  const t = RESULT_TABS.find((x) => x.id === id);
  if (!t) return hrefFor("state");
  if (t.screen === "reform") {
    const first = sc.reforms.find((k) => BENCHMARK_IDS.includes(k)) || defaultReform();
    return hrefFor("reform", first);
  }
  const r = route.value;
  const last = lastCounty.value;
  const fips = r.name === "state" ? r.county : last.state === sc.state ? last.fips : "";
  return hrefFor("state", "", sc, fips);
}

/** The tab pressed with the keyboard on it: a new screen mounts a new panel, so it takes the focus back. */
let refocusTab = "";

/** A result tab's element id (the Results panel's body is labelled by the tab in view). */
export const resultTabId = (id) => `result-tab-${id}`;

/**
 * The row of tabs at the top of the Results panel: <the reforms on> · Why, only while a reform
 * is on (`tabsFor`; with none on, no row). They are
 * tabs to a screen reader (a tablist; the one in view is selected and labels the panel under
 * it, `panel` the id of the Results panel's body) and to the keyboard: Tab reaches the row
 * once, on the tab in view; Left / Right (round the ends), Home and End move along it; Enter
 * or Space opens the tab with the keyboard on it (each one is an engine run, so the arrows
 * only move). Each is still a link to its view's address (Back, a new tab and a shared link
 * work). One row, never a second row under it. On a phone the first tab uses short names.
 */
export function ResultTabs({ panel = "" }) {
  const sc = scenario.value;
  const now = tabNow();
  const tabs = tabsFor(sc);
  const phone = useMedia("(max-width: 767px)");
  const first = answerTab(sc, phone);
  const nav = useRef(null);
  useLayoutEffect(() => {
    if (!refocusTab) return;
    const el = nav.current?.querySelector(`[data-tab="${refocusTab}"]`);
    refocusTab = "";
    el?.focus({ preventScroll: true });
  }, [now]);
  if (!tabs.length) return null;
  // With no tab in view (Compare, or not a results screen), the first one takes the Tab stop.
  const stop = tabs.some((t) => t.id === now) ? now : tabs[0].id;
  const move = (e) => {
    const tabs = [...(nav.current?.querySelectorAll("[role=tab]") || [])];
    const i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    if (e.key === " " || e.key === "Spacebar") {
      e.preventDefault();
      tabs[i].click();
      return;
    }
    const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    tabs[(to + tabs.length) % tabs.length].focus();
  };
  // The row stays inside its "Results views" navigation landmark (laid out as if it were not there).
  return html`<nav aria-label="Results views" style="display: contents">
    <div class="result-tabs" role="tablist" aria-label="Results views" data-testid="results-tabs" ref=${nav}
      onKeyDown=${move}>
    ${tabs.map((t) => {
      const on = t.id === now;
      const named = t.id === "answer";
      return html`<a key=${t.id} id=${resultTabId(t.id)} role="tab" class=${`result-tab ${on ? "is-now" : ""}`}
          href=${tabLink(t.id, sc)} data-tab=${t.id} data-show=${t.show} data-screen=${t.screen} title=${named ? first.title : t.hint}
          aria-selected=${on ? "true" : "false"} aria-current=${on ? "page" : undefined}
          aria-controls=${panel || undefined} tabindex=${t.id === stop ? "0" : "-1"}
          onClick=${(e) => {
            if (e.currentTarget.contains(document.activeElement)) refocusTab = t.id;
            engage();
          }}>${named ? first.label : t.label}</a>`;
    })}
  </div></nav>`;
}

/**
 * The scenario this screen's numbers are for: on Reform (the Why tab), the reform alone (none
 * for a state bill opened in a state that does not offer it: nothing is run).
 */
function shownScenario(name, param, sc) {
  if (name === "reform") return { state: sc.state, reforms: offeredIn(param, sc.state) ? [param] : [], overrides: sc.overrides, preset: sc.preset };
  return sc;
}

/** The run the screen reads (the same request the right panel makes; nothing runs twice). */
function useShownRun(sc) {
  const r = route.value;
  const shown = shownScenario(r.name, r.param, sc);
  return { shown, run: useRun(shown, { skip: r.name === "reform" && !shown.reforms.length }) };
}

/** The foot: frozen at <as-of> · run <id> (the run the screen reads), and the tour. */
function Foot({ shown, run }) {
  const data = run.data;
  const when = data ? asOf(data) : null;
  const id = data?.hashes ? runId(data, runKey(shown.reforms, shown.overrides || {}, BENCHMARKS, presetOf(shown))) : "";
  return html`<footer class="ctl-foot">
    <p class="ctl-prov" data-testid="provenance">
      ${when && html`<span data-testid="spine-asof">frozen at ${when}</span>`}
      ${id && html`<span data-testid="spine-run" title=${id}>run <code>${shortRun(id)}</code></span>`}
    </p>
    <button type="button" class="btn btn-ghost btn-xs tour-btn" aria-label="Take the tour" title="Take the guided tour" onClick=${openTour}>
      <${Icon} name="play" size=${12} /><span>Tour</span>
    </button>
  </footer>`;
}

/**
 * The reforms the Why tab offers, as pills at its top (in the Results panel): the reforms
 * switched on, in the order they were switched on, and the reform the Why tab shows
 * (`current`) when a link opened it while it is off (only where this state offers it: a
 * Pennsylvania bill in Maine gets no pill). Each pill opens the Why tab on that reform alone;
 * the one in view is marked. A state bill's pill says what the bill is ("ADU bill"); its full
 * name and line are its tooltip.
 */
export function WhyPicker({ sc, current = "" }) {
  const extra = current && !sc.reforms.includes(current) && offeredIn(current, sc.state);
  const ids = extra ? [...sc.reforms, current] : sc.reforms;
  const list = ids.map((id) => reformById(id)).filter(Boolean);
  return html`<nav class="pills why-pills" aria-label="Choose a reform to explain" data-testid="why-picker">
    ${list.map((r) => html`<a class="pill" key=${r.id} href=${hrefFor("reform", r.id)} data-reform=${r.id}
      title=${`${r.name}: ${r.line}`} aria-current=${r.id === current ? "page" : undefined}
      onClick=${engage}>${r.short}${r.group === "bill" && html`<span class="pill-sub"> · ADU bill</span>`}</a>`)}
  </nav>`;
}

/**
 * The whole left panel. `advanced` is the Why tab's assumptions (the closed Advanced fold at
 * the end); `find` the shell's county search; `mapSection` the shell's "Map" section. (The Why
 * tab's own controls sit at the top of that tab, in the Results panel: screens/reform.js.)
 */
export function Controls({ advanced = null, find = null, mapSection = null }) {
  const sc = scenario.value;
  const catalog = useCatalog(sc.state);
  const unsaved = useUnsaved(sc, reformsFor(sc.state).map((r) => r.id));
  const { shown, run } = useShownRun(sc);
  // The run's own evidence words for this state (older exports: none).
  const baseWords = run.data?.state === sc.state ? run.data?.evidence?.baseline?.range_words || "" : "";
  return html`<div class="controls" data-testid="controls">
    <section class="ctl-sec ctl-card ctl-state" aria-labelledby="ctl-state">
      <${Head} n="1" id="ctl-state">State<//>
      <${StateChooser} state=${sc.state} words=${baseWords} />
      ${find}
    </section>
    <${ReformSwitches} sc=${sc} catalog=${catalog} unsaved=${unsaved} />
    ${mapSection}
    <${MoreFold} sc=${sc} catalog=${catalog} unsaved=${unsaved} />
    ${advanced && html`<details class="ctl-more ctl-advanced" data-testid="ctl-advanced">
      <summary><span class="ctl-title">Advanced</span><span class="ctl-more-tag">assumptions</span></summary>
      <div class="ctl-more-body">${advanced}</div>
    </details>`}
    <${Foot} shown=${shown} run=${run} />
    <${EvidencePortal} run=${run.data} reforms=${shown.reforms} />
  </div>`;
}
