/**
 * The question box's resolver: answers a plain question from the records of the current run.
 *
 * This is the browser twin of src/visionhousing/api/answers.py, function for function, so the
 * same question over the same records gives the same answer (the gold questions in
 * tests/test_answers.py check it). No language model is involved:
 *
 *   1. match  the question is lower-cased and stripped of punctuation; state and reform words
 *             are picked out; each intent in the table (web/js/content/answers.json, written
 *             from assumptions/answers.yaml) scores one point per word it finds; the highest
 *             score wins, the table's order breaks a tie, no point means "unsupported";
 *   2. read   the intent asks a fixed reader for fixed records (the run's explanation numbers,
 *             validation, permit history, law rows, dial targets, ranking-stability pairs and
 *             cases, the Assumption Ledger, report card); anything the build does not hold
 *             raises `UnavailableError` and the answer says so. Field names of the permit-scope,
 *             cost and ranking records are read only in the record adapter below;
 *   3. fill   a template is filled with text copied from those records (shown values, names,
 *             units, period, dates, sources). Nothing is computed here.
 *
 * The module imports only lib/budget.js (itself import-free), so a test can run it in Node. The reader is handed in: the
 * question box (ui/ask.js) builds one over lib/api.js, which reads the live back end or the
 * static site's files. The question itself never leaves the page.
 */

import { cellKey, gridLookup, targetKey } from "./budget.js";

export const BENCHMARKS = ["adu", "missing_middle", "tod", "parking", "fees"];
export const MAX_QUESTION = 500;

/** The build does not hold the records a question needs. */
export class UnavailableError extends Error {
  constructor(what = "") {
    super(what);
    this.name = "UnavailableError";
  }
}

/* ------------------------------------------------------------------ small helpers */

const isObj = (v) => Boolean(v) && typeof v === "object" && !Array.isArray(v);
const obj = (v) => (isObj(v) ? v : {});
const lst = (v) => (Array.isArray(v) ? v : []);
const str = (v) => (typeof v === "string" ? v : "");
const val = (v) => (v === undefined ? null : v);
const size = (v) => Object.keys(obj(v)).length;
const has0 = (o, k) => Object.prototype.hasOwnProperty.call(obj(o), k);

/** Lower case, apostrophes dropped, digit commas joined, other punctuation to spaces. */
export function normalise(text) {
  let t = String(text ?? "").toLowerCase().replaceAll("’", "").replaceAll("'", "");
  t = t.replace(/(\d),(?=\d)/g, "$1");
  t = t.replace(/[^a-z0-9$%]+/g, " ").trim();
  return ` ${t} `;
}

export function has(norm, word) {
  const w = normalise(word).trim();
  return Boolean(w) && norm.includes(` ${w} `);
}

function drop(norm, word) {
  const w = normalise(word).trim();
  while (w && norm.includes(` ${w} `)) norm = norm.split(` ${w} `).join(" ");
  return norm;
}

/** Put each `{name}` of `template` from `values` (a missing name becomes empty). */
export function fill(template, values) {
  return template.replace(/\{(\w+)\}/g, (_m, k) => {
    const v = values[k];
    return v === undefined || v === null ? "" : String(v);
  });
}

export const PRESETS = ["low", "central", "high"];

/** The scenario's housing-cycle preset ("central" when not given or not known). */
export function presetOf(sc) {
  const p = obj(sc).preset;
  return typeof p === "string" && PRESETS.includes(p) ? p : "central";
}

/** "baseline", one reform id, "package", "custom" (changed assumptions or another housing cycle) or a mix. */
export function runKey(reforms, overrides, pkg, preset = "central") {
  if (size(overrides) || preset !== "central") return "custom";
  if (!reforms.length) return "baseline";
  if (reforms.length === 1) return reforms[0];
  if (pkg.length && reforms.length === pkg.length && pkg.every((r) => reforms.includes(r))) return "package";
  return reforms.join("+");
}

/** The link's scenario part, as encodeScenario in state/codec.js writes it. */
export function scenarioQuery(sc) {
  const parts = ["v=1", `s=${sc.state}`];
  if (sc.reforms.length) parts.push(`r=${sc.reforms.join(",")}`);
  const keys = Object.keys(sc.overrides || {}).sort();
  if (keys.length) parts.push(`a=${keys.map((k) => `${k}~${sc.overrides[k]}`).join(",")}`);
  if (presetOf(sc) !== "central") parts.push(`preset=${presetOf(sc)}`);
  return parts.join("&");
}

/** The run's id: state, run key, the code / data / assumption hashes, seed and draws. */
export function runId(run, key) {
  const h = obj(run.hashes);
  const marks = ["code", "data", "assumptions"].map((k) => String(h[k] || "").slice(0, 12)).join(".");
  return `${run.state}/${key}/${marks}/seed-${run.seed}/draws-${run.draws}`;
}

const MONEY = /\$\s?(\d+)(?:\s+(million|m|billion))?\b|\b(\d+)\s+(million|billion)\b/;
const SCALE = { million: 1e6, m: 1e6, billion: 1e9 };

/** A budget named in the question (`$20 million`, `$5000000`) and the rest of it. */
export function moneyIn(norm) {
  const m = MONEY.exec(norm);
  if (!m) return [null, norm];
  const digits = m[1] || m[3];
  const word = m[2] || m[4] || "";
  return [Number(digits) * (SCALE[word] ?? 1), `${norm.slice(0, m.index)} ${norm.slice(m.index + m[0].length)}`];
}

function firstNumber(norm) {
  const m = /\b(\d+)\b/.exec(norm);
  return m ? Number(m[1]) : null;
}

/** One record of `explanation.numbers` as an answer cites it (its inputs left out). */
export function numberView(run, key) {
  const rec = obj(obj(run.explanation).numbers)[key];
  if (!isObj(rec)) return null;
  const ids = lst(rec.assumptions).filter(isObj).map((a) => val(a.id));
  return {
    id: `run:${key}`,
    kind: "run",
    name: str(rec.name),
    unit: str(rec.unit),
    shown: val(rec.shown),
    p10: val(rec.p10),
    p50: val(rec.p50),
    p90: val(rec.p90),
    formula: str(rec.formula),
    source_ids: lst(rec.source_ids),
    assumption_ids: ids.length ? ids : lst(rec.assumption_ids),
  };
}

function ranged(view) {
  const shown = (view || {}).shown;
  return isObj(shown) && ["p10", "p50", "p90"].every((k) => typeof shown[k] === "string");
}

/** True when two ranged record views show the same P10, P50 and P90 text. */
function sameRange(a, b) {
  return ["p10", "p50", "p90"].every((k) => a.shown[k] === b.shown[k]);
}

function pushSources(out, run, ids) {
  const table = obj(obj((run || {}).explanation).sources);
  const seen = new Set(out.map((s) => s.id));
  for (const sid of ids) {
    if (typeof sid !== "string" || seen.has(sid)) continue;
    seen.add(sid);
    const src = obj(table[sid]);
    out.push({ id: sid, citation: str(src.citation) || sid, url: str(src.url) });
  }
}

function pushUrl(out, url, citation) {
  if (typeof url === "string" && url && out.every((s) => s.id !== url)) out.push({ id: url, citation: citation || url, url });
}

