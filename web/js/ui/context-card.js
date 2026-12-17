/**
 * The "State context" panel on the Place screen: background facts one click from the decision.
 *
 *   no place picked   the state's own values, each beside its place among the states, and
 *                     "Counties side by side" (every county's key values, colour by fifth)
 *   a county          the county's values beside the state's, with its place among the
 *                     state's counties
 *   a tract           the tract's values beside its county's (local app only: the static
 *                     site keeps tracts out, and says so)
 *
 * Under the groups: Patterns (ui/patterns.js), the pre-declared pairs of county measures.
 *
 * Grouped by tabs: Migration, Jobs at large firms, Housing costs, Buyers, Growth rank, Sun and
 * shade. Sun and shade has its own view (SunView): the sunny-yard share on the four days in
 * season order, each with its middle value, its label tag ("assumed") and range, a gap's own
 * reason ("covers N% of the place") with the rule that leaves it out, the borrowed yard
 * correction when the server sends one, the tiles measured of those planned, the yardstick
 * and the limits, then the sun height and shadow table (SunGeometry); with no records it prints
 * "Not in this build". A county's Migration tab ends with its top five moves in and out
 * (FlowsView, tax filers, local app only; the static site says "In the local app"). Each value carries its label ("a floor", "a stand-in"), a short caveat
 * beside it ("not a cap rate", "tax filers"), and an (i) button that opens its period, formula,
 * denominator, caveat, source, licence and download address.
 *
 * Nothing here computes a number. Every printed value, range and note comes from the server
 * (src/visionhousing/context/panel.py, through GET /states/ST/context or the static
 * ST/context.json); the browser only picks fields and fills the server's own sentence
 * templates with the server's own ranks. A withheld or missing value is printed as such
 * through one component, ContextGap, and is grey, never "last". The panel is context: it is
 * never shown on the State, Reform or Compare screens and never read by the estimate.
 *
 * `StateBasics` is the one small exception, on the State screen's results: six of the state's
 * own values (homes, costs, people) as label and value rows, each with its rank among the
 * states and a dot for where the state sits, under the server's own badge ("not used in the
 * estimate"). Same reply, same texts, same gap component; it adds no number.
 */
import { api, LocalOnlyError } from "../lib/api.js";
import { html, useEffect, useId, useRef, useState } from "../lib/html.js";
import { showCounty } from "../state/store.js";
import { Gap } from "./gap.js";
import { Icon } from "./icons.js";
import { PatternsView } from "./patterns.js";
import "../../css/context-card.css";

const replies = new Map();

/** Load one context reply (cached per state and county). */
function loadContext(state, county) {
  const key = `${state}/${county || ""}`;
  if (!replies.has(key)) {
    const ask = api.context(state, { county }).catch((err) => {
      replies.delete(key);
      throw err;
    });
    replies.set(key, ask);
  }
  return replies.get(key);
}

function useContext(state, county, on) {
  const [st, setSt] = useState({ data: null, error: "", local: false, loading: on });
  useEffect(() => {
    if (!on) return undefined;
    let live = true;
    setSt({ data: null, error: "", local: false, loading: true });
    loadContext(state, county)
      .then((data) => live && setSt({ data, error: "", local: false, loading: false }))
      .catch((err) => live && setSt({
        data: null,
        error: String(err.message || err),
        local: err instanceof LocalOnlyError,
        loading: false,
      }));
    return () => {
      live = false;
    };
  }, [state, county, on]);
  return st;
}

/**
 * The one mark and word for "no number here": not built, in the local app, withheld by the
 * publisher, no data, or not published at this level. It is the app-wide `Gap` (ui/gap.js):
 * withheld and no data are "Unknown" (hatched grey; never a zero), not published at this
 * level is "Not applicable", not built and local-app-only are "Not in this build".
 */
export function ContextGap({ kind = "missing", children }) {
  // The app-wide gap component (ui/gap.js); `kind` keeps the panel's own name in data-kind.
  return html`<${Gap} kind=${kind} testid="ctx-gap" className="ctx-gap">${children}<//>`;
}

/** Fill a server sentence template ("rank {rank} of {of} ...") with the server's own values. */
function fill(template, values) {
  return String(template || "").replace(/\{(\w+)\}/g, (m, k) => (k in values ? String(values[k]) : m));
}

