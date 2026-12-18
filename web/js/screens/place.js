/**
 * One county on the Answer: the county section that takes the Answer's results while a county
 * is picked (screens/state.js). It was the Place screen; it is part of the Answer now, so the
 * Results keep their Answer tab. The state's results wait, hidden, until the county closes.
 *
 *   top          "Back to <state>" and a close (x) button, the county's name, then one
 *                headline and a few facts, no notes:
 *                  - the headline (`PlaceResult`): what it is in one line ("Homes permitted
 *                    under current law, 2027–2031", or the homes the reforms add), its likely
 *                    range in large type as a number button (the formula, inputs and sources),
 *                    its middle under it, and a tiny map of where the county is;
 *                  - at most four key facts (`CountyFacts`), as label and value rows: with
 *                    nothing on, its rank among the state's counties ("Rank by baseline
 *                    homes", "1st of 67") and three profile facts (homes, permits, people;
 *                    each with its source as its tooltip); with reforms on, the baseline and
 *                    the change from it (ui/county-panel.js `CountyNumbers`) and the rank.
 *   detail       shown at once under the key facts (no Expand button), in the same panel (the
 *                panel keeps its width; the reader scrolls), each block one card under a short
 *                heading (css/facts.css):
 *                each reform alone and the transit-status ladders; "State districts", the
 *                State House and Senate districts that cover it as one small table per chamber
 *                (the first three, then "Show all N districts"); the homes added in each tract
 *                (map and table, the first ten rows, then "Show all N tracts"); whether the
 *                rule is in force there (one benchmark reform on; in the live app also "What
 *                would move it", asked for only when it comes near: it runs the reform's
 *                variants); "Key figures" (cost,
 *                transit, places like this one); how the place ranks among the state's
 *                counties (a table: value over rank); the sections with a chart or summary
 *                points as cards (headline, up to three points, up to three charts from
 *                ui/charts.js); what is not measured here (one closed row each); the county's
 *                notes; "Background facts"; and one closed "More detail" fold: every section's
 *                facts as label and value rows with their source numbers (the first eight,
 *                then "Show all N facts"; and the charts past the first three), the "Is the
 *                rule in force?" cards, how sure, the source list (the first ten, then "Show
 *                all N sources") and the background facts.
 * Pressing a key figure opens the full profile at that section. Esc, "Back to <state>" or the
 * close button take the county off the Answer and give the keyboard back to where it was.
 * A county's census tracts are drawn on the map while it is open (ui/tract-layer.js); a tract
 * has no page of its own.
 * The state context (ui/context-card.js: sun and shade, migration, jobs at large firms,
 * housing costs, buyers, growth rank, the patterns) sits in the closed Background drawer,
 * "Background facts (not in the estimate)", at the end of "More detail": off the default
 * path and off the tour.
 *
 *   #/state?v=1&s=PA&c=42003             the Answer with Allegheny County open
 *   #/state?v=1&s=PA&c=42003020100       an older tract link: opens its county (42003)
 *   #/place/42003?v=1&s=PA               an old Place link: opens the first address
 *
 * A section with no data for the place is not drawn as an empty block: it is listed under
 * "Not measured here" with what its sources cover, so it is never read as zero.
 *
 * Every fact shows its source on hover (title) or tap (a short note under it), and a numbered
 * footnote that matches the source list. Nothing here computes a number: the text comes from
 * the profile endpoint, through lib/api.js (the back end, or the exported files on the static
 * site). "Share link" (with Slides and Export, ui/actions.js) copies the address, which holds
 * the state and the county; "Print / save PDF" opens the full detail and prints the county
 * with the print rules in css/place-print.css.
 */
import printCss from "../../css/place-print.css?url";
import { api, IS_STATIC } from "../lib/api.js";
import { signal } from "@preact/signals";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { countyFocus, scenario, showToast } from "../state/store.js";
import { BENCHMARK_IDS } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { ConfidencePanel } from "../ui/confidence.js";
import { ContextPanel } from "../ui/context-card.js";
import { ImplementationRows } from "../ui/implementation.js";
import { Empty } from "../ui/bits.js";
import { ProfileChart } from "../ui/charts.js";
import { Icon } from "../ui/icons.js";
import { scrollInPanel } from "../ui/preview.js";
import { WhenNear } from "../ui/answer-lines.js";
import { TinyMap } from "../ui/tiny-map.js";
import { CountyNotes, CountyNumbers, CountyTracts, FactBlock, useCountyReply, useShowAll } from "../ui/county-panel.js";
import { CHAMBERS, useDistrictReply } from "../ui/districts-layer.js";
import { LeverCard } from "../ui/lever.js";
import { Num } from "../ui/popover.js";
import { scenarioWords } from "../ui/spine.js";
import { SpineFold } from "../ui/spine.js";
import "../../css/baseline-card.css";
import "../../css/look.css";