const byLength = (words) => [...words].sort((a, b) => b.length - a.length);

/* ------------------------------------------------------------------ the record adapter */
/* Every field name of the permit-scope, cost and ranking records is read here and only here
 * (twins of the same names in answers.py). When the payload's field names change, these
 * functions change; the intents below do not. */

/** A reform's permit-scope block: the headline's scope, status texts and record keys. */
export function scopeOf(run, reform) {
  const rr = obj(obj(run.reform_results)[reform]);
  const acc = obj(rr.accounting);
  const head = obj(acc.headline);
  const base = `reform_results.${reform}.accounting.records.`;
  const companions = lst(head.companions)
    .filter((c) => isObj(c) && str(c.record) && str(c.label))
    .map((c) => ({ label: str(c.label), key: `${base}${str(c.record)}` }));
  return {
    held: size(head) > 0,
    comparable_headline: head.is_comparable === true,
    // `scope` is an id since the one-scope contract; `scope_label` its words. A run saved
    // before it has the words in `scope` and no label.
    scope: str(head.scope),
    scope_label: str(head.scope_label) || str(head.scope),
    companions,
    text: str(head.text),
    status: obj(acc.status),
    added: `reform_results.${reform}.added`,
    comparable: `${base}comparable`,
    conversion: `${base}work_conversion`,
    outside: `${base}local_outside_bps`,
    net_if_completed: `${base}net_if_completed`,
  };
}

/** A reform's cost texts and the key prefix of its cost readout records. */
export function costOf(run, reform) {
  const rr = obj(obj(run.reform_results)[reform]);
  return { texts: obj(rr.readout_texts), prefix: `reform_results.${reform}.readouts.` };
}

/**
 * A reform's "not measured" mark: {title, label, reason, text}, or {} if measured
 * (not_measured_of in Python). A run saved before `reform_results.<k>.not_measured` carries the
 * same rule in `status.statewide.shown` (false); then label and text are blank.
 */
export function notMeasuredOf(run, reform) {
  const rr = obj(obj(obj(run).reform_results)[reform]);
  const mark = obj(rr.not_measured);
  const title = str(rr.title);
  if (size(mark)) return { title, label: str(mark.label), reason: str(mark.reason), text: str(mark.text) };
  const statewide = obj(obj(rr.status).statewide);
  if (statewide.shown === false) return { title, label: "", reason: str(statewide.label), text: "" };
  return {};
}

/**
 * The ranking-stability block: benchmark order and ranges, pairs, tested cases. A reform not
 * measured statewide (`comparisons.ranking.not_measured`, or `reform_results.<k>.not_measured`
 * in `run`, the five reforms' run) is taken out of the order, ranges, pairs and the cases'
 * orders, and listed under `not_measured` (reform id -> mark).
 */
export function rankingOf(held, run = null) {
  const rk = obj(obj(held).ranking);
  const bench = obj(rk.benchmark);
  const marks = {};
  for (const u of lst(rk.not_measured)) {
    if (isObj(u) && str(u.reform)) {
      marks[str(u.reform)] = { title: str(u.title), label: str(u.label), reason: str(u.reason), text: str(u.text) };
    }
  }
  for (const r of Object.keys(obj(obj(run).reform_results))) {
    const mark = notMeasuredOf(run, r);
    if (size(mark) && !has0(marks, r)) marks[r] = mark;
  }
  const out = (r) => has0(marks, r);
  return {
    order: lst(bench.order).filter((r) => typeof r === "string" && !out(r)),
    ranges: Object.fromEntries(Object.entries(obj(bench.ranges)).filter(([k]) => !out(k))),
    titles: obj(rk.titles),
    not_measured: marks,
    scope: str(rk.scope),
    by_scope: obj(rk.by_scope),
    pairs: lst(rk.pairs).filter((p) => isObj(p) && !out(p.higher) && !out(p.lower)),
    cases: lst(rk.cases).filter(isObj).map((c) => ({ ...c, order: lst(c.order).filter((r) => !out(r)) })),
    inputs: lst(rk.inputs).filter(isObj),
    headline: str(rk.headline),
    rule: str(rk.rule),
    seed: val(rk.seed),
    draws: val(rk.draws),
    assumption_ids: lst(rk.assumption_ids),
  };
}

/** One entry of the Assumption Ledger by id (empty when the ledger has none). */
export function ledgerEntry(held, pid) {
  return lst(obj(held).parameters).find((e) => isObj(e) && e.id === pid) || {};
}

/* ------------------------------------------------------------------ the resolver */

/** Pick the state, reforms and intent out of a question (words only, no record read). */
export function parse(question, table) {
  const norm = normalise(question);
  let rest = norm;
  let state = "";
  for (const [code, entry] of Object.entries(table.states)) {
    const words = byLength(entry.words);
    if (!state && words.some((w) => has(norm, w))) state = code;
    for (const w of words) rest = drop(rest, w);
  }
  const pkg = table.package.words.some((w) => has(norm, w));
  for (const w of byLength(table.package.words)) rest = drop(rest, w);
  let reforms = [];
  for (const [rid, entry] of Object.entries(table.reforms)) {
    const words = byLength(entry.words);
    if (words.some((w) => has(norm, w))) reforms.push(rid);
    for (const w of words) rest = drop(rest, w);
  }
  if (pkg) reforms = Object.keys(table.reforms);
  let best = table.fallback;
  let score = 0;
  for (const intent of table.intents) {
    let n = (intent.words || []).filter((w) => has(rest, w)).length;
    n += (intent.patterns || []).filter((p) => new RegExp(p).test(rest)).length;
    n *= Number(intent.weight || 1);
    if (n > score) {
      best = intent.id;
      score = n;
    }
  }
  return { norm, rest, state, reforms, intent: best };
}

/**
 * Answer `question` from the records `reader` holds for the run in `context`
 * ({state, reforms, overrides, route, param, county}). Returns the same object as the Python
 * `resolve`: intent, status, title, lines, text, records, sources, run_id, period, link,
 * download, offers.
 */
export async function resolve(question, context, reader, table) {
  const t = table;
  const q = parse(String(question ?? "").slice(0, MAX_QUESTION), t);
  const ctxState = String(context.state || "TL").toUpperCase();
  const ctxReforms = lst(context.reforms).filter((r) => typeof r === "string");
  const state = q.state || ctxState;
  const reforms = q.reforms.length ? q.reforms : state === ctxState ? ctxReforms : [];
  const same = state === ctxState && JSON.stringify(reforms) === JSON.stringify(ctxReforms);
  const overrides = same ? { ...obj(context.overrides) } : {};
  const preset = same ? presetOf(context) : "central";
  const route = same ? String(context.route || "state") : "state";
  const param = same ? String(context.param || "") : "";
  const county = state === ctxState ? String(context.county || "") : "";
  const sc = { state, reforms, overrides, preset };
  const a = new Answer(t, q, sc, reader, route, param, county);
  const handlers = {
    result: () => a.result(), baseline: () => a.baseline(), drivers: () => a.drivers(), law: () => a.law(),
    coverage: () => a.coverage(), target: () => a.target(), address: () => a.address(), share: () => a.share(),
    outside: () => a.outside(), scope: () => a.scope(), completions: () => a.completions(),
    reversal: () => a.reversal(), provenance: () => a.provenance(), rank: () => a.rank(), cost: () => a.cost(),
  };
  try {
    await (handlers[q.intent] || (() => a.unsupported()))();
  } catch (err) {
    if (!(err instanceof UnavailableError)) throw err;
    a.unavailable();
  }
  return a.done();
}