/** One place's entry in a column-by-column value block, or null. */
function entry(cols, geoid) {
  if (!cols) return null;
  const i = geoid == null ? 0 : cols.geoid.indexOf(geoid);
  if (i < 0) return null;
  const at = (k) => (Array.isArray(cols[k]) ? cols[k][i] : undefined);
  return {
    text: at("text"),
    range: at("range_text") || "",
    note: at("note_text") || "",
    state: at("value_state"),
    label: at("label") || "",
    bin: at("bin"),
    rank: at("rank"),
    of: cols.of,
    period: at("period"),
    sources: at("source_ids") || [],
    usRank: at("us_rank"),
    usOf: cols.us_of,
    usBin: at("us_bin"),
  };
}

const HAS_VALUE = new Set(["observed", "true_zero", "imputed"]);
const gapKind = (state) => (state === "suppressed" ? "withheld" : "missing");

function Swatch({ bin }) {
  return html`<span class="ctx-swatch" data-bin=${bin == null ? "none" : String(bin)} aria-hidden="true"></span>`;
}

function Value({ e, words, tags }) {
  if (!e) return html`<${ContextGap} kind="missing">${words.empty_value}<//>`;
  if (!HAS_VALUE.has(e.state)) return html`<${ContextGap} kind=${gapKind(e.state)}>${e.text}<//>`;
  return html`<span class="ctx-value" data-testid="ctx-value">${e.text}</span>
    ${e.label && tags[e.label] && html`<span class="ctx-tag" data-label=${e.label}>${tags[e.label]}</span>`}
    ${e.range && html`<span class="ctx-sub">${e.range}</span>`}
    ${e.note && html`<span class="ctx-sub ctx-note">${e.note}</span>`}`;
}

function Position({ e, level, panel, isRank }) {
  const w = panel;
  if (!e || !HAS_VALUE.has(e.state)) return html`<span class="ctx-pos"><${Swatch} bin=${null} />${w.no_rank}</span>`;
  if (level === "state") {
    if (e.usRank == null || e.usBin == null) return html`<span class="ctx-pos"><${Swatch} bin=${null} />${w.no_rank}</span>`;
    return html`<span class="ctx-pos"><${Swatch} bin=${e.usBin} />${fill(w.rank_words.state, { rank: e.usRank, of: e.usOf, bin: w.bin_words[e.usBin] })}</span>`;
  }
  if (e.bin == null) return html`<span class="ctx-pos"><${Swatch} bin=${null} />${w.no_rank}</span>`;
  // A value that is itself a rank (growth rank) prints only its fifth; its colour comes from its composite.
  const text = isRank
    ? w.bin_words[e.bin]
    : fill(w.rank_words[level] || w.rank_words.county, { rank: e.rank, of: e.of, bin: w.bin_words[e.bin] });
  return html`<span class="ctx-pos"><${Swatch} bin=${e.bin} />${text}</span>`;
}

function Details({ def, e, panel, id }) {
  const w = panel.words;
  const basis = def.basis === "modeled" ? w.basis_modeled : w.basis_observed;
  return html`<div class="ctx-details" id=${id} data-testid="ctx-details">
    ${def.what && html`<p>${def.what}</p>`}
    <dl class="ctx-dl">
      <dt>${w.period}</dt><dd>${(e && e.period) || def.period}</dd>
      <dt>${w.how}</dt><dd>${def.formula} (${basis})</dd>
      ${def.denominator && html`<dt>${w.denominator}</dt><dd>${def.denominator}</dd>`}
      ${def.caveat && html`<dt>${w.caveat}</dt><dd data-caveat="">${def.caveat}</dd>`}
      <dt>${w.source}</dt>
      <dd><ul class="ctx-sources">
        ${(def.sources || []).map((s) => {
          const link = panel.sources[s.id] || {};
          return html`<li>${s.name} (${s.publisher})${link.vintage ? `, ${link.vintage}` : ""}. ${w.licence}: ${s.licence}.
            ${link.url && html` <a href=${link.url} rel="noopener noreferrer" target="_blank">${w.file}</a>`}
            ${link.terms_url && html` <a href=${link.terms_url} rel="noopener noreferrer" target="_blank">${w.terms}</a>`}
            <code>${s.id}</code></li>`;
        })}
      </ul></dd>
    </dl>
  </div>`;
}

