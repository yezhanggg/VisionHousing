/**
 * Mode "Place" ("One place" under Show): a plain profile of one county (or one census tract).
 *   left panel   the shared left panel (ui/controls.js; "One place" is marked under Show),
 *                with this screen's own part: search a county, pick a tract, open the
 *                background facts
 *   right panel  one headline, "<place> at a glance", and up to six key figures (people, homes,
 *                permits, cost, transit, places like this one: each tile is a section's first
 *                fact). The short view (the default) stops there with "Expand" (ui/preview.js
 *                `LookMore`); pressed, the full detail opens under it in the same panel (the
 *                panel keeps its width; the reader scrolls): how the place ranks among the
 *                state's counties, the sections
 *                with a chart or summary points as cards (headline, up to three points, up to
 *                three charts from ui/charts.js), what is not measured here, and one closed
 *                "More detail" fold: every section's facts with their sources (and the charts
 *                past the first three), the "Is the rule in force?" cards, how sure, the
 *                source list and the background facts.
 * Clicking a county on the map opens its profile; the place is centred on the map. Pressing a
 * key figure opens the full profile at that section.
 * The state context (ui/context-card.js: sun and shade, migration, jobs at large firms,
 * housing costs, buyers, growth rank, the patterns) sits in the closed Background drawer,
 * "Background facts (not in the estimate)", at the end of "More detail": off the default
 * path and off the tour. "Background facts" in the left panel opens both.
 *
 *   #/place?v=1&s=PA            search a county by name
 *   #/place/42003?v=1&s=PA      that county's profile
 *   #/place/42003020100?v=1&s=PA one tract's profile (picked from its county)
 *
 * A section with no data for the place is not drawn as an empty block: it is listed under
 * "Not measured here" with what its sources cover, so it is never read as zero.
 *
 * Every fact shows its source on hover (title) or tap (a short note under it), and a numbered
 * footnote that matches the source list. Nothing here computes a number: the text comes from
 * the profile endpoint, through lib/api.js (the back end, or the exported files on the static
 * site). "Share link" (with Slides and Export, ui/actions.js) copies the address, which holds
 * the state and the place; "Print / save PDF" opens the full detail and prints it with the
 * print rules in app.css. With no place picked, "Expand" holds the state's background facts.
 */
import printCss from "../../css/place-print.css?url";
import { api, IS_STATIC, LOCAL_LINE } from "../lib/api.js";
import { signal } from "@preact/signals";
import { html, useContext, useEffect, useState } from "../lib/html.js";
import { lastCounty, lookMore, navigate, route, scenario, setLookMore } from "../state/store.js";
import { BENCHMARK_IDS } from "../content/reforms.js";
import { ConfidencePanel } from "../ui/confidence.js";
import { ContextPanel } from "../ui/context-card.js";
import { ImplementationRows } from "../ui/implementation.js";
import { Empty } from "../ui/bits.js";
import { ProfileChart, RankRows } from "../ui/charts.js";
import { Dock, FindSlot, ResultActions } from "../ui/dock.js";
import { districtView } from "../ui/map-state.js";
import { Icon } from "../ui/icons.js";
import { LookMore, scrollInPanel } from "../ui/preview.js";
import { TinyMap } from "../ui/tiny-map.js";
import { TractMap } from "../ui/county-panel.js";
import { CHAMBERS, useDistrictReply } from "../ui/districts-layer.js";
import { scenarioWords } from "../ui/spine.js";
import { scenarioQuery } from "../lib/api.js";
import { useJson as useCached } from "../lib/data.js";
import { reformById } from "../content/reforms.js";
import { SpineFold } from "../ui/spine.js";
import "../../css/baseline-card.css";
import "../../css/look.css";

const MAX_MATCHES = 8;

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