class Answer {
  constructor(t, q, sc, reader, route, param, county) {
    Object.assign(this, { t, q, sc, reader, county });
    this.intent = q.intent;
    this.status = "answered";
    this.lines = [];
    this.records = [];
    this.sources = [];
    this.run = null;
    this.benchRun = {};
    this.runId = "";
    this.period = "";
    this.download = "";
    this.offers = [];
    const path = param ? `${route}/${param}` : route;
    this.link = `#/${path}?${scenarioQuery(sc)}`;
    const st = obj(t.states[sc.state]);
    this.vals = { state_name: st.name || sc.state, scenario_title: this.titleOf(sc.reforms), link: this.link };
  }

  /* ---------------------------------------------------------- shared steps */

  titleOf(reforms) {
    const names = this.t.reforms;
    const all = Object.keys(names);
    if (!reforms.length) return "The baseline";
    if (reforms.length === all.length && all.every((r) => reforms.includes(r))) return this.t.package.title;
    return reforms.map((r) => obj(names[r]).title || r).join(" + ");
  }

  say(name, values = {}) {
    this.lines.push(fill(this.t.templates[name], { ...this.vals, ...values }));
  }

  cite(view) {
    if (view && this.records.every((r) => r.id !== view.id)) {
      this.records.push(view);
      pushSources(this.sources, this.run, lst(view.source_ids));
    }
  }

  /** Cite a reform's transit status view (the run's `status_views`) as a record. */
  citeStatus(key, v) {
    this.cite({
      id: `run:status_views.${key}`, kind: "status", name: str(v.title),
      unit: "", shown: str(v.text), label: str(v.label),
      note: str(v.package_note), formula: str(v.rule),
      source_ids: lst(v.source_ids), assumption_ids: lst(v.ledger_ids),
    });
  }

  async loadRun(sc = this.sc, drivers = false) {
    const run = await this.reader.run(sc, drivers);
    this.run = run;
    this.runId = runId(run, runKey(sc.reforms, sc.overrides, BENCHMARKS, presetOf(sc)));
    this.period = str(obj(run.contract).window);
    this.vals.period = this.period;
    const name = str(obj(obj(run.explanation).stamp).state_name);
    if (name && !has0(this.t.states, this.sc.state)) this.vals.state_name = name;
    if (sc.reforms.length === 1 && !has0(this.t.reforms, sc.reforms[0])) {
      this.vals.scenario_title = str(obj(obj(run.reform_results)[sc.reforms[0]]).title) || sc.reforms[0];
    }
    return run;
  }

  async tryRun() {
    try {
      return await this.loadRun();
    } catch (err) {
      if (err instanceof UnavailableError) return null;
      throw err;
    }
  }

  async maybe(ask) {
    try {
      return await ask();
    } catch (err) {
      if (err instanceof UnavailableError) return null;
      throw err;
    }
  }

  headlineKeys() {
    const r = this.sc.reforms;
    if (r.length === 1) return [`reform_results.${r[0]}.added`, `reform_results.${r[0]}.pct_change`];
    return ["package.combined", "package.pct_change"];
  }

  /* ---------------------------------------------------------- intents */

  async result() {
    const run = await this.loadRun();
    const base = numberView(run, "baseline");
    if (!ranged(base)) throw new UnavailableError("baseline");
    const b = base.shown;
    if (!this.sc.reforms.length) {
      this.say("result_baseline_only", { b10: b.p10, b50: b.p50, b90: b.p90 });
      this.cite(base);
      return;
    }
    const [addedKey, shareKey] = this.headlineKeys();
    const added = numberView(run, addedKey);
    if (!ranged(added)) throw new UnavailableError(addedKey);
    const views = obj(run.status_views);
    const alone = this.sc.reforms.length === 1 ? obj(views[this.sc.reforms[0]]) : {};
    if (alone.shown === false) {
      // The statewide range is hidden (transit status): the status text, never a range.
      this.say("result_status", { status_text: str(alone.text) });
      this.citeStatus(this.sc.reforms[0], alone);
      return;
    }
    if (added.p10 === 0 && added.p90 === 0 && this.gapNotes(run).length) {
      await this.coverage(true);
      return;
    }
    const s = added.shown;
    this.say("result", { p10: s.p10, p50: s.p50, p90: s.p90, b10: b.p10, b90: b.p90 });
    this.cite(added);
    const share = numberView(run, shareKey);
    if (ranged(share)) {
      this.say("result_share", { s10: share.shown.p10, s90: share.shown.p90 });
      this.cite(share);
    }
    for (const r of this.sc.reforms) {
      const v = obj(views[r]);
      if (v.package_note && this.sc.reforms.length > 1) {
        this.say("result_status_note", { note: str(v.package_note) });
        this.citeStatus(r, v);
      } else if (v.shown && v.partial) {
        this.say("result_partial", { title: str(v.title), label: str(v.label) });
        this.citeStatus(r, v);
      }
    }
    this.cite(base);
  }

  async baseline() {
    const run = await this.loadRun({ ...this.sc, reforms: [] });
    this.link = `#/state?${scenarioQuery({ ...this.sc, reforms: [] })}`;
    this.vals.link = this.link;
    const base = numberView(run, "baseline");
    if (!ranged(base)) throw new UnavailableError("baseline");
    const st = this.sc.state;
    const v = obj(await this.maybe(() => this.reader.validation(st)));
    const years = obj(await this.maybe(() => this.reader.permitYears(st)));
    const view = obj(v.contest_view);
    const rule = str(view.used_name) || str(v.chosen_rule) || "see the record";
    const b = base.shown;
    this.say("baseline", { b10: b.p10, b50: b.p50, b90: b.p90, rule_name: rule });
    this.cite(base);
    const card = obj(v.baseline_card);
    if (size(card)) {
      this.say("baseline_rule", { rule_text: str(card.rule_text) });
      if (str(card.unit_fields_label)) this.say("baseline_classes", { unit_fields: card.unit_fields_label });
      this.cite({
        id: `baseline-card:${st}`, kind: "baseline-card",
        name: str(card.rule_text), unit: "units",
        shown: str(card.unit_fields_label),
        formula: str(card.formula),
        years: obj(card.historical_years),
        source_ids: lst(card.sources),
        assumption_ids: lst(card.assumption_ids),
      });
    }
    let past = lst(years.state_past).filter(isObj);
    const wanted = lst(obj(card.historical_years).level_years);
    if (wanted.length === 2) past = past.filter((p) => wanted[0] <= (p.year ?? 0) && (p.year ?? 0) <= wanted[1]);
    else past = past.slice(-5);
    if (past.length) {
      this.say("baseline_past", { past: past.map((p) => `${p.year}: ${str(p.shown)}`).join("; ") });
      this.cite({
        id: `permit-years:${st}:state_past`, kind: "permit-years",
        name: str(years.title) || "homes permitted by year",
        unit: "units", shown: past.map((p) => ({ year: val(p.year), shown: str(p.shown) })),
        formula: str(years.formula),
        source_ids: lst(years.source_ids), assumption_ids: [],
      });
    }
    const stateRange = obj(obj(v.reliability).state_range);
    if (str(stateRange.sentence)) {
      this.say("baseline_reliability", { sentence: stateRange.sentence });
      this.cite({
        id: `validation:${st}:reliability.state_range`, kind: "validation",
        name: str(stateRange.label), unit: "cases",
        shown: stateRange.sentence,
        cases: val(stateRange.cases), covered: val(stateRange.covered),
        formula: str(obj(v.reliability).source),
        source_ids: [], assumption_ids: [],
      });
    }
    const diags = obj(card.diagnostics);
    for (const did of Object.keys(diags).sort()) {
      const d = obj(diags[did]);
      this.say("baseline_offer", { label: str(d.label), id: did, status: str(d.status) });
      this.cite({
        id: `baseline-card:${did}`, kind: "diagnostic", name: str(d.label),
        unit: "units", shown: str(d.formula), formula: str(d.formula),
        use: str(d.use), source_ids: lst(d.sources),
        assumption_ids: lst(d.assumption_ids),
      });
    }
  }