/** One measure: its value here, the comparison, where it sits, and its (i) details. */
function Row({ id, reply, level, geoid, county, cols }) {
  const [open, setOpen] = useState(false);
  const did = useId();
  const panel = reply.panel;
  const w = panel.words;
  const def = reply.indicators.find((d) => d.id === id);
  const v = reply.values;
  const mine = level === "state" ? entry(v.state?.[id], null) : entry(v[level]?.[id], geoid);
  const published = level === "state" ? Boolean(v.state?.[id]) : Boolean(v[level]?.[id]);
  const other = level === "county" ? entry(v.state?.[id], null) : level === "tract" ? entry(v.county?.[id], county) : null;
  const short = panel.short_caveats?.[id]?.caveat;
  const isRank = (panel.value_is_rank || []).includes(id);
  return html`<tr role="row" data-indicator=${id}>
      <th scope="row" role="rowheader" class="ctx-measure">
        <span class="ctx-title">${def.title}</span>
        ${short && html`<span class="ctx-short" data-caveat="">${short}</span>`}
        <button type="button" class="ctx-info" aria-expanded=${open ? "true" : "false"} aria-controls=${did}
          aria-label=${`${w.details}: ${def.title}`} title=${w.details} onClick=${() => setOpen(!open)}>
          <${Icon} name="info" size=${15} />
        </button>
      </th>
      <td role="cell" data-th=${w.value_column} class="ctx-cell">
        ${published ? html`<${Value} e=${mine} words=${w} tags=${panel.label_tags} />`
          : html`<${ContextGap} kind="no_level">${w.no_level}<//>`}
      </td>
      ${cols.compare && html`<td role="cell" data-th=${cols.compare} class="ctx-cell">
        ${other ? html`<${Value} e=${other} words=${w} tags=${panel.label_tags} />` : html`<${ContextGap} kind="no_level">${w.no_compare}<//>`}
      </td>`}
      <td role="cell" data-th=${w.position} class="ctx-cell">
        ${published ? html`<${Position} e=${mine} level=${level} panel=${panel} isRank=${isRank} />` : ""}
      </td>
    </tr>
    ${open && html`<tr role="row" class="ctx-details-row"><td role="cell" colspan=${cols.compare ? 4 : 3}>
      <${Details} def=${def} e=${mine} panel=${panel} id=${did} />
    </td></tr>`}`;
}

function shownAt(reply, level, ids) {
  const v = reply.values;
  if (level === "state") return ids.filter((id) => v.state?.[id]);
  if (level === "tract") return ids.filter((id) => v.tract?.[id] || v.county?.[id]);
  return ids.filter((id) => v.county?.[id] || v.state?.[id]);
}

function GroupTable({ ids, reply, level, geoid, county, caption }) {
  const w = reply.panel.words;
  const compare = level === "county" ? w.state_column : level === "tract" ? w.county_column : "";
  return html`<div class="ctx-table-wrap"><table class="ctx-table" role="table" aria-label=${caption}
      data-level=${level} data-cols=${compare ? "3" : "2"}>
    <caption class="visually-hidden">${caption}</caption>
    <thead role="rowgroup"><tr role="row">
      <th scope="col" role="columnheader">${w.measure}</th><th scope="col" role="columnheader">${w.value_column}</th>
      ${compare && html`<th scope="col" role="columnheader">${compare}</th>`}
      <th scope="col" role="columnheader">${w.position}</th>
    </tr></thead>
    <tbody role="rowgroup">
      ${ids.map((id) => html`<${Row} key=${id} id=${id} reply=${reply} level=${level} geoid=${geoid}
        county=${county} cols=${{ compare }} />`)}
    </tbody>
  </table></div>`;
}

/** One cell of the sun geometry table: the middle latitude's value and its south-north range. */
function GeoCell({ c }) {
  if (!c || !c[0]) return html`<${ContextGap} kind="missing">—<//>`;
  return html`<span class="ctx-value">${c[0]}</span>${c[1] && html`<span class="ctx-sub">${c[1]}</span>`}`;
}

/** The sun height and shadow table (the server's trimmed copy; every text is the server's). */
function SunGeometry({ g }) {
  if (!g || g.status !== "ok") {
    return html`<p><${ContextGap} kind="not_built">${g?.message || ""}<//></p>`;
  }
  return html`<section class="ctx-sun-geometry" data-testid="ctx-sun-geometry" aria-labelledby="ctx-sun-geo-title">
    <h4 id="ctx-sun-geo-title">${g.title}</h4>
    <p class="ctx-sub" data-testid="ctx-sun-where">${g.where} ${g.time}.</p>
    <p class="ctx-sub">${g.buildings.join(" · ")}</p>
    <h5>${g.noon_title}</h5>
    <div class="ctx-scroll" tabindex="0" role="region" aria-label=${g.noon_title}>
      <table class="ctx-table ctx-wide ctx-geo" data-testid="ctx-sun-noon">
        <caption class="visually-hidden">${g.noon_title}</caption>
        <thead><tr>${g.noon_heads.map((h) => html`<th scope="col">${h}</th>`)}</tr></thead>
        <tbody>${g.noon.map((row) => html`<tr>
          <th scope="row">${row[0]}</th>
          ${row.slice(1).map((c, i) => html`<td data-th=${g.noon_heads[i + 1]}><${GeoCell} c=${c} /></td>`)}
        </tr>`)}</tbody>
      </table>
    </div>
    <h5>${g.lost_title}</h5>
    <p class="ctx-sub">${g.lost_note}</p>
    <div class="ctx-scroll" tabindex="0" role="region" aria-label=${g.lost_title}>
      <table class="ctx-table ctx-wide ctx-geo" data-testid="ctx-sun-lost">
        <caption class="visually-hidden">${g.lost_title}</caption>
        <thead><tr>${g.lost_heads.map((h) => html`<th scope="col">${h}</th>`)}</tr></thead>
        <tbody>${g.lost.map((row) => html`<tr>
          <th scope="row">${row[0]}</th><td data-th=${g.lost_heads[1]}>${row[1]}</td>
          ${row[2].map((c, i) => html`<td data-th=${g.lost_heads[i + 2]}><${GeoCell} c=${c} /></td>`)}
        </tr>`)}</tbody>
      </table>
    </div>
    <p class="ctx-sub" data-caveat="">${g.caveat}</p>
  </section>`;
}

/**
 * Sun and shade: "Homes with a sunny yard, by season" (four rows in season order, each with
 * its middle value and range from the server), how the shares were made and from how many
 * tiles, the yardstick, the limits largest first, then the sun height and shadow table.
 */
function SunView({ reply, level, geoid, county }) {
  const sun = reply.sun || {};
  const w = reply.panel.words;
  const v = reply.values;
  const pick = (id) => {
    if (level === "state") return v.state?.[id] ? entry(v.state[id], null) : null;
    if (level === "tract" && v.tract?.[id]) return entry(v.tract[id], geoid);
    const g = level === "tract" ? county : geoid;
    return v.county?.[id] ? entry(v.county[id], g) : null;
  };
  if (sun.status !== "ok") {
    return html`<div class="ctx-sun" data-testid="ctx-sun">
      <h4>${sun.title}</h4>
      <p data-testid="ctx-sun-gap"><${ContextGap} kind="not_built">${sun.message}<//></p>
      <${SunGeometry} g=${sun.geometry} />
    </div>`;
  }
  const sw = sun.words;
  const tags = reply.panel.label_tags || {};
  // A day with no value but a note ("covers N% of the place"): the rule that leaves it out.
  const thin = sun.thin_rule && sun.days.some((d) => {
    const e = pick(d.id);
    return e && !HAS_VALUE.has(e.state) && e.note;
  });
  return html`<div class="ctx-sun" data-testid="ctx-sun">
    <h4>${sun.title}</h4>
    <div class="ctx-table-wrap"><table class="ctx-table ctx-sun-days" data-testid="ctx-sun-days" aria-label=${sun.title} data-cols="2">
      <caption class="visually-hidden">${sun.title}</caption>
      <thead><tr><th scope="col">${sw.day}</th>
        <th scope="col">${sw.middle_value}</th><th scope="col">${sw.range}</th></tr></thead>
      <tbody>${sun.days.map((d) => {
        const e = pick(d.id);
        const has = e && HAS_VALUE.has(e.state);
        return html`<tr data-indicator=${d.id} data-day=${d.day}>
          <th scope="row"><span class="ctx-title">${d.label}</span> <span class="ctx-sub" data-testid="ctx-sun-test">${d.test}</span></th>
          <td data-th=${sw.middle_value} data-testid="ctx-sun-value">${has
            ? html`<span class="ctx-value">${e.text}</span>
              ${e.label && tags[e.label] && html` <span class="ctx-tag" data-label=${e.label} data-testid="ctx-sun-tag">${tags[e.label]}</span>`}`
            : html`<${ContextGap} kind=${e ? gapKind(e.state) : "no_level"}>${e ? e.text : w.no_level}<//>`}</td>
          <td data-th=${sw.range} data-testid="ctx-sun-range">${has && e.range ? html`<span class="ctx-sub">${e.range}</span>` : ""}
            ${e && e.note ? html`<span class="ctx-sub ctx-note" data-testid="ctx-sun-note">${e.note}</span>` : ""}</td>
        </tr>`;
      })}</tbody>
    </table></div>
    ${thin && html`<p class="ctx-sub ctx-note" data-testid="ctx-sun-thin">${sun.thin_rule}</p>`}
    ${sun.correction && html`<p class="ctx-sub ctx-note" data-caveat="" data-testid="ctx-sun-correction">${sun.correction}</p>`}
    <p class="ctx-sub" data-testid="ctx-sun-basis">${sun.basis}</p>
    <p class="ctx-sub" data-testid="ctx-sun-yardstick">${sun.yardstick}</p>
    ${sun.limits.length > 0 && html`<details class="ctx-more" data-testid="ctx-sun-limits">
      <summary>${sun.limits_title}</summary>
      <ol>${sun.limits.map((t) => html`<li data-caveat="" data-shown=${t === sun.correction ? "above" : undefined}>${t}</li>`)}</ol>
    </details>`}
    <${SunGeometry} g=${sun.geometry} />
  </div>`;
}

/** The five largest moves into and out of a county (local app only; the server's texts). */
function FlowsView({ state, county, words }) {
  const [st, setSt] = useState({ data: null, local: false, error: "" });
  useEffect(() => {
    let live = true;
    setSt({ data: null, local: false, error: "" });
    api.contextFlows(state, county)
      .then((data) => live && setSt({ data, local: false, error: "" }))
      .catch((err) => live && setSt({ data: null, local: err instanceof LocalOnlyError, error: String(err.message || err) }));
    return () => {
      live = false;
    };
  }, [state, county]);
  const d = st.data;
  const list = (rows, title, key) => html`<div class="ctx-flow-list" data-list=${key}>
    <h5>${title}</h5>
    ${rows.length ? html`<ol>${rows.map((r) => html`<li data-geoid=${r.geoid}><span>${r.name}</span> <span class="ctx-value">${r.text}</span></li>`)}</ol>`
      : html`<p><${ContextGap} kind="missing">${d.none}<//></p>`}
  </div>`;
  return html`<section class="ctx-flows" data-testid="ctx-flows" aria-labelledby="ctx-flows-title">
    <h4 id="ctx-flows-title">${words.title}</h4>
    ${st.local && html`<p><${ContextGap} kind="local_only">${words.local_only}<//></p>`}
    ${st.error && !st.local && html`<p><${ContextGap} kind="missing">${st.error}<//></p>`}
    ${d && d.status !== "ok" && html`<p><${ContextGap} kind="not_built">${d.message}<//></p>`}
    ${d && d.status === "ok" && html`<p class="ctx-sub">${d.period}. <span data-caveat="">${d.caveat}</span></p>
      <div class="ctx-flow-cols">${list(d.in, d.into, "in")}${list(d.out, d.out_of, "out")}</div>`}
  </section>`;
}

function Group({ group, reply, level, geoid, county, where }) {
  const w = reply.panel.words;
  const main = shownAt(reply, level, group.indicators);
  const more = shownAt(reply, level, group.more || []);
  const built = group.indicators.length + (group.more || []).length > 0;
  if (group.id === "sun") {
    const days = new Set((reply.sun?.days || []).map((d) => d.id));
    const rest = more.concat(main.filter((id) => !days.has(id)));
    return html`<div class="ctx-group" data-group=${group.id}>
      ${group.caveat && html`<p class="ctx-caveat" data-caveat="">${group.caveat}</p>`}
      <${SunView} reply=${reply} level=${level} geoid=${geoid} county=${county} />
      ${rest.length > 0 && html`<details class="ctx-more">
        <summary>${w.more} (${rest.length})</summary>
        <${GroupTable} ids=${rest} reply=${reply} level=${level} geoid=${geoid} county=${county}
          caption=${`${group.title}, more: ${where}`} />
      </details>`}
    </div>`;
  }
  const flowsAt = group.id === "migration" && level !== "state" ? (level === "tract" ? county : geoid) : "";
  return html`<div class="ctx-group" data-group=${group.id}>
    ${group.caveat && html`<p class="ctx-caveat" data-caveat="">${group.caveat}</p>`}
    ${!built && html`<p><${ContextGap} kind="not_built">${w.empty_group}<//></p>`}
    ${built && !main.length && !more.length && html`<p><${ContextGap} kind="no_level">${w.county_only}<//></p>`}
    ${main.length > 0 && html`<${GroupTable} ids=${main} reply=${reply} level=${level} geoid=${geoid} county=${county}
      caption=${`${group.title}: ${where}`} />`}
    ${(group.missing || []).length > 0 && html`<div class="ctx-missing" data-testid="ctx-missing">
      <${ContextGap} kind="not_built">${w.not_built_list}<//>
      <ul>${group.missing.map((m) => html`<li data-indicator=${m.id}>${m.title}</li>`)}</ul>
    </div>`}
    ${more.length > 0 && html`<details class="ctx-more">
      <summary>${w.more} (${more.length})</summary>
      <${GroupTable} ids=${more} reply=${reply} level=${level} geoid=${geoid} county=${county}
        caption=${`${group.title}, more: ${where}`} />
    </details>`}
    ${(group.links || []).length > 0 && html`<ul class="ctx-links">
      ${group.links.map((l) => html`<li><a href=${l.url} rel="noopener noreferrer" target="_blank">${l.title}</a></li>`)}
    </ul>`}
    ${flowsAt && reply.panel.flows?.title && html`<${FlowsView} state=${reply.state} county=${flowsAt} words=${reply.panel.flows} />`}
  </div>`;
}

function Tabs({ groups, current, onChange, label, base }) {
  const row = useRef(null);
  const move = (e) => {
    const i = groups.findIndex((g) => g.id === current);
    const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: groups.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const next = groups[(to + groups.length) % groups.length];
    onChange(next.id);
    requestAnimationFrame(() => row.current?.querySelector(`#${base}-tab-${next.id}`)?.focus());
  };
  return html`<div class="ctx-tabs" role="tablist" aria-label=${label} ref=${row} onKeyDown=${move}>
    ${groups.map((g) => html`<button type="button" role="tab" class="ctx-tab" id=${`${base}-tab-${g.id}`}
      aria-selected=${g.id === current ? "true" : "false"} aria-controls=${`${base}-panel`}
      tabindex=${g.id === current ? "0" : "-1"} onClick=${() => onChange(g.id)}>${g.title}</button>`)}
  </div>`;
}