function PlaceSearch({ places, current }) {
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const matches = q
    ? places.filter((p) => p.name.toLowerCase().includes(q) || p.geoid.includes(q)).slice(0, MAX_MATCHES)
    : [];
  const pick = (geoid) => {
    setQuery("");
    navigate("place", geoid);
  };
  return html`<div class="place-search">
    <label class="field">
      <span class="field-label">Find a county</span>
      <span class="field-search">
        <${Icon} name="search" />
        <input class="input" type="search" value=${query} placeholder="Type a county name"
          autocomplete="off" aria-describedby="place-search-hint"
          onInput=${(e) => setQuery(e.currentTarget.value)}
          onKeyDown=${(e) => {
            if (e.key === "Enter" && matches.length) pick(matches[0].geoid);
          }} />
      </span>
    </label>
    <p class="place-hint" id="place-search-hint">
      ${places.length ? `${places.length} counties. Press Enter to open the first match.` : ""}
    </p>
    ${matches.length > 0 &&
    html`<ul class="place-matches" aria-label="Matching counties">
      ${matches.map(
        (p) => html`<li><button type="button" class="place-match"
            aria-current=${p.geoid === current ? "true" : undefined} onClick=${() => pick(p.geoid)}>
          <span>${p.name}</span><span class="place-code">${p.geoid}</span>
        </button></li>`,
      )}
    </ul>`}
    ${q && matches.length === 0 && html`<p class="place-hint">No county matches “${query}”.</p>`}
  </div>`;
}

function TractPicker({ state, county, current }) {
  const { data } = useJson(`tracts/${state}/${county}`, async () =>
    (await api.tractsAvailable(state)) ? api.places(state, { level: "tract", q: county, limit: 500 }) : null,
  );
  const tracts = (data?.places || []).filter((p) => p.geoid.startsWith(county));
  if (!tracts.length) return null;
  return html`<label class="field place-tracts">
    <span class="field-label">Look at one census tract</span>
    <select class="select" value=${current.length === 11 ? current : ""}
      onChange=${(e) => navigate("place", e.currentTarget.value || county)}>
      <option value="">The whole county</option>
      ${tracts.map((t) => html`<option value=${t.geoid}>${t.name.split(",")[0]} (${t.geoid})</option>`)}
    </select>
  </label>`;
}

function Fact({ fact, notes, sources }) {
  const [open, setOpen] = useState(false);
  const src = sources[fact.source] || {};
  const where = fact.measured_at;
  const detail = `${src.name || fact.source} (${src.publisher || ""}), ${fact.vintage}. Year: ${fact.year}. Measured by ${where}.`;
  const margin = fact.range_text ? ` Survey range (90% margin of error): ${fact.range_text}.` : "";
  const c = fact.comparison;
  return html`<div class="fact">
    <dt class="fact-label">${fact.label}</dt>
    <dd class="fact-body">
      <span class="fact-value">${fact.text}</span>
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

/**
 * A section's facts, for "More detail": its charts past the card's first three, each fact with
 * its source number, and what it cannot tell.
 */
function FactGroup({ section, notes, sources }) {
  return html`<section class="look-sub place-fact-group" id=${`facts-${section.key}`} data-section=${section.key}
      aria-labelledby=${`facts-${section.key}-title`}>
    <h4 class="look-sub-title" id=${`facts-${section.key}-title`}>${section.title}: facts</h4>
    ${headlineOf(section) && html`<p class="place-headline">${headlineOf(section)}</p>`}
    ${(section.charts || []).length > CARD_CHARTS &&
    html`<div class="place-charts">${section.charts.slice(CARD_CHARTS).map((c) => html`<${ProfileChart} key=${c.id} chart=${c} sources=${sources} />`)}</div>`}
    <dl class="facts">
      ${section.facts.map((f) => html`<${Fact} fact=${f} notes=${notes} sources=${sources} />`)}
    </dl>
    ${section.limits && html`<p class="place-limits"><strong>What this cannot tell you:</strong> ${section.limits}</p>`}
  </section>`;
}

/** How the place ranks among the state's counties (the API's `ranks`), if it sent them. */
function Ranks({ ranks }) {
  const list = Array.isArray(ranks) ? ranks : ranks?.items || [];
  if (!list.length) return null;
  const items = list.map((r) => ({
    label: r.label || r.measure || r.title || "",
    rank_text: r.rank_text || r.text_rank || "",
    rank: r.rank,
    of: r.of || r.count,
    direction: r.direction,
    value_text: r.text,
    words: r.words,
  }));
  return html`<section class="card place-card place-ranks" id="sec-ranks" aria-labelledby="sec-ranks-title">
    <header class="card-head"><div><h3 class="card-title" id="sec-ranks-title">How it ranks among the state's counties</h3></div></header>
    <div class="card-body"><${RankRows} title="Ranks among counties" items=${items} /></div>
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
 * The sections with nothing to show, each with what it would be built from and what those
 * sources cover (generated from the source registry by src/visionhousing/profile/coverage.py),
 * so "not measured here" is never read as zero.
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
            <h4>${s.title}</h4>
            ${c ? html`<p data-testid="coverage-text">${c.text}</p>` : table && html`<p>No source is registered for this section yet.</p>`}
          </li>`;
        })}
      </ul>
    </div>
  </section>`;
}