  async drivers() {
    const reforms = this.sc.reforms;
    if (reforms.length !== 1) {
      this.status = "unsupported";
      this.say("drivers_package");
      return;
    }
    const run = await this.loadRun(this.sc, true);
    const d = obj(obj(obj(run.explanation).drivers)[reforms[0]]);
    const items = lst(d.items).filter(isObj).slice(0, 3);
    if (!items.length) {
      this.status = "unknown";
      this.say("drivers_none");
      return;
    }
    const lead = str(obj(d.lead).text);
    if (lead) this.say("drivers_lead", { lead });
    for (const item of items) {
      const text = obj(item.text);
      this.say("drivers_item", { text: str(text.text) });
      this.cite({
        id: `run:${str(item.ref)}`, kind: "driver",
        name: str(item.label), unit: str(item.unit),
        shown: lst(text.cites).filter(isObj).map((c) => str(c.shown)),
        parameter: str(item.parameter),
        low: val(item.low), central: val(item.central), high: val(item.high),
        total_low: val(item.total_low), total_central: val(item.total_central),
        total_high: val(item.total_high),
        formula: lead, source_ids: [], assumption_ids: [str(item.parameter)],
      });
    }
  }

  async lawRows(reform) {
    const impl = obj(await this.reader.implementation(this.sc.state, reform, this.county));
    return [impl, lst(impl.rows).filter(isObj)];
  }

  citeRow(row) {
    const legal = obj(row.legal);
    const rec = obj(legal.record);
    const view = {
      id: `law:${str(rec.record_id) || str(row.provision_id)}`,
      kind: "law", name: str(row.citation), unit: "",
      shown: str(row.line), status: str(legal.state),
      level: str(row.level), jurisdiction: str(row.jurisdiction),
      scope: str(row.scope), start: val(rec.start), end: val(rec.end),
      verified_on: val(rec.verified_on), agency: str(rec.agency),
      note: str(rec.note), formula: "",
      source_ids: [], assumption_ids: [], urls: lst(rec.sources),
    };
    this.cite(view);
    for (const url of view.urls) pushUrl(this.sources, url, view.agency || view.name);
    return view;
  }

  async law() {
    const reforms = this.sc.reforms;
    if (reforms.length !== 1) {
      this.status = "unsupported";
      this.say("law_package");
      return;
    }
    await this.tryRun();
    const [impl, rows] = await this.lawRows(reforms[0]);
    if (!rows.length) {
      this.status = "unknown";
      this.say("law_none", { none_text: str(impl.none_text) });
      this.cite({
        id: `law:${this.sc.state}:${reforms[0]}:none`, kind: "law",
        name: str(impl.source), unit: "", shown: str(impl.none_text),
        on: val(impl.on), formula: "", source_ids: [], assumption_ids: [],
      });
      return;
    }
    let pending = false;
    for (const row of rows.slice(0, 5)) {
      const view = this.citeRow(row);
      const values = {
        citation: view.name, level: view.level, line: view.shown,
        start: view.start, verified_on: view.verified_on || "not recorded",
        scope: view.scope || "not recorded",
      };
      this.say(view.start ? "law_row" : "law_row_nodate", values);
      pending = pending || Boolean(row.pending);
    }
    if (pending && str(impl.pending_note)) this.say("law_pending", { pending_note: impl.pending_note });
  }

  /** Reform notes that say a result is a data gap: [reform, note index, note]. */
  gapNotes(run) {
    const words = this.t.coverage_note_words.map((w) => w.toLowerCase());
    const out = [];
    for (const r of this.sc.reforms) {
      const notes = lst(obj(obj(obj(run || {}).reform_results)[r]).notes);
      notes.forEach((note, i) => {
        if (typeof note === "string" && words.some((w) => note.toLowerCase().includes(w))) out.push([r, i, note]);
      });
    }
    return out;
  }

  async coverage(zero = false) {
    this.intent = "coverage";
    this.status = "unknown";
    const run = zero ? this.run : await this.tryRun();
    if (zero) this.say("coverage_zero");
    for (const r of this.sc.reforms) {
      const v = obj(obj(obj(run).status_views)[r]);
      if (v.shown === false) {
        this.say("coverage_status", { status_text: str(v.text) });
        this.citeStatus(r, v);
      }
    }
    for (const [rid, i, note] of this.gapNotes(run)) {
      this.say("coverage_note", { note });
      this.cite({
        id: `run:reform_results.${rid}.notes.${i}`, kind: "note",
        name: this.titleOf([rid]), unit: "", shown: note, formula: "",
        source_ids: [], assumption_ids: [],
      });
    }
    const card = obj(await this.maybe(() => this.reader.reportCard(this.sc.state)));
    const want = this.sc.reforms.length ? this.sc.reforms : ["baseline"];
    const bad = [...this.t.not_observed];
    const gaps = lst(card.inputs).filter(
      (i) => isObj(i) && bad.includes(i.value_state) && [...want, "all reforms"].some((r) => lst(i.reforms).includes(r)),
    );
    if (!gaps.length) {
      if (size(card)) this.say("coverage_none");
      return;
    }
    const first = gaps.find((g) => g.value_state === "missing") || gaps[0];
    const ordered = [first, ...gaps.filter((g) => g !== first)].slice(0, 3);
    ordered.forEach((g, n) => {
      let limit = lst(g.limits).find((x) => typeof x === "string") || "";
      limit = limit.replace(/\.+$/, "");
      const values = { label: str(g.label), value_state: str(g.value_state), limit };
      this.say(n === 0 ? "coverage_next" : "coverage_gap", values);
      this.cite({
        id: `report-card:${this.sc.state}:${str(g.id)}`, kind: "report-card",
        name: str(g.label), unit: "", shown: limit,
        status: str(g.status), value_state: str(g.value_state),
        coverage: val(g.coverage), limits: lst(g.limits), formula: "",
        source_ids: lst(g.sources), assumption_ids: [],
      });
    });
  }