/**
 * Load a list or a profile; returns {data, error, loading}. `key` names the request (it
 * changes when the request changes); `load` makes it. An empty key loads nothing.
 */
function useJson(key, load) {
  const [state, setState] = useState({ data: null, error: "", loading: Boolean(key) });
  useEffect(() => {
    if (!key) {
      setState({ data: null, error: "", loading: false });
      return undefined;
    }
    let live = true;
    setState({ data: null, error: "", loading: true });
    load()
      .then((data) => live && setState({ data, error: "", loading: false }))
      .catch((err) => live && setState({ data: null, error: String(err.message || err), loading: false }));
    return () => {
      live = false;
    };
  }, [key]);
  return state;
}

function Fact({ fact, notes, sources }) {
  const [open, setOpen] = useState(false);
  const src = sources[fact.source] || {};
  const where = fact.measured_at;
  const detail = `${src.name || fact.source} (${src.publisher || ""}), ${fact.vintage}. Year: ${fact.year}. Measured by ${where}.`;
  const margin = fact.range_text ? ` Survey range (90% margin of error): ${fact.range_text}.` : "";
  const c = fact.comparison;
  // A value in words (not a number) is set under its label, across the row.
  const words = String(fact.text || "").length > 22;
  return html`<div class=${`fact ${words ? "is-words" : ""}`}>
    <dt class="fact-label">${fact.label}</dt>
    <dd class="fact-body">
      <span class=${`fact-value ${fact.value == null ? "is-none" : ""}`}>${fact.text}</span>
      <button type="button" class="fact-src" title=${detail} aria-expanded=${open ? "true" : "false"}
        aria-label=${`Source ${notes[fact.source]}: ${detail}`} onClick=${() => setOpen(!open)}>
        [${notes[fact.source]}]</button>
      ${c && c.words && html`<span class="fact-compare">${c.words}: ${c.text} in ${c.name}</span>`}
      ${fact.range_text && html`<span class="fact-range">range ${fact.range_text}</span>`}
      ${open && html`<span class="fact-note">${detail}${margin}${fact.note ? ` How: ${fact.note}.` : ""}</span>`}
    </dd>
  </div>`;
}

/** A section's summary: up to three points (`summary_points`) or its one sentence. */
function Summary({ summary, points }) {
  if (Array.isArray(points) && points.length) {
    return html`<ul class="place-points">${points.slice(0, 3).map((t) => html`<li>${typeof t === "string" ? t : t.text}</li>`)}</ul>`;
  }
  if (Array.isArray(summary)) {
    return html`<ul class="place-points">${summary.slice(0, 3).map((t) => html`<li>${typeof t === "string" ? t : t.text}</li>`)}</ul>`;
  }
  return summary ? html`<p class="place-summary">${summary}</p>` : null;
}

/** A section's one-line headline, when the API sends one. */
function headlineOf(section) {
  const h = section.headline;
  if (!h) return "";
  if (typeof h === "string") return h;
  const words = h.words ? ` (${h.words})` : "";
  return h.label ? `${h.label}: ${h.text}${words}` : `${h.text || ""}${words}`;
}

/** Charts a section card shows; the rest wait in "More detail" with the section's facts. */
const CARD_CHARTS = 3;

function SectionCard({ section, sources }) {
  const head = headlineOf(section);
  const charts = (section.charts || []).slice(0, CARD_CHARTS);
  return html`<section class="card place-card" id=${`sec-${section.key}`} aria-labelledby=${`sec-${section.key}-title`}>
    <header class="card-head"><div>
      <h3 class="card-title" id=${`sec-${section.key}-title`}>${section.title}</h3>
      ${head && html`<p class="place-headline">${head}</p>`}
    </div></header>
    <div class="card-body">
      <${Summary} summary=${section.summary} points=${section.summary_points} />
      ${charts.length > 0 && html`<div class="place-charts">${charts.map((c) => html`<${ProfileChart} key=${c.id} chart=${c} sources=${sources} />`)}</div>`}
    </div>
  </section>`;
}

// Kept beside FactGroup, its one user, so the two move together (an import is hoisted).
import { LimitsFold, sentencesOf } from "../ui/limits.js";

/** Facts a section shows in "More detail" before "Show all N facts". */
const FACTS_FIRST = 8;

/**
 * A section's facts, for "More detail": its charts past the card's first three, its facts as
 * aligned rows (label, value, source number; the first few, then "Show all N facts"), and what
 * it cannot tell: short by default (ui/limits.js, the first two of the section's own sentences
 * as one-line bullets; "Show all limits (N)" opens them in full). Its headline is left out
 * when the section has a card above (the card shows the same line).
 */