/** Every county's key values side by side (state view), in name order, colour by fifth. */
function CountyTable({ reply, names, csv }) {
  const panel = reply.panel;
  const w = panel.words;
  const ids = (panel.county_table || []).filter((id) => reply.values.county?.[id]);
  if (!ids.length) return null;
  const geoids = [...new Set(ids.flatMap((id) => reply.values.county[id].geoid))];
  const name = (g) => names?.[g] || g;
  geoids.sort((a, b) => name(a).localeCompare(name(b)));
  const def = (id) => reply.indicators.find((d) => d.id === id);
  return html`<section class="ctx-county-table" data-testid="ctx-county-table" aria-labelledby="ctx-county-title">
    <h4 id="ctx-county-title">${w.county_table}</h4>
    <p class="ctx-sub">${w.county_table_note}</p>
    ${csv && html`<p><a class="btn btn-quiet btn-xs" href=${csv} download="">
      <${Icon} name="download" size=${15} /><span>${w.csv}</span></a></p>`}
    <div class="ctx-scroll" tabindex="0" role="region" aria-label=${w.county_table}>
      <table class="ctx-table ctx-wide">
        <caption class="visually-hidden">${w.county_table}</caption>
        <thead><tr><th scope="col">${w.county_column}</th>
          ${ids.map((id) => html`<th scope="col">${def(id).title}
            ${panel.short_caveats?.[id] && html`<span class="ctx-short" data-caveat="">${panel.short_caveats[id].caveat}</span>`}</th>`)}
        </tr></thead>
        <tbody>
          ${geoids.map((g) => html`<tr data-geoid=${g}>
            <th scope="row"><button type="button" class="ctx-link" onClick=${() => showCounty(g)}>${name(g)}</button></th>
            ${ids.map((id) => {
              const e = entry(reply.values.county[id], g);
              return html`<td data-th=${def(id).title} data-indicator=${id}>
                ${e && HAS_VALUE.has(e.state)
                  ? html`<${Swatch} bin=${e.bin} /><span class="ctx-value">${e.text}</span>`
                  : html`<${ContextGap} kind=${e ? gapKind(e.state) : "missing"}>${e ? e.text : w.empty_value}<//>`}
              </td>`;
            })}
          </tr>`)}
        </tbody>
      </table>
    </div>
  </section>`;
}

/**
 * The panel. `level` is "state", "county" or "tract"; `geoid` the place (county or tract);
 * `names` maps county codes to names (for the county table). With `collapsible`, the panel
 * starts closed behind one button and `open` / `onToggle` control it.
 */
export function ContextPanel({ state, level = "state", geoid = "", names = null, collapsible = false, open = true, onToggle }) {
  const county = geoid ? geoid.slice(0, 5) : "";
  const wantTract = level === "tract";
  const shown = !collapsible || open;
  const ctx = useContext(state, wantTract ? county : "", shown);
  const [tab, setTab] = useState("");
  const [csv, setCsv] = useState("");
  const base = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  useEffect(() => {
    if (level === "state" && shown) api.contextScreenCsv(state).then(setCsv).catch(() => setCsv(""));
  }, [state, level, shown]);
  const reply = ctx.data;
  const ok = reply && reply.status === "ok";
  const panel = ok ? reply.panel : null;
  // The static site has no tract values: show the county, and say so.
  const tractLocal = ok && wantTract && !reply.values.tract;
  const lvl = tractLocal ? "county" : level;
  const place = tractLocal ? county : geoid;
  const groups = panel ? panel.groups : [];
  const current = groups.find((g) => g.id === tab) || groups[0];
  const title = panel?.title || "State context";
  const where = lvl === "state" ? state : place;
  return html`<section class="card place-card ctx-card" id="sec-context" aria-labelledby="ctx-title"
      data-testid="context-panel" data-level=${lvl}>
    <header class="card-head"><div>
      <h3 class="card-title" id="ctx-title" tabindex="-1">${title}</h3>
      ${ok && html`<p class="ctx-banner"><span class="ctx-badge">${reply.badge}</span> ${reply.banner}</p>`}
    </div>
    ${collapsible && html`<button type="button" class="btn btn-quiet btn-xs ctx-toggle" aria-expanded=${open ? "true" : "false"}
      aria-controls="ctx-body" onClick=${() => onToggle?.(!open)}>
      <span>${open ? (panel?.words.close_panel || "Hide") : (panel?.words.open_panel || "Open the state context")}</span></button>`}
    </header>
    ${shown && html`<div class="card-body" id="ctx-body">
      ${ctx.loading && html`<p role="status"><${ContextGap} kind="loading">Loading the state context…<//></p>`}
      ${ctx.error && html`<p><${ContextGap} kind=${ctx.local ? "local" : "missing"}>${ctx.error}<//></p>`}
      ${reply && !ok && html`<p><${ContextGap} kind="not_built">${reply.message}<//></p>`}
      ${ok && html`
        <p class="ctx-intro">${panel.intro}</p>
        ${tractLocal && html`<p><${ContextGap} kind="local">${panel.words.local_only}<//></p>`}
        ${lvl === "tract" && html`<p class="ctx-sub">${panel.words.tract_note}</p>`}
        <p class="ctx-sub">${lvl === "state" ? panel.words.us_note : panel.words.county_note}</p>
        <${Tabs} groups=${groups} current=${current?.id} onChange=${setTab} label=${title} base=${base} />
        <div role="tabpanel" id=${`${base}-panel`} aria-labelledby=${current ? `${base}-tab-${current.id}` : undefined}>
          ${current && html`<${Group} key=${`${current.id}-${lvl}-${place}`} group=${current} reply=${reply} level=${lvl}
            geoid=${place} county=${county} where=${where} />`}
        </div>
        ${lvl === "state" && html`<${CountyTable} reply=${reply} names=${names} csv=${csv} />`}`}
      ${!ctx.loading && html`<section class="ctx-patterns" data-testid="ctx-patterns" aria-labelledby="ctx-patterns-title">
        <h4 id="ctx-patterns-title">Patterns (pre-declared, descriptive)</h4>
        <${PatternsView} state=${state} />
      </section>`}
    </div>`}
  </section>`;
}

/**
 * The state's basics on the State screen's results: three pairs of the state's own values
 * (homes, costs, people), each group a box of rows (css/context-card.css). Each row: a plain
 * name on the left and the server's text on the right; under them the server's rank words and
 * a short strip with a dot for where the state sits among the states (the server's rank and
 * fifth; drawing only). A value the reply does not hold reads as a gap, never 0.
 */
const BASICS = [
  { id: "homes", title: "Homes", items: [["acs_median_home_value", "Typical home value"], ["acs_median_gross_rent", "Typical rent"]] },
  { id: "costs", title: "Costs", items: [["acs_home_value_to_family_income", "Home price, in years of income"], ["acs_rent_to_household_income", "Rent, share of income"]] },
  { id: "people", title: "People", items: [["acs_median_household_income", "Typical household income"], ["mig_domestic_rate_5y", "Moving in from other states, net"]] },
];

function BasicTile({ id, name, reply }) {
  const def = reply.indicators.find((d) => d.id === id);
  const e = entry(reply.values.state?.[id], null);
  const panel = reply.panel;
  const has = e && HAS_VALUE.has(e.state);
  const ranked = has && e.usRank != null && e.usOf > 1;
  // Rank 1 is the highest value: the dot sits at the right for 1, at the left for the last.
  const at = ranked ? 1 - (e.usRank - 1) / (e.usOf - 1) : null;
  const rank = ranked && e.usBin != null ? fill(panel.rank_words.state, { rank: e.usRank, of: e.usOf, bin: panel.bin_words[e.usBin] }) : "";
  const tip = [def?.what, e?.period && `${e.period}`].filter(Boolean).join(" ");
  return html`<li class="sb-tile" data-indicator=${id} title=${tip || undefined}>
    <span class="sb-name">${name}</span>
    ${has
      ? html`<span class="sb-value" data-testid="sb-value">${e.text}</span>`
      : html`<span class="sb-value is-gap"><${ContextGap} kind=${e ? gapKind(e.state) : "missing"}>${e?.text || panel.words.empty_value}<//></span>`}
    ${ranked
      ? html`<span class="sb-strip" aria-hidden="true"><span class="sb-dot" data-bin=${e.usBin ?? "none"} style=${`--x: ${(100 * at).toFixed(2)}%`}></span></span>
        <span class="sb-rank">${rank}</span>`
      : html`<span class="sb-strip is-empty" aria-hidden="true"></span><span class="sb-rank">${panel.no_rank}</span>`}
  </li>`;
}

export function StateBasics({ state, name = "" }) {
  const st = useContext(state, "", true);
  const reply = st.data;
  // While the reply is on its way the tiles keep their places (no layout shift when it lands).
  const tiles = (g) =>
    g.items.map(([id, label]) =>
      reply
        ? html`<${BasicTile} key=${id} id=${id} name=${label} reply=${reply} />`
        : html`<li class="sb-tile is-wait" key=${id} aria-hidden="true"><span class="sb-name">${label}</span>
            <span class="sb-skel"></span><span class="sb-strip is-empty"></span><span class="sb-rank"> </span></li>`,
    );
  if (!st.loading && !reply) {
    return html`<section class="pv-card sb" data-testid="state-basics">
      <p class="pv-label">About ${name || state}</p>
      <p class="sb-none"><${ContextGap} kind=${st.local ? "not_built" : "missing"}>${st.local ? "the state's background facts are not in this build" : "no background facts for this state"}<//></p>
    </section>`;
  }
  return html`<section class="pv-card sb" data-testid="state-basics" aria-busy=${st.loading ? "true" : "false"}>
    <p class="pv-label">About ${name || state} <span class="sb-not">(not in the estimate)</span></p>
    ${BASICS.map((g) => html`<div class="sb-group" key=${g.id} data-group=${g.id}>
      <p class="sb-group-title">${g.title}</p>
      <ul class="sb-grid">${tiles(g)}</ul>
    </div>`)}
  </section>`;
}