  async target() {
    const reforms = this.sc.reforms;
    const budget = this.t.budget_words.some((w) => has(this.q.norm, w));
    const onlyAdu = reforms.length === 0 || (reforms.length === 1 && reforms[0] === "adu");
    if (budget && onlyAdu && (await this.budgetTarget())) return;
    if (reforms.length !== 1) {
      this.status = "unsupported";
      this.say("target_package");
      return;
    }
    const run = await this.tryRun();
    const alone = obj(obj(obj(run).status_views)[reforms[0]]);
    if (alone.shown === false) {
      // No dial level has a statewide range to read (transit status): the status text.
      this.status = "unknown";
      this.say("result_status", { status_text: str(alone.text) });
      this.citeStatus(reforms[0], alone);
      return;
    }
    const dials = obj(await this.reader.dials(this.sc.state));
    const block = obj(dials.dials);
    const chosen = Object.values(obj(block.dials)).map(obj).filter((d) => d.reform === reforms[0]);
    if (!chosen.length) {
      this.status = "unknown";
      this.say("target_none");
      return;
    }
    const rows0 = lst(obj(chosen[0].targets).rows).filter(isObj);
    const targets = rows0.map((r) => str(r.homes_text)).join(", ");
    this.cite({
      id: `dials:${this.sc.state}:${str(chosen[0].key)}.targets`,
      kind: "dials", name: str(chosen[0].title), unit: "homes",
      shown: rows0.map((r) => str(r.homes_text)),
      formula: str(obj(chosen[0].targets).rule),
      seed: val(block.seed), draws: val(block.draws),
      source_ids: [], assumption_ids: lst(obj(chosen[0].targets).assumption_ids),
    });
    const want = firstNumber(this.q.rest);
    if (want === null) {
      this.status = "unknown";
      this.say("target_ask_number", { targets });
      return;
    }
    const hits = [];
    for (const d of chosen) {
      const rows = lst(obj(d.targets).rows).filter(isObj);
      const row = rows.find((r) => r.homes === want);
      if (row !== undefined) hits.push([d, row]);
    }
    if (!hits.length) {
      this.status = "out_of_range";
      this.say("target_rows_only", { targets });
      return;
    }
    let reached = false;
    for (const [d, row] of hits) {
      const p50 = obj(row.p50);
      const p10 = obj(row.p10);
      reached = reached || p50.status !== "out_of_reach";
      this.say("target_row", { dial: str(d.title), p50: str(p50.text), p10: str(p10.text) });
      this.cite({
        id: `dials:${this.sc.state}:${str(d.key)}.targets.${str(row.homes_text)}`,
        kind: "dials", name: str(d.title), unit: str(d.unit),
        shown: { homes: str(row.homes_text), p50: str(p50.text), p10: str(p10.text) },
        status: { p50: str(p50.status), p10: str(p10.status) },
        headline: str(d.headline),
        formula: str(obj(d.targets).rule),
        source_ids: [], assumption_ids: lst(obj(d.targets).assumption_ids),
      });
    }
    if (!reached) this.status = "out_of_range";
    this.say("target_head", { headline: str(hits[0][0].headline) });
    this.say("target_trials", { draws: block.draws, seed: block.seed, rule: str(obj(hits[0][0].targets).rule) });
    if (this.t.budget_words.some((w) => has(this.q.norm, w))) this.say("target_budget");
  }

  /** A target-and-budget question about ADUs, read from the budget grid (budget_target in Python). */
  async budgetTarget() {
    let held;
    try {
      held = obj(await this.reader.budgetGrid(this.sc.state));
    } catch (err) {
      if (err instanceof UnavailableError) return false;
      throw err;
    }
    const grid = obj(held.grid);
    const view = obj(held.view);
    if (!lst(grid.cells).length || !lst(view.cells).length) return false;
    if (!(this.sc.reforms.length === 1 && this.sc.reforms[0] === "adu")) {
      this.sc = { ...this.sc, reforms: ["adu"] };
      this.vals.scenario_title = this.titleOf(["adu"]);
    }
    await this.tryRun();
    const texts = Object.fromEntries(lst(view.cells).filter(isObj).map((c) => [c.key, c]));
    const opts = obj(view.options);
    const ttext = new Map(lst(opts.targets).map((o) => [Number(o.value), o.text]));
    const btext = new Map(lst(opts.budgets).map((o) => [Number(o.value), o.text]));
    const targets = [...ttext.values()].join(", ");
    this.cite({
      id: `budget-grid:${this.sc.state}`, kind: "budget-grid",
      name: str(grid.label), unit: "homes",
      shown: { targets: [...ttext.values()], budgets: [...btext.values()] },
      formula: str(view.scope), seed: val(view.seed),
      draws: val(view.draws), source_ids: [],
      assumption_ids: lst(view.assumption_ids),
    });
    const [money, rest] = moneyIn(this.q.rest);
    const want = firstNumber(rest);
    this.say("budget_head", { scope: str(view.scope) });
    if (want === null) {
      this.status = "unknown";
      this.say("budget_ask_number", { targets });
      return true;
    }
    const q = gridLookup(grid, { target: want, budget: money });
    const flags = lst(q.flags);
    const words = obj(view.flags);
    const loHi = lst(obj(q.brackets).target);
    if (flags.includes("outside_tested_range") && !lst(q.options).length && !loHi.length) {
      this.status = "out_of_range";
      this.say("budget_outside", { targets });
      return true;
    }
    if (loHi.length) {
      this.status = "out_of_range";
      this.say("budget_bracket", { lo: ttext.get(Number(loHi[0])) ?? "", hi: ttext.get(Number(loHi[1])) ?? "" });
      for (const end of loHi) this.budgetLines(grid, texts, ttext, Number(end), money);
    } else {
      this.budgetLines(grid, texts, ttext, Number(want), money);
    }
    for (const f of flags) {
      if (["budget_exceeded", "no_tested_option_meets_both", "outside_tested_range"].includes(f)) {
        this.say("budget_flag", { flag: str(words[f]) });
      }
    }
    if (money !== null && btext.has(Number(money))) this.say("budget_ceiling", { budget: btext.get(Number(money)) });
    else if (money !== null) this.say("budget_ceiling_untested", { budgets: [...btext.values()].join(", ") });
    this.say("budget_trials", { draws: view.draws_text, seed: view.seed });
    this.say("budget_uncapped", { note: str(view.uncapped_note) });
    return true;
  }

  /** The tested options on the cost / share trade-off for one tested target. */
  budgetLines(grid, texts, ttext, target, money) {
    const q = gridLookup(grid, { target, budget: money });
    const tkey = targetKey(target);
    const pareto = lst(q.pareto)
      .map((o, i) => [o, i])
      .sort((x, y) => x[0].net_public_cost_p50 - y[0].net_public_cost_p50 || x[1] - y[1])
      .map(([o]) => o);
    this.say("budget_target", { target: ttext.get(target) ?? "" });
    if (!pareto.length) {
      this.say("budget_no_pareto");
      return;
    }
    for (const o of pareto.length <= 4 ? pareto : [...pareto.slice(0, 2), ...pareto.slice(-2)]) {
      const key = cellKey(o);
      const c = obj(texts[key]);
      const t = obj(obj(c.targets)[tkey]);
      const cost = obj(obj(c.net_cost).shown);
      const added = obj(c.added);
      const shown = {
        share: str(t.share_text), se: str(t.se_text),
        net_cost: str(cost.p50), added: str(added.likely),
        appropriation: str(c.appropriation_text),
        award: str(c.award_text),
      };
      this.say(c.arm === "law_only" ? "budget_option_law" : "budget_option", { arm: str(c.arm_word), ...shown });
      this.cite({
        id: `budget-grid:${this.sc.state}:${key}:${tkey}`, kind: "budget-grid",
        name: str(c.label), unit: "homes", shown,
        formula: str(added.formula), source_ids: [],
        assumption_ids: [],
      });
    }
  }