function FactGroup({ section, notes, sources, carded = false }) {
  const facts = section.facts || [];
  const [rows, more] = useShowAll(facts, FACTS_FIRST, "facts", `facts-all-${section.key}`);
  return html`<section class="look-sub place-fact-group" id=${`facts-${section.key}`} data-section=${section.key}
      aria-labelledby=${`facts-${section.key}-title`}>
    <header class="fx-head">
      <h4 class="look-sub-title fx-title" id=${`facts-${section.key}-title`}>${section.title}: facts</h4>
      <span class="fx-meta">${facts.length}</span>
    </header>
    ${!carded && headlineOf(section) && html`<p class="place-headline">${headlineOf(section)}</p>`}
    ${(section.charts || []).length > CARD_CHARTS &&
    html`<div class="place-charts">${section.charts.slice(CARD_CHARTS).map((c) => html`<${ProfileChart} key=${c.id} chart=${c} sources=${sources} />`)}</div>`}
    <dl class="facts">
      ${rows.map((f) => html`<${Fact} key=${f.id || f.label} fact=${f} notes=${notes} sources=${sources} />`)}
    </dl>
    ${more}
    ${section.limits && html`<div class="place-limits" data-testid="place-limits">
      <p class="place-limits-title"><strong>What this cannot tell you</strong></p>
      <${LimitsFold} n=${2} compact=${true} testid=${`place-limits-${section.key}`} label=${`Every limit of ${section.title}`}
        groups=${[{ key: section.key, title: "", items: Array.isArray(section.limits) ? section.limits : sentencesOf(section.limits) }]} />
    </div>`}
  </section>`;
}

/**
 * How the place ranks among the state's counties (the API's `ranks`), if it sent them: one
 * table, a row per measure with its value and, under it, its rank (the API's text; the rank in
 * words, "17th lowest of 67 counties", is the row's tooltip and is read out with the rank).
 */
function Ranks({ ranks }) {
  const list = Array.isArray(ranks) ? ranks : ranks?.items || [];
  if (!list.length) return null;
  const rows = list.map((r) => ({
    id: r.id || r.label,
    label: r.label || r.measure || r.title || "",
    rank: r.rank_text || r.text_rank || (r.rank != null && (r.of || r.count) ? `${r.rank} of ${r.of || r.count}` : ""),
    value: r.text || "",
    words: r.words || "",
  }));
  return html`<section class="card place-card place-ranks" id="sec-ranks" aria-labelledby="sec-ranks-title">
    <header class="card-head"><div><h3 class="card-title" id="sec-ranks-title">How it ranks among the state's counties</h3></div></header>
    <div class="card-body fx-table-wrap">
      <table class="fx-table">
        <caption class="visually-hidden">Ranks among the state's counties</caption>
        <thead><tr><th scope="col">Measure</th><th scope="col" class="num">Value and rank</th></tr></thead>
        <tbody>
          ${rows.map((r) => html`<tr key=${r.id} title=${r.words || undefined}>
            <th scope="row">${r.label}</th>
            <td class="num rk-cell">
              <span class="rk-value">${r.value || html`<span class="fx-none">No value</span>`}</span>
              <span class="rk-rank rank-word-value">${r.rank}${r.words && html`<span class="visually-hidden">: ${r.words}</span>`}</span>
            </td>
          </tr>`)}
        </tbody>
      </table>
    </div>
  </section>`;
}

/** A section with nothing to show: not built, no data, or built with no facts and no charts. */
function isEmpty(s) {
  return s.status !== "ok" || (!(s.facts || []).length && !(s.charts || []).length);
}

let coverageTable = null; // web/js/content/coverage.json, loaded once when first needed
function useCoverage(on) {
  const [table, setTable] = useState(null);
  useEffect(() => {
    if (!on) return;
    coverageTable ||= import("../content/coverage.json").then((m) => m.default || m);
    coverageTable.then(setTable).catch(() => setTable({ sections: {} }));
  }, [on]);
  return table;
}

/**
 * The sections with nothing to show, one row each (its name); a row opens to what it would be
 * built from and what those sources cover (generated from the source registry by
 * src/visionhousing/profile/coverage.py), so "not measured here" is never read as zero.
 */
function NotMeasured({ sections }) {
  const table = useCoverage(sections.length > 0);
  if (!sections.length) return null;
  return html`<section class="card place-card place-later" id="sec-later" aria-labelledby="sec-later-title"
      data-testid="not-measured">
    <header class="card-head"><div>
      <h3 class="card-title" id="sec-later-title">Not measured here (${sections.length})</h3>
      <p class="card-sub">No data for this place. Not a zero.</p>
    </div></header>
    <div class="card-body">
      <ul class="coverage-list">
        ${sections.map((s) => {
          const c = table?.sections?.[s.key];
          return html`<li class="coverage-item" data-section=${s.key}>
            <details class="coverage-fold">
              <summary>${s.title}</summary>
              ${c ? html`<p data-testid="coverage-text">${c.text}</p>` : table && html`<p>No source is registered for this section yet.</p>`}
            </details>
          </li>`;
        })}
      </ul>
    </div>
  </section>`;
}