/**
 * The sections the static site leaves out of a tract page (the export's index lists them):
 * each says it is in the local app, and the button opens the county page, which keeps every
 * section. The live app sends every section, so this shows nothing there.
 */
function LocalSections({ state, profile }) {
  const tract = profile.level === "tract";
  const { data } = useJson(tract ? `local-sections/${state}` : "", () => api.tractLocalSections(state));
  const shown = new Set(profile.sections.map((s) => s.key));
  const list = (data?.sections || []).filter((s) => !shown.has(s.key));
  if (!tract || !list.length) return null;
  return html`<section class="card place-card place-later" id="sec-local" aria-labelledby="sec-local-title"
      data-testid="local-sections">
    <header class="card-head"><div>
      <h3 class="card-title" id="sec-local-title">On the county page (${list.length})</h3>
      <p class="card-sub">General facts about the place. This site keeps them on the county page. For the tract: ${LOCAL_LINE}</p>
    </div></header>
    <div class="card-body">
      <ul class="coverage-list">
        ${list.map((s) => html`<li class="coverage-item" data-section=${s.key}>
          <h4>${s.title}</h4>
          <p>${data.note}</p>
        </li>`)}
      </ul>
      <button type="button" class="btn btn-quiet btn-xs" onClick=${() => navigate("place", profile.county)}>
        <span>Open the page for ${profile.county_name || profile.county}</span></button>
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
function Background({ open, onToggle, children }) {
  return html`<${SpineFold} id="background" title="Background facts (not in the estimate)"
      tag="sun and shade, migration, patterns" open=${open} onToggle=${onToggle}>
    <ul class="look-points">
      <li>General facts about the place.</li>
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

/**
 * The full profile (under "Expand"): how the place ranks, the sections with a chart or summary
 * points as cards (headline, points, charts), what is not measured here, and one closed "More
 * detail" fold with every section's facts and sources, the rule-in-force cards, how sure, the
 * source list and the background facts.
 */
function Profile({ profile, state, detailOpen, onDetail, ctxOpen, setCtxOpen, names }) {
  const notes = {};
  Object.keys(profile.sources).forEach((id, i) => {
    notes[id] = i + 1;
  });
  const ready = profile.sections.filter((s) => !isEmpty(s));
  // A card for each section with a picture or points; a section of plain facts waits in "More detail".
  const shown = ready.filter((s) => (s.charts || []).length || (s.summary_points || []).length);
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
    <${LocalSections} state=${state} profile=${profile} />
    <details class="look-more" id="place-detail" data-testid="place-detail" open=${detailOpen}
        onToggle=${(e) => e.currentTarget.open !== detailOpen && onDetail(e.currentTarget.open)}>
      <summary class="look-more-head">More detail</summary>
      <div class="look-more-body">
        <p class="card-sub">Every fact, by section. Tap a [number] for its source.</p>
        ${keyOrder(ready).map((s) => html`<${FactGroup} key=${s.key} section=${s} notes=${notes} sources=${profile.sources} />`)}
        ${(on.length ? on : BENCHMARK_IDS).map((k) => html`<${ImplementationRows} key=${k} state=${state} geoid=${profile.geoid.slice(0, 5)} reform=${k} h=${3} />`)}
        <${ConfidencePanel} state=${state} h=${3} />
        <section class="card place-card" id="sec-sources" aria-labelledby="sec-sources-title">
          <header class="card-head"><div><h3 class="card-title" id="sec-sources-title">Sources</h3></div></header>
          <div class="card-body">
            <ol class="place-sources">
              ${Object.entries(profile.sources).map(
                ([id, src]) => html`<li>${src.name} (${src.publisher}), ${src.vintage}. <code>${id}</code></li>`,
              )}
            </ol>
            ${profile.pack_hash && html`<p class="place-hint">Data pack ${profile.pack_hash}</p>`}
          </div>
        </section>
        <${Background} open=${ctxOpen} onToggle=${setCtxOpen}>
          <${ContextPanel} state=${state} level=${profile.level === "tract" ? "tract" : "county"}
            geoid=${profile.geoid} names=${names} collapsible=${true} open=${ctxOpen} onToggle=${setCtxOpen} /><//>
      </div>
    </details>
  </div>`;
}

/**
 * The place at a glance: a grid of up to six key figures (the key sections first: people,
 * homes, permits, cost, transit, places like this one), one tile per section (its first
 * fact: the API's text and label). A long value (words, not a number) is set at body size
 * (`is-words`). Pressing a tile opens the full profile at that section.
 */
function Brief({ profile }) {
  const tiles = keyOrder(profile.sections).slice(0, KEY_TILES);
  return html`<ul class="key-grid" aria-label="Key figures">
    ${tiles.map((s, i) => {
      const f = s.facts[0];
      return html`<li class="key-tile stagger" style=${`--i: ${i}`} key=${s.key}>
        <button type="button" class="key-tile-btn" title=${headlineOf(s) || s.title} onClick=${() => {
          placeGo.value = s.key;
          if (!lookMore.peek()) setLookMore(true);
        }}>
          <span class="key-tile-kicker">${s.title}</span>
          <strong class=${`key-tile-value ${String(f.text || "").length > 16 ? "is-words" : ""}`}>${f.text}</strong>
          <span class="key-tile-label">${f.label}</span>
        </button>
      </li>`;
    })}
  </ul>`;
}

/**
 * The top of Place: the scenario's result for this county (the map reply's own text: homes
 * added, or the baseline with nothing on, its likely range, its rank among the state's
 * counties), a tiny map of where the county is in the state, and, with a reform on, the homes
 * it adds in each census tract (the county panel's tract map, from the county reply).
 */
function PlaceResult({ map, sc, fips, county = null }) {
  const row = map?.data?.counties?.find((c) => c.fips === fips);
  const ranking = (map?.data?.rankings || [])[0];
  const rank = ranking?.rows?.find((r) => r.fips === fips);
  const any = sc.reforms.length > 0;
  const tractKey = sc.reforms.find((k) => county?.tract_results?.reforms?.[k]);
  const n = any ? row?.added : row?.baseline;
  const name = row?.name || fips;
  const off = any && row?.added?.not_measured;
  return html`<section class="look-card place-result" data-testid="place-result" aria-labelledby="place-result-title">
    <div class="pr-head">
      <div class="pr-text">
        <p class="look-kicker" id="place-result-title">${any ? `${scenarioWords(sc.reforms)}, ${name}` : `Current law, ${name}`}</p>
        ${off
          ? html`<p class="pr-big" data-testid="place-result-value">${row.added.shown.p50}</p>`
          : n?.shown
            ? html`<p class="pr-big" data-testid="place-result-value">${n.shown.p50} <span class="pr-unit">${any ? "added, middle" : "permitted, middle"}</span></p>
              ${n.shown.p10 !== n.shown.p90 && html`<p class="pr-sub">likely ${n.shown.p10} to ${n.shown.p90}</p>`}`
            : html`<p class="pr-sub">${map?.loading ? "Loading the county's result…" : "No result for this county in this run."}</p>`}
        ${rank?.rank_text && html`<p class="pr-sub" data-testid="place-result-rank">${rank.rank_text}${ranking.label ? ` by ${ranking.label.toLowerCase()}` : ""}</p>`}
      </div>
      <${TinyMap} state=${sc.state} marked=${[fips]} w=${96} testid="tiny-map-place" label=${`Where ${name} is in the state`} />
    </div>
    ${tractKey && html`<div class="pr-tracts">
      <p class="pr-sub">Homes added by ${reformById(tractKey)?.short || tractKey} in each census tract, middle</p>
      <${TractMap} county=${county} reformKey=${tractKey} />
    </div>`}
  </section>`;
}

/**
 * "Your district": the State House and Senate districts that cover this county (the district
 * reply's own rows: their names, the share of the county's 2020 homes in each, and what the
 * scenario adds there). Only where the state's districts are exported; nothing otherwise.
 */
function YourDistricts({ sc, fips, lower, upper }) {
  const any = sc.reforms.length > 0;
  const parts = CHAMBERS.map(([id, word], i) => {
    const reply = i === 0 ? lower : upper;
    const rows = (reply?.districts || [])
      .map((d) => ({ d, c: (d.counties_touched || []).find((c) => c.fips === fips) }))
      .filter((x) => x.c)
      .sort((a, b) => b.c.weight - a.c.weight);
    return { id, word, rows: rows.slice(0, 3), more: Math.max(0, rows.length - 3) };
  }).filter((p) => p.rows.length);
  if (!parts.length) return null;
  return html`<section class="look-card place-districts" data-testid="place-districts" aria-labelledby="place-districts-title">
    <p class="look-kicker" id="place-districts-title">Your district</p>
    ${parts.map((p) => html`<div class="pd-chamber" key=${p.id}>
      <p class="pd-word">State ${p.word}</p>
      <ul class="pd-list">
        ${p.rows.map(({ d, c }) => {
          const homes = any ? d.headline?.homes?.shown?.p50 : d.baseline?.shown?.p50;
          return html`<li key=${d.id}><span class="pd-name">${d.name || d.id}</span>
            <span class="pd-share">${c.shown}</span>
            ${homes && html`<span class="pd-homes">${homes} ${any ? "added" : "permitted"} in the whole district, middle</span>`}</li>`;
        })}
      </ul>
      ${p.more > 0 && html`<p class="pd-more">and ${p.more} more</p>`}
    </div>`)}
  </section>`;
}

/** The Place screen's print page link (css/place-print.css), made once and kept. */
let printLink = null;

/**
 * Turn the Place screen's print page (css/place-print.css) on while the screen is open.
 *
 * The link is added once, the first time the screen opens, and never removed: leaving the
 * screen sets its media to "not all", so the rules apply nowhere, and opening it again sets
 * "print". Removing the link instead cancelled the file's request when the screen closed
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

export function PlaceMode({ map = null } = {}) {
  usePrintPage();
  const state = scenario.value.state;
  const geoid = route.value.param;
  const county = geoid.slice(0, 5);
  // The county open here is the one the Place tab opens on next time (ui/controls.js tabLink).
  useEffect(() => {
    if (county) lastCounty.value = { state, fips: county };
  }, [state, county]);
  // The shell's "Find a county" (top of the left panel, as on every screen) is the search here
  // too; this screen's own list search shows only when it is not there (the district layer
  // swaps it for "Find my district", or a shell without it).
  const shellFind = useContext(FindSlot);
  const ownSearch = !shellFind || districtView.value.on;
  const list = useJson(`counties/${state}`, () => api.places(state, { level: "county", limit: 500 }));
  const prof = useJson(geoid ? `profile/${state}/${geoid}` : "", () => api.profile(state, geoid));
  const profile = prof.data;
  // The state context (background facts, ui/context-card.js): behind one button, at the end of
  // "More detail" on a place's profile.
  const [ctxOpen, setCtxOpen] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const names = Object.fromEntries((list.data?.places || []).map((p) => [p.geoid, p.name]));
  const openContext = () => {
    // The state context is part of the full detail: open it ("Expand") and "More detail" first.
    setLookMore(true);
    setDetailOpen(true);
    setCtxOpen(true);
    requestAnimationFrame(() => {
      const el = document.getElementById("sec-context");
      scrollInPanel(el, { offset: 48 });
      el?.querySelector("h3")?.focus({ preventScroll: true });
    });
  };
  // The top of the profile (the county's result, its tracts, its districts) waits for its
  // replies with the profile, so nothing lands late and pushes the rest down (no load shift).
  const sc = scenario.value;
  const countyReply = useCached(county ? `county:${state}:${county}:${scenarioQuery(sc)}` : "", () => api.county(state, county, scenarioQuery(sc)));
  const lower = useDistrictReply(sc, "lower", Boolean(county));
  const upper = useDistrictReply(sc, "upper", Boolean(county));
  const settled = (r) => !r.loading || r.data || r.error;
  const topReady = !map?.loading && settled(countyReply) && settled(lower) && settled(upper);
  // "Print / save PDF" sits in the Share & export menu (the header keeps Story and the menu).
  const printItem = {
    id: "print-place",
    label: "Print / save PDF",
    hint: "This place's full profile, printed or saved as a PDF",
    run: () => {
      // The printed page is the full profile: open the full detail and "More detail", let it draw, then print.
      setLookMore(true);
      setDetailOpen(true);
      setTimeout(() => window.print(), 300);
    },
  };
  const actions = html`<${ResultActions} more=${profile ? [printItem] : []} />`;
  return html`<${Dock} side="left" mode="place" title="Controls" busy=${prof.loading}
      ownTitle=${profile ? `One place: ${profile.name}` : "One place: people, homes, permits and transit"}>
      <div class="place-tools">
        ${list.error
          ? html`<${Empty} kind=${IS_STATIC ? "not_built" : "unknown"} title="Place search is not available">${list.error}.${IS_STATIC
                ? " This site holds only the exported states."
                : html` Start the tool with <code>make app</code> and build the state's data pack.`}<//>`
          : ownSearch && html`<${PlaceSearch} places=${list.data?.places || []} current=${geoid} />`}
        ${geoid && !list.error && html`<${TractPicker} state=${state} county=${county} current=${geoid} />`}
      </div>
      ${!geoid && !list.error && html`<${Empty} kind="none_picked" title="Pick a county">${ownSearch ? "Type its name above" : "Find it by name at the top of this panel"}, or click a county on the map.<//>`}
      ${profile && html`<button type="button" class="btn btn-quiet btn-xs place-context-open" data-testid="open-context" onClick=${openContext}>
          <${Icon} name="info" size=${15} /><span>Background facts (not in the estimate)</span></button>`}
    <//>
    <${Dock} side="right" mode=${`place-${geoid}`} title="Results" icon="chart"
      sub=${profile ? `One place · ${profile.name}` : "One place · pick a county"}
      chip=${profile ? profile.name : ""} busy=${prof.loading} actions=${actions}>
      ${!geoid && html`<${Empty} kind="none_picked" title="No place picked yet">Search on the left or click a county on the map.<//>
        <${LookMore} id="place-full" what="Background facts about the state">
          <${Background} open=${ctxOpen} onToggle=${setCtxOpen}>
            <${ContextPanel} state=${state} level="state" names=${names} /><//>
        <//>`}
      ${(prof.loading || (profile && !topReady)) && html`<p class="place-hint" role="status">Loading the profile…</p>`}
      ${prof.error && html`<${Empty} kind="unknown" title="No profile for this place">${prof.error}<//>`}
      ${profile && topReady && html`<div class="look" data-view="place">
        <h3 class="look-head" data-testid="look-head">${profile.name} at a glance</h3>
        ${profile.synthetic &&
        html`<p class="place-banner">Synthetic test state: these numbers are made up for testing and are not real data.</p>`}
        <${PlaceResult} map=${map} sc=${sc} fips=${county} county=${countyReply.data} />
        <${YourDistricts} sc=${sc} fips=${county} lower=${lower.data} upper=${upper.data} />
        <${Brief} profile=${profile} />
        <${LookMore} id="place-full" what="How it ranks, charts, every fact and its source">
          <${Profile} profile=${profile} state=${state} detailOpen=${detailOpen} onDetail=${setDetailOpen}
            ctxOpen=${ctxOpen} setCtxOpen=${setCtxOpen} names=${names} />
        <//>
      </div>`}
    <//>`;
}