  async address() {
    this.status = "unsupported";
    await this.tryRun();
    this.say("address");
    if (!this.county) this.say("address_pick");
    let shown = 0;
    for (const r of this.county ? this.sc.reforms : []) {
      const rows = (await this.maybe(async () => (await this.lawRows(r))[1])) || [];
      for (const row of rows) {
        const rec = obj(obj(row.legal).record);
        const urls = lst(rec.sources).filter((u) => typeof u === "string");
        if (shown >= 3 || row.level === "state" || !urls.length) continue;
        const view = this.citeRow(row);
        this.say("address_rule", { citation: view.name, agency: view.agency || view.jurisdiction, url: urls[0] });
        shown += 1;
      }
    }
    this.say("address_ask");
  }

  async share() {
    const run = await this.loadRun();
    this.say("share", { run_id: this.runId });
    const key = this.sc.reforms.length ? this.headlineKeys()[0] : "baseline";
    const view = numberView(run, key);
    if (ranged(view)) {
      const s = view.shown;
      this.say("share_record", { name: view.name, p10: s.p10, p50: s.p50, p90: s.p90 });
      this.cite(view);
    }
    this.download = (await this.reader.download(this.sc)) || "";
    if (this.download) this.say("share_download", { download: this.download });
    else this.say("share_no_download");
  }

  /* ---------------------------------------------------------- questions about the result */

  /** Say a template with a ranged record's shown P10 / P50 / P90 and cite the record. */
  rangeLine(name, view, values) {
    const s = view.shown;
    this.say(name, { ...values, p10: s.p10, p50: s.p50, p90: s.p90 });
    this.cite(view);
  }

  /** Cite a sentence the engine wrote (a status or cost text) as a record. */
  citeText(rid, name, text) {
    this.cite({ id: rid, kind: "text", name, unit: "", shown: text, formula: "", source_ids: [], assumption_ids: [] });
  }

  titleIn(r) {
    return has0(this.t.reforms, r) ? this.titleOf([r]) : this.vals.scenario_title;
  }

  async scope() {
    const run = await this.loadRun();
    const reforms = this.sc.reforms;
    if (!reforms.length) {
      const base = numberView(run, "baseline");
      if (!ranged(base)) throw new UnavailableError("baseline");
      const b = base.shown;
      this.say("scope_baseline", { b10: b.p10, b50: b.p50, b90: b.p90 });
      this.cite(base);
      return;
    }
    const same = [];
    for (const r of reforms) {
      const title = this.titleIn(r);
      const sc = scopeOf(run, r);
      const outside = numberView(run, sc.outside);
      if (!sc.held) {
        this.say("scope_none", { title });
        continue;
      }
      const noneOutside = ranged(outside) && outside.p10 === 0 && outside.p90 === 0;
      if (sc.comparable_headline && noneOutside && reforms.length > 1) {
        same.push(title);
        this.cite(outside);
        continue;
      }
      this.say("scope_head", { title, scope: sc.scope_label, text: sc.text });
      this.citeText(`run:reform_results.${r}.accounting.headline`, title, sc.text);
      const comparable = numberView(run, sc.comparable);
      if (ranged(comparable)) this.rangeLine("scope_comparable", comparable, { title });
      if (sc.comparable_headline) {
        // The other permit scopes stand beside the headline, never in it.
        for (const c of sc.companions) {
          const view = numberView(run, c.key);
          if (ranged(view)) this.rangeLine("scope_companion", view, { label: c.label });
        }
      }
      const conversion = numberView(run, sc.conversion);
      if (ranged(conversion) && !(conversion.p10 === 0 && conversion.p90 === 0)) {
        this.rangeLine(sc.comparable_headline ? "scope_conversion_beside" : "scope_conversion", conversion, {});
      }
      if (ranged(outside) && !noneOutside) {
        const status = str(sc.status.local_outside_bps);
        if (ranged(conversion) && sameRange(conversion, outside)) {
          this.say("scope_outside_same", { status });
          this.cite(outside);
        } else {
          this.rangeLine("scope_outside", outside, { status });
        }
      } else if (ranged(outside)) {
        this.say("scope_same", { titles: title });
        this.cite(outside);
      }
    }
    if (same.length) this.say("scope_same", { titles: same.join(", ") });
    if (!this.records.length) this.status = "unknown";
  }

  async completions() {
    this.status = "unknown";
    const run = await this.loadRun();
    const reforms = this.sc.reforms;
    this.say("completions_head");
    let said = false;
    for (const r of reforms) {
      const status = scopeOf(run, r).status;
      for (const key of ["observed_completions", "modelled_deliveries"]) {
        const text = str(status[key]);
        if (text && !said) {
          this.say("completions_status", { text });
          this.citeText(`run:reform_results.${r}.accounting.status.${key}`, this.titleOf([r]), text);
        }
      }
      said = said || Boolean(str(status.observed_completions));
    }
    if (!reforms.length) {
      const base = numberView(run, "baseline");
      if (!ranged(base)) throw new UnavailableError("baseline");
      const b = base.shown;
      this.say("completions_baseline", { b10: b.p10, b50: b.p50, b90: b.p90 });
      this.cite(base);
      return;
    }
    const added = numberView(run, this.headlineKeys()[0]);
    if (ranged(added)) this.rangeLine("completions_permits", added, {});
    if (reforms.length === 1) {
      const net = numberView(run, scopeOf(run, reforms[0]).net_if_completed);
      if (ranged(net)) this.rangeLine("completions_net", net, {});
    }
  }

  /** Rank and reversal answers open the Compare screen of the five reforms. */
  compareLink() {
    const sc = { ...this.sc, reforms: [...BENCHMARKS] };
    this.link = `#/compare?${scenarioQuery(sc)}`;
    this.vals.link = this.link;
  }

  /** The two reforms a comparison question is about (pick_pair in Python). */
  pickPair(rk) {
    const order = rk.order;
    const named = this.q.reforms.filter((r) => order.includes(r));
    let a;
    let b;
    if (named.length === 2) [a, b] = named;
    else if (this.sc.reforms.length === 1 && order.includes(this.sc.reforms[0]) && order.length > 1) {
      const i = order.indexOf(this.sc.reforms[0]);
      [a, b] = i === 0 ? [order[0], order[1]] : [order[i - 1], order[i]];
    } else if (order.length > 1) [a, b] = [order[0], order[1]];
    else throw new UnavailableError("ranking");
    if (order.indexOf(a) > order.indexOf(b)) [a, b] = [b, a];
    return [a, b];
  }