/**
 * The Background drawer: "Background facts (not in the estimate)". Sun and shade, the moves
 * between counties (migration), the pre-declared patterns and the rest of the state context
 * (ui/context-card.js, unchanged inside). It is closed by default, sits after the profile, and
 * is off the tour: none of it feeds the estimate. The sun-and-shade map layer stays in the
 * Map section, labelled as background.
 */
export function Background({ open, onToggle, children }) {
  return html`<${SpineFold} id="background" title="Background facts (not in the estimate)"
      tag="sun and shade, migration, patterns" open=${open} onToggle=${onToggle}>
    <ul class="look-points">
      <li>Not used in the estimate (the sunny-yard share only where the ADU card says so).</li>
    </ul>
    ${open && children}
  <//>`;
}

/** The sections a reader sees first, in this order (the rest follow, then "More detail"). */
const KEY_SECTIONS = ["people", "housing", "permits", "affordability", "transit", "typology"];
const KEY_TILES = 6;

/** The ready sections in key order: the key ones first, then the rest in the profile's order. */
function keyOrder(sections) {
  const ready = sections.filter((s) => !isEmpty(s) && s.facts?.length);
  const rank = (s) => (KEY_SECTIONS.includes(s.key) ? KEY_SECTIONS.indexOf(s.key) : KEY_SECTIONS.length);
  return [...ready].sort((a, b) => rank(a) - rank(b));
}

/** The section a pressed key figure asks for; the full profile goes there once it is drawn. */
const placeGo = signal("");

/** Bring a section of the drawn profile into view (its card, or its facts in "More detail"). */
function goTo(id) {
  const el = document.getElementById(id);
  // Drawn and shown (a closed fold's content is in the page but not shown).
  const seen = el && (typeof el.checkVisibility === "function" ? el.checkVisibility() : el.getClientRects().length > 0);
  if (!seen) return false;
  scrollInPanel(el, { offset: 48 });
  const head = el.querySelector("h3, h4");
  head?.setAttribute("tabindex", "-1");
  head?.focus({ preventScroll: true });
  return true;
}

/** Sources the list shows before "Show all N sources". */
const SOURCES_FIRST = 10;

/**
 * The profile's sources, numbered as the facts cite them: the name, then its publisher, its
 * vintage and its id in small type; the first few, then "Show all N sources".
 */
function SourceList({ sources, pack = "" }) {
  const all = Object.entries(sources || {});
  const [rows, more] = useShowAll(all, SOURCES_FIRST, "sources", "sources-show-all");
  return html`<section class="card place-card" id="sec-sources" aria-labelledby="sec-sources-title">
    <header class="card-head"><div><h3 class="card-title" id="sec-sources-title">Sources</h3></div>
      <span class="fx-meta">${all.length}</span></header>
    <div class="card-body">
      <ol class="place-sources">
        ${rows.map(([id, src]) => html`<li key=${id}>
          <span class="src-name">${src.name}</span>
          <span class="src-meta">${[src.publisher, src.vintage].filter(Boolean).join(" · ")} · <code>${id}</code></span>
        </li>`)}
      </ol>
      ${more}
      ${pack && html`<p class="place-hint">Data pack ${pack}</p>`}
    </div>
  </section>`;
}

/**
 * The full profile (in the county's detail): how the place ranks, the sections with a chart or summary
 * points as cards (headline, points, charts), what is not measured here, and one closed "More
 * detail" fold with every section's facts and sources, the rule-in-force cards, how sure, the
 * source list and the background facts.
 */