  findPair(rk, a, b) {
    return rk.pairs.find((p) => (p.higher === a && p.lower === b) || (p.higher === b && p.lower === a)) || {};
  }

  citePair(p) {
    this.cite({
      id: `ranking:${this.sc.state}:pairs.${str(p.higher)}.${str(p.lower)}`,
      kind: "ranking", name: str(p.text), unit: "share of draws",
      shown: str(p.share_text), share: val(p.share_draws_higher_adds_more),
      se: val(p.share_draws_higher_adds_more_se),
      ranges_overlap: val(p.ranges_overlap),
      formula: "", source_ids: [], assumption_ids: [],
    });
  }

  async rankingBlock() {
    this.compareLink();
    const held = obj(await this.reader.ranking(this.sc.state));
    // The five reforms' saved run: its "not measured" marks keep an unmeasured reform out of
    // every order and pair, also in a ranking saved before the ranking listed them.
    const run = await this.maybe(() => this.loadRun({ ...this.sc, reforms: [...BENCHMARKS] }));
    this.benchRun = obj(run);
    const rk = rankingOf(held, this.benchRun);
    if (!rk.order.length) throw new UnavailableError("ranking");
    return rk;
  }

  /** The not-measured reforms a comparison question is about (asked_not_measured in Python). */
  askedNotMeasured(rk, screen) {
    const named = this.q.reforms;
    let asked;
    if (named.length > 2) asked = [];
    else if (named.length) asked = [...named];
    else if (screen && this.sc.reforms.length === 1) asked = [...this.sc.reforms];
    else asked = [];
    return asked.filter((r) => has0(rk.not_measured, r));
  }

  /** Say that reform `r` is not measured (never ranked, never a zero) and cite it. */
  sayNotMeasured(rk, r) {
    const mark = rk.not_measured[r];
    const title = mark.title || this.rtitle(rk, r);
    const values = { title, label: mark.label || this.t.not_measured_word, reason: mark.reason };
    const text = mark.text || fill(this.t.templates.not_measured_words, values);
    this.say("not_measured", { text });
    this.cite({
      id: `ranking:${this.sc.state}:not_measured.${r}`, kind: "not_measured",
      name: title, unit: "", shown: text, label: values.label,
      reason: mark.reason, formula: "", source_ids: [], assumption_ids: [],
    });
    const view = obj(obj(this.benchRun.status_views)[r]);
    if (view.shown === false) this.citeStatus(r, view);
  }

  /** A comparison about a not-measured reform: its mark, and no pair in its place. */
  notMeasuredAnswer(rk, asked) {
    this.status = "unknown";
    for (const r of asked) this.sayNotMeasured(rk, r);
    this.say("not_measured_no_pair");
  }

  /** The pair's paired-draw share on the other ADU permit scopes (`pairs[].by_scope`). */
  sayPairScopes(rk, p) {
    for (const [scope, entry] of Object.entries(obj(p.by_scope))) {
      const e = obj(entry);
      const text = str(e.text);
      if (!text) continue;
      const label = str(obj(rk.by_scope[scope]).label) || scope;
      this.say("pair_scope", { label, text });
      this.cite({
        id: `ranking:${this.sc.state}:pairs.${str(p.higher)}.${str(p.lower)}.by_scope.${scope}`,
        kind: "ranking", name: text, unit: "share of draws", shown: text,
        scope, share: val(e.share_draws_higher_adds_more),
        se: val(e.share_draws_higher_adds_more_se),
        formula: "", source_ids: [], assumption_ids: [],
      });
    }
  }

  rtitle(rk, r) {
    return str(rk.titles[r]) || this.titleOf([r]);
  }

  async reversal() {
    const rk = await this.rankingBlock();
    const asked = this.askedNotMeasured(rk, true);
    if (asked.length) {
      this.notMeasuredAnswer(rk, asked);
      return;
    }
    let [hi, lo] = this.pickPair(rk);
    let names = { higher: this.rtitle(rk, hi), lower: this.rtitle(rk, lo) };
    const p = this.findPair(rk, hi, lo);
    if (!size(p)) {
      this.status = "unknown";
      this.say("reversal_no_pair", names);
      return;
    }
    [hi, lo] = [str(p.higher), str(p.lower)];
    names = { higher: this.rtitle(rk, hi), lower: this.rtitle(rk, lo) };
    this.say("reversal_pair", { text: str(p.text) });
    this.citePair(p);
    this.sayPairScopes(rk, p);
    const labels = Object.fromEntries(rk.inputs.map((i) => [str(i.parameter), str(i.label)]));
    let flips = 0;
    for (const c of rk.cases) {
      const order = lst(c.order).filter((r) => typeof r === "string");
      if (!order.includes(hi) || !order.includes(lo) || order.indexOf(lo) > order.indexOf(hi)) continue;
      flips += 1;
      if (flips > 4) continue;
      const p50 = obj(c.p50_text);
      const par = str(c.parameter);
      const values = {
        ...names, label: labels[par] || par, end: str(c.end),
        value: str(c.value_text), higher_p50: str(p50[hi]),
        lower_p50: str(p50[lo]),
      };
      this.say("reversal_case", values);
      this.cite({
        id: `ranking:${this.sc.state}:cases.${par}.${str(c.end)}`,
        kind: "ranking", name: labels[par] || par, unit: "units",
        shown: { value: values.value, [hi]: values.higher_p50, [lo]: values.lower_p50 },
        order, value: val(c.value), formula: rk.rule,
        source_ids: [], assumption_ids: [par],
      });
    }
    if (!flips) this.say("reversal_none", names);
    if (rk.headline) {
      this.say("reversal_tested", { headline: rk.headline });
      this.cite({
        id: `ranking:${this.sc.state}:headline`, kind: "ranking",
        name: rk.headline, unit: "cases", shown: rk.headline,
        formula: rk.rule, seed: rk.seed, draws: rk.draws,
        source_ids: [], assumption_ids: rk.assumption_ids,
      });
    }
    this.say("reversal_note");
  }

  async rank() {
    const rk = await this.rankingBlock();
    const asked = this.askedNotMeasured(rk, false);
    if (asked.length) {
      this.notMeasuredAnswer(rk, asked);
      return;
    }
    const named = this.q.reforms.filter((r) => rk.order.includes(r));
    const ranges = rk.ranges;
    const shown = Object.fromEntries(rk.order.map((r) => [r, str(obj(ranges[r]).likely)]));
    // A reform whose statewide range is hidden (transit status) is named with its status, never
    // with a range; one not measured is not in the order at all.
    const views = obj(this.benchRun.status_views);
    this.cite({
      id: `ranking:${this.sc.state}:benchmark`, kind: "ranking",
      name: "likely range of homes added by each benchmark reform, by middle estimate",
      unit: "units", shown, order: rk.order,
      formula: rk.rule, seed: rk.seed, draws: rk.draws,
      source_ids: [], assumption_ids: rk.assumption_ids,
    });
    let hi;
    let lo;
    if (named.length === 2) [hi, lo] = this.pickPair(rk);
    else {
      [hi, lo] = [rk.order[0], rk.order.length > 1 ? rk.order[1] : ""];
      this.say("rank_head", { title: this.rtitle(rk, hi), likely: shown[hi] ?? "" });
      const parts = [];
      for (const r of rk.order) {
        const v = obj(views[r]);
        if (v.shown === false) {
          parts.push(`${this.rtitle(rk, r)} (${str(v.label)})`);
          this.citeStatus(r, v);
        } else {
          parts.push(`${this.rtitle(rk, r)} ${shown[r]}`);
        }
      }
      this.say("rank_order", { order: parts.join("; ") });
      for (const r of Object.keys(rk.not_measured)) this.sayNotMeasured(rk, r);
    }
    const p = lo ? this.findPair(rk, hi, lo) : {};
    if (!size(p)) {
      this.status = "unknown";
      this.say("rank_no_pair", { higher: this.rtitle(rk, hi), lower: this.rtitle(rk, lo) });
      return;
    }
    this.say("rank_pair", { text: str(p.text) });
    this.citePair(p);
    this.sayPairScopes(rk, p);
    // "Not settled" only inside the near-tie band (the server's `near_tie`); outside it the
    // pair's own sentence already says the ranges overlap.
    if (p.near_tie === true) this.say("rank_overlap");
    this.say("rank_note");
  }

  /** The assumption a question names: its ledger id, or the label it matches best. */
  namedAssumption(entries) {
    const norm = this.q.norm;
    const stop = new Set(this.t.provenance_stop_words);
    let best = "";
    let score = 1;
    for (const [pid, e] of Object.entries(entries)) {
      if (has(norm, pid)) return pid;
      const text = `${str(obj(e).label)} ${pid.replaceAll("_", " ")}`;
      const words = new Set(normalise(text).split(" ").filter((w) => w.length >= 4));
      const n = [...words].filter((w) => !stop.has(w) && has(norm, w)).length;
      if (n > score) {
        best = pid;
        score = n;
      }
    }
    return best;
  }

  async provenance() {
    const reforms = this.sc.reforms;
    const run = await this.loadRun(this.sc, reforms.length === 1);
    const entries = obj(obj(run.explanation).assumptions);
    let pid = this.namedAssumption(entries);
    if (!pid && reforms.length === 1) {
      const d = obj(obj(obj(run.explanation).drivers)[reforms[0]]);
      const top = lst(d.items).find(isObj) || {};
      pid = str(top.parameter);
      if (has0(entries, pid)) this.say("provenance_top");
    }
    const e = has0(entries, pid) ? obj(entries[pid]) : {};
    if (!size(e)) {
      this.status = "unknown";
      const held = obj(await this.maybe(() => this.reader.ranking(this.sc.state)));
      const labels = rankingOf(held).inputs.map((i) => str(i.label)).slice(0, 4);
      if (labels.length) this.say("provenance_ask", { labels: labels.join("; ") });
      else this.say("provenance_ask_none");
      return;
    }
    const entry = ledgerEntry(obj(await this.maybe(() => this.reader.ledger(this.sc.state))), pid);
    const shown = obj(e.shown);
    const kind = str(entry.kind) || str(e.kind);
    const status = str(entry.status) || str(e.status);
    const fromLedger = lst(entry.source);
    const sources = (fromLedger.length ? fromLedger : lst(e.source_ids)).filter((x) => typeof x === "string");
    const shape = str(entry.shape) || str(e.shape);
    this.say("provenance", {
      label: str(e.label), id: pid, shape,
      low: str(shown.low),
      central: str(shown.central),
      high: str(shown.high),
    });
    const kindText = str(obj(this.t.ledger_kinds)[kind]);
    this.say("provenance_kind", { kind, status, kind_text: kindText });
    this.cite({
      id: `ledger:${pid}`, kind: "ledger", name: str(e.label),
      unit: str(e.unit), shown,
      low: val(entry.low), central: val(entry.central), high: val(entry.high),
      ledger_kind: kind, status,
      rationale: str(entry.rationale), revisit: str(entry.revisit),
      formula: "", source_ids: sources, assumption_ids: [pid],
    });
    if (sources.length) {
      const table = obj(obj(run.explanation).sources);
      const cites = sources.map((x) => str(obj(table[x]).citation) || x);
      this.say("provenance_source", { citations: cites.join("; ") });
    } else {
      this.say("provenance_no_source");
    }
    if (str(entry.rationale)) this.say("provenance_rationale", { rationale: entry.rationale });
    if (str(entry.revisit)) this.say("provenance_revisit", { revisit: entry.revisit });
  }

  async cost() {
    const reforms = this.sc.reforms;
    if (!reforms.length) {
      this.status = "unsupported";
      await this.tryRun();
      this.say("cost_baseline");
      return;
    }
    const run = await this.loadRun();
    for (const r of reforms) {
      const title = this.titleIn(r);
      const c = costOf(run, r);
      const text = str(c.texts.cost);
      if (text) {
        this.say("cost_text", { title, text });
        this.citeText(`run:reform_results.${r}.readout_texts.cost`, title, text);
      }
      let rows = 0;
      for (const [key, label] of lst(obj(this.t.cost_records)[r])) {
        const view = numberView(run, c.prefix + key);
        if (ranged(view)) {
          this.rangeLine("cost_row", view, { label });
          rows += 1;
        } else if (view && isObj(view.shown) && str(view.shown.value)) {
          this.say("cost_value", { label, value: view.shown.value });
          this.cite(view);
          rows += 1;
        }
      }
      if (rows) {
        for (const key of this.t.cost_notes) {
          const note = str(c.texts[key]);
          if (note) {
            this.say("cost_note", { text: note });
            this.citeText(`run:reform_results.${r}.readout_texts.${key}`, title, note);
          }
        }
      }
      if (!text && !rows) this.say("cost_none", { title });
    }
    if (!this.records.length) this.status = "unknown";
  }

  outside() {
    this.status = "unsupported";
    this.say("outside");
    this.offer();
  }

  unsupported() {
    this.intent = "unsupported";
    this.status = "unsupported";
    this.say("unsupported");
    this.offer();
  }

  offer() {
    const s = this.t.suggestions;
    this.offers = [...(s[this.sc.state] || s.default)];
  }

  unavailable() {
    this.status = "unavailable";
    this.lines = [];
    this.records = [];
    this.sources = [];
    this.runId = "";
    this.period = "";
    this.download = "";
    const r = this.sc.reforms;
    let reason;
    if (size(this.sc.overrides)) reason = "custom";
    else if (presetOf(this.sc) !== "central") reason = "preset";
    else reason = r.length === 1 ? "scenario" : r.length ? "combo" : "missing";
    this.say(`unavailable_${reason}`, { preset: presetOf(this.sc) });
  }

  done() {
    const title = this.t.templates.title;
    const name = this.status === "unavailable" ? "unavailable" : this.intent;
    return {
      intent: this.intent,
      status: this.status,
      state: this.sc.state,
      state_name: this.vals.state_name,
      reforms: [...this.sc.reforms],
      title: fill(title[name] || title.unsupported, this.vals),
      lines: this.lines,
      text: this.lines.join(" "),
      records: this.records,
      sources: this.sources,
      run_id: this.runId,
      period: this.period,
      link: this.link,
      download: this.download,
      offers: this.offers,
    };
  }
}