function Profile({ profile, state, detailOpen, onDetail, ctxOpen, setCtxOpen, names, ruleShown = "", extra = null }) {
  const notes = {};
  Object.keys(profile.sources).forEach((id, i) => {
    notes[id] = i + 1;
  });
  const ready = profile.sections.filter((s) => !isEmpty(s));
  // A card for each section with a picture or points; a section of plain facts waits in "More detail".
  const shown = ready.filter((s) => (s.charts || []).length || (s.summary_points || []).length);
  const carded = new Set(shown.map((s) => s.key));
  const later = profile.sections.filter(isEmpty);
  const on = scenario.value.reforms.filter((k) => BENCHMARK_IDS.includes(k));
  // A pressed key figure: its card, or (a section with no chart) its facts in "More detail",
  // which opens first. The detail may still be drawing, so it tries for a few frames.
  const go = placeGo.value;
  useEffect(() => {
    if (!go) return undefined;
    const card = shown.some((s) => s.key === go);
    if (!card) onDetail(true);
    let tries = 0;
    let raf = 0;
    const step = () => {
      if (goTo(card ? `sec-${go}` : `facts-${go}`) || tries++ > 40) placeGo.value = "";
      else raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [go]);
  return html`<div class="place-profile">
    <${Ranks} ranks=${profile.ranks} />
    <div class="place-grid">
      ${shown.map((s) => html`<${SectionCard} key=${s.key} section=${s} sources=${profile.sources} />`)}
    </div>
    <${NotMeasured} sections=${later} />
    ${extra}
    <details class="look-more" id="place-detail" data-testid="place-detail" open=${detailOpen}
        onToggle=${(e) => e.currentTarget.open !== detailOpen && onDetail(e.currentTarget.open)}>
      <summary class="look-more-head">More detail</summary>
      <div class="look-more-body">
        ${keyOrder(ready).map((s) => html`<${FactGroup} key=${s.key} section=${s} notes=${notes} sources=${profile.sources} carded=${carded.has(s.key)} />`)}
        ${(on.length ? on : BENCHMARK_IDS).filter((k) => k !== ruleShown).map((k) => html`<${ImplementationRows} key=${k} state=${state} geoid=${profile.geoid.slice(0, 5)} reform=${k} h=${3} />`)}
        <${ConfidencePanel} state=${state} h=${3} />
        <${SourceList} sources=${profile.sources} pack=${profile.pack_hash} />
        <${Background} open=${ctxOpen} onToggle=${setCtxOpen}>
          <${ContextPanel} state=${state} level="county"
            geoid=${profile.geoid} names=${names} collapsible=${true} open=${ctxOpen} onToggle=${setCtxOpen} /><//>
      </div>
    </details>
  </div>`;
}

/**
 * The place at a glance (in the county's detail): a grid of up to six key figures (the key sections first:
 * people, homes, permits, cost, transit, places like this one; `skip` the ones the short
 * view's facts already show), one tile per section (its first fact: the API's text and label).
 * A long value (words, not a number) is set at body size (`is-words`). Pressing a tile opens
 * the full profile at that section.
 */
function Brief({ profile, skip = [] }) {
  const tiles = keyOrder(profile.sections).filter((s) => !skip.includes(s.key)).slice(0, KEY_TILES);
  if (!tiles.length) return null;
  return html`<${FactBlock} title="Key figures" id="place-key-title" className="place-key">
  <ul class="key-grid" aria-labelledby="place-key-title">
    ${tiles.map((s, i) => {
      const f = s.facts[0];
      return html`<li class="key-tile stagger" style=${`--i: ${i}`} key=${s.key}>
        <button type="button" class="key-tile-btn" title=${headlineOf(s) || s.title} onClick=${() => {
          placeGo.value = s.key;
        }}>
          <span class="key-tile-kicker">${s.title}</span>
          <strong class=${`key-tile-value ${String(f.text || "").length > 16 ? "is-words" : ""}`}>${f.text}</strong>
          <span class="key-tile-label">${f.label}</span>
        </button>
      </li>`;
    })}
  </ul><//>`;
}

/**
 * The county's headline under the scenario (the map reply's own text: homes added, or the
 * baseline with nothing on): one line saying what it is and for which years, its likely range
 * in large type as a number button (pressed: the formula, inputs, assumptions and sources),
 * its middle under it, and a tiny map of where the county is in the state.
 */
function PlaceResult({ map, sc, fips, span = "" }) {
  const row = map?.data?.counties?.find((c) => c.fips === fips);
  const any = sc.reforms.length > 0;
  const n = any ? row?.added : row?.baseline;
  const ids = map?.data?.ids?.[any ? "added" : "baseline"];
  const name = row?.name || fips;
  const off = any && row?.added?.not_measured;
  const when = span ? `, ${span}` : "";
  const what = any ? `Homes added: ${scenarioWords(sc.reforms)}${when}` : `Homes permitted under current law${when}`;
  return html`<section class="look-card place-result" data-testid="place-result" aria-labelledby="place-result-title">
    <div class="pr-head">
      <div class="pr-text">
        <p class="look-kicker" id="place-result-title">${what}</p>
        ${off
          ? html`<p class="pr-big" data-testid="place-result-value">${row.added.shown.p50}</p>`
          : n?.shown
            ? html`${n.shown.p10 !== n.shown.p90
                ? html`<p class="pr-big pr-range" data-testid="place-result-range"><${Num}
                    of=${`${name}: ${any ? "homes added" : "baseline homes"}`} text=${`${n.shown.p10} to ${n.shown.p90}`} n=${{ ...n, ...ids }} /></p>`
                : null}
              ${n.shown.p10 !== n.shown.p90
                ? html`<p class="pr-sub pr-middle" data-testid="place-result-value">middle <b class="fig">${n.shown.p50}</b></p>`
                : html`<p class="pr-big" data-testid="place-result-value">${n.shown.p50}</p>`}`
            : html`<p class="pr-sub">${map?.loading ? "Loading the county's result…" : "No result for this county in this run."}</p>`}
      </div>
      <${TinyMap} state=${sc.state} marked=${[fips]} w=${96} testid="tiny-map-place" label=${`Where ${name} is in the state`} />
    </div>
  </section>`;
}

/** The profile sections whose first fact is a key fact of the short view, in this order. */
const FACT_SECTIONS = ["housing", "permits", "people"];

/**
 * The county's key facts, at most four, as one short list: its rank among the state's
 * counties (the map reply's first ranking), then, with nothing on, the first fact of the
 * homes, permits and people sections of its profile (the API's text and label, the source as
 * the tooltip) or, with reforms on, its baseline and the change from it (`CountyNumbers`).
 */
function CountyFacts({ map, sc, fips, row, ids, run, name, profile }) {
  const ranking = (map?.data?.rankings || [])[0];
  const rank = ranking?.rows?.find((r) => r.fips === fips);
  const rankRow = rank?.rank_text && html`<div><dt>${ranking.label ? `Rank by ${ranking.label.toLowerCase()}` : "Rank"}</dt>
    <dd data-testid="place-result-rank">${rank.rank_text}</dd></div>`;
  if (sc.reforms.length) {
    return html`<${CountyNumbers} sc=${sc} fips=${fips} row=${row} ids=${ids} run=${run} name=${name} skipLead=${true}
      part="rows" tail=${rankRow} />`;
  }
  const facts = FACT_SECTIONS.map((k) => (profile?.sections || []).find((s) => s.key === k && !isEmpty(s) && s.facts?.length))
    .filter(Boolean)
    .map((s) => {
      const f = s.facts[0];
      const src = profile.sources?.[f.source] || {};
      const from = `${src.name || f.source}${src.publisher ? ` (${src.publisher})` : ""}, ${f.vintage}`;
      return html`<div key=${s.key} data-section=${s.key}><dt>${f.label}</dt>
        <dd title=${`Source: ${from}`}>${f.text}<span class="visually-hidden">. Source: ${from}</span></dd></div>`;
    });
  if (!rankRow && !facts.length) return null;
  return html`<dl class="county-numbers county-facts" data-testid="county-facts">${rankRow}${facts}</dl>`;
}

/** Districts a chamber's table shows before "Show all N districts". */
const DISTRICTS_FIRST = 3;

/**
 * The State House and Senate districts that cover this county (the district reply's own rows),
 * one small table per chamber, most of the county's homes first: the district, the share of
 * the county's 2020 homes in it, and what the scenario adds in the whole district (with nothing
 * on: the homes permitted there), middle. Only where the state's districts are exported.
 */
function YourDistricts({ sc, fips, lower, upper }) {
  const any = sc.reforms.length > 0;
  const parts = CHAMBERS.map(([id, word], i) => {
    const reply = i === 0 ? lower : upper;
    const rows = (reply?.districts || [])
      .map((d) => ({ d, c: (d.counties_touched || []).find((c) => c.fips === fips) }))
      .filter((x) => x.c)
      .sort((a, b) => b.c.weight - a.c.weight);
    return { id, word, rows };
  }).filter((p) => p.rows.length);
  if (!parts.length) return null;
  return html`<${FactBlock} title="State districts" id="place-districts-title" testid="place-districts"
      className="place-districts">
    ${parts.map((p) => html`<${ChamberTable} key=${p.id} part=${p} any=${any} />`)}
  <//>`;
}

/** One chamber's districts in the county: its first rows, then "Show all N districts". */
function ChamberTable({ part, any }) {
  const [rows, more] = useShowAll(part.rows, DISTRICTS_FIRST, "districts", `districts-all-${part.id}`);
  // "State House District 182" under "State House" reads "District 182".
  const lead = new RegExp(`^.*?\\b${part.word}\\s+(?=\\S)`);
  return html`<div class="pd-chamber fx-table-wrap" data-chamber=${part.id}>
    <table class="fx-table">
      <caption class="fx-caption">State ${part.word} <span class="fx-meta">${part.rows.length}</span></caption>
      <thead><tr>
        <th scope="col">District</th>
        <th scope="col" class="num">Share of county's 2020 homes</th>
        <th scope="col" class="num">${any ? "Added" : "Permitted"} in the district, middle</th>
      </tr></thead>
      <tbody>
        ${rows.map(({ d, c }) => {
          const homes = any ? d.headline?.homes?.shown?.p50 : d.baseline?.shown?.p50;
          const share = /^\S+%/.exec(c.shown || "")?.[0] || c.shown;
          return html`<tr key=${d.id} title=${`${d.name || d.id}: ${c.shown}`}>
            <th scope="row" class="pd-name">${String(d.name || d.id).replace(lead, "")}</th>
            <td class="num">${share}</td>
            <td class="num">${homes ? html`<span class="fig">${homes}</span>` : html`<span class="fx-none">No figure</span>`}</td>
          </tr>`;
        })}
      </tbody>
    </table>
    ${more}
  </div>`;
}

/** The county's print page link (css/place-print.css), made once and kept. */
let printLink = null;

/**
 * Turn the county's print page (css/place-print.css) on while a county is open on the Answer:
 * printed, the page holds the county section only.
 *
 * The link is added once, the first time a county opens, and never removed: closing the
 * county sets its media to "not all", so the rules apply nowhere, and opening one again sets
 * "print". Removing the link instead cancelled the file's request when the county closed
 * before it had loaded (a failed request in the browser log).
 */
function usePrintPage() {
  useEffect(() => {
    if (!printLink) {
      printLink = document.createElement("link");
      printLink.rel = "stylesheet";
      printLink.href = printCss;
      printLink.dataset.screen = "place";
      document.head.appendChild(printLink);
    }
    printLink.media = "print";
    return () => {
      printLink.media = "not all";
    };
  }, []);
}

/** "Print / save PDF" in the Share and export menu while a county is open (screens/state.js). */
export const countyPrint = signal(0);

/** The Share and export menu's item that prints the open county's full profile. */
export const COUNTY_PRINT_ITEM = {
  id: "print-place",
  label: "Print / save PDF",
  hint: "This county's full profile, printed or saved as a PDF",
  run: () => {
    countyPrint.value += 1;
  },
};

/**
 * The county section of the Answer (screens/state.js puts it at the top of the results while
 * a county is open). `geoid` is the county (5 digits); `map`
 * the shell's map reply (the county's numbers and rank); `run` the Answer's run (the reforms
 * alone, the transit status); `onClose` takes the county off the Answer.
 */
export function CountyAnswer({ map, sc, geoid, run = null, onClose }) {
  usePrintPage();
  const state = sc.state;
  const county = geoid;
  const ids = map?.data?.ids;
  const row = map?.data?.counties?.find((c) => c.fips === county);
  const list = useJson(`counties/${state}`, () => api.places(state, { level: "county", limit: 500 }));
  const prof = useJson(`profile/${state}/${geoid}`, () => api.profile(state, geoid));
  const profile = prof.data;
  const names = Object.fromEntries((list.data?.places || []).map((p) => [p.geoid, p.name]));
  const name = row?.name || names[county] || profile?.name || county;
  const title = name;
  const back = `Back to ${stateName(state)}`;
  // A link with a county code that is not one of this state's counties (a typo, another
  // state's code): once the county list is in, the county is closed and a short note says so.
  const unknown = Boolean(list.data) && !list.error && (list.data.places || []).length > 0 && !row && !names[county];
  useEffect(() => {
    if (!unknown) return;
    showToast(`No county ${county} in ${stateName(state)}`, 3600);
    onClose?.();
  }, [unknown]);
  // The state context (background facts, ui/context-card.js): behind one button, at the end of
  // "More detail" in the full profile.
  const [ctxOpen, setCtxOpen] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const openContext = () => {
    // The background is at the end of "More detail": open it first.
    setDetailOpen(true);
    setCtxOpen(true);
    requestAnimationFrame(() => {
      const el = document.getElementById("sec-context");
      scrollInPanel(el, { offset: 48 });
      el?.querySelector("h3")?.focus({ preventScroll: true });
    });
  };
  // "Print / save PDF": the printed page is the full profile, so open "More detail", let it
  // draw, then print.
  const asked = countyPrint.value;
  const seenAsk = useRef(asked);
  useEffect(() => {
    if (asked === seenAsk.current) return undefined;
    seenAsk.current = asked;
    setDetailOpen(true);
    const t = setTimeout(() => window.print(), 300);
    return () => clearTimeout(t);
  }, [asked]);
  // The county's other replies: its tracts and notes, its districts. The detail waits for them
  // with the profile, so nothing lands late and pushes the rest down (no load shift).
  const countyReply = useCountyReply(sc, county);
  const lower = useDistrictReply(sc, "lower", true);
  const upper = useDistrictReply(sc, "upper", true);
  const settled = (r) => !r.loading || r.data || r.error;
  const ready = !map?.loading && settled(countyReply) && settled(lower) && settled(upper) && settled(prof);
  // One benchmark reform on: whether its rule is in force here heads the facts (the full
  // profile keeps the others).
  const one = sc.reforms.length === 1 && BENCHMARK_IDS.includes(sc.reforms[0]) ? sc.reforms[0] : "";
  // Opened (or moved to another county): the section comes into view at the top of the results
  // and, when the reader opened it from a control (the map, a list, the search, a link), the
  // keyboard goes to its name, so the next Tab is inside it; a page opened on a county keeps
  // the keyboard at the top of the page. Where the keyboard was when it opened is kept:
  // closing gives it back there (else to the Answer's first heading).
  const box = useRef(null);
  const head = useRef(null);
  // (Read while drawing: the control that opened it may be gone by the time the effect runs,
  // the county table's row for one.)
  const at = typeof document === "undefined" ? null : document.activeElement;
  const opener = useRef(at);
  useLayoutEffect(() => {
    scrollInPanel(box.current, { offset: 0 });
    // (Not from a list box: its arrow keys change the choice as they move.)
    const asked = countyFocus.wanted;
    countyFocus.wanted = false;
    if (asked || (at && at !== document.body && at.tagName !== "SELECT")) head.current?.focus({ preventScroll: true });
  }, [geoid]);
  useLayoutEffect(() => {
    const el = box.current;
    return () => {
      const was = opener.current;
      const inside = el && (el.contains(document.activeElement) || document.activeElement === document.body);
      if (!inside) return;
      requestAnimationFrame(() => {
        const ok = was && was !== document.body && was.isConnected && was.getClientRects().length > 0 && !was.closest("[inert]");
        const to = ok ? was : document.querySelector('[data-zone="right"] .dock-body .rp-head, [data-zone="right"] .dock-body h2, [data-zone="right"] .dock-body h3');
        if (to && !ok && !to.hasAttribute("tabindex")) to.setAttribute("tabindex", "-1");
        to?.focus({ preventScroll: !ok });
      });
    };
  }, []);
  return html`<section class="county-answer" data-testid="county-answer" data-geoid=${geoid} ref=${box}
      aria-labelledby="county-title">
    <div class="county-answer-bar">
      <button type="button" class="btn btn-quiet btn-xs county-back" onClick=${onClose} title="Back to the state's results (Esc)"
          data-testid="county-back">
        <${Icon} name="chevronLeft" size=${15} /><span>${back}</span></button>
      <button type="button" class="btn btn-ghost btn-icon county-close" onClick=${onClose} data-testid="county-close"
          aria-label=${`Close ${title}: back to the results for ${stateName(state)}`} title="Close (Esc)">
        <${Icon} name="close" size=${16} /></button>
    </div>
    <h2 class="county-answer-title" id="county-title" tabindex="-1" ref=${head} data-testid="look-head">${title}</h2>
    ${profile?.synthetic &&
    html`<p class="place-banner">Synthetic test state: these numbers are made up for testing and are not real data.</p>`}
    <${PlaceResult} map=${map} sc=${sc} fips=${county} span=${run?.explanation?.span || ""} />
    ${!ready && html`<p class="place-hint county-answer-wait" role="status">Loading the county's profile…</p>`}
    ${ready && html`<div class="look county-answer-body" data-view="place">
      <${CountyFacts} map=${map} sc=${sc} fips=${county} row=${row} ids=${ids} run=${run} name=${name} profile=${profile} />
      ${prof.error && html`<${Empty} kind="unknown" title="No profile for this place">${prof.error}<//>`}
      <div class="look-full county-detail" id="place-full" role="region" aria-label=${`${title}: details`}
          data-testid="county-detail">
        <${CountyNumbers} sc=${sc} fips=${county} row=${row} ids=${ids} run=${run} name=${name} skipLead=${true} part="more" />
        <${YourDistricts} sc=${sc} fips=${county} lower=${lower.data} upper=${upper.data} />
        <${CountyTracts} sc=${sc} fips=${county} name=${name} county=${countyReply} />
        ${one && html`<${ImplementationRows} state=${state} geoid=${county} reform=${one} h=${3} />`}
        ${!IS_STATIC && one && html`<${WhenNear}><${LeverCard} state=${state} county=${county} reform=${one} h=${3} /><//>`}
        ${profile && html`<${Brief} profile=${profile} skip=${sc.reforms.length ? [] : FACT_SECTIONS} />`}
        ${!profile && html`<${CountyNotes} data=${countyReply.data} title="Notes" />`}
        ${profile && html`<${Profile} profile=${profile} state=${state} detailOpen=${detailOpen} onDetail=${setDetailOpen}
          ctxOpen=${ctxOpen} setCtxOpen=${setCtxOpen} names=${names} ruleShown=${one}
          extra=${html`<${CountyNotes} data=${countyReply.data} title="Notes" />
            <button type="button" class="btn btn-quiet btn-xs place-context-open" data-testid="open-context" onClick=${openContext}>
              <${Icon} name="info" size=${15} /><span>Background facts (not in the estimate)</span></button>`} />`}
      </div>
    </div>`}
  </section>`;
}
