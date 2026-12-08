/**
 * The words of the Methods page's "How sure" card (ui/how-sure.js), as plain data: no
 * component and no style here, so tests/js/how_sure.mjs runs it in Node.
 *
 * `howSureRows(reliability, file)` turns two saved replies into four rows, each
 * `{id, label, tag, lines, link}`:
 *   1. "Baseline back-test": the state's own back-test coverage, from its validation reply
 *      (`validation.reliability`, written by src/visionhousing/baseline/reliability.py):
 *      state ranges N of M overlapping past windows, about K independent; county ranges N of M
 *      (share). A state without that block says the rule file's "no count" words.
 *   2. "Richer forecasts tried": the two baseline studies (did any challenger pass; the
 *      all-county study's test cases, start years and independent periods; the rechecks).
 *   3. "Facts behind the inputs": the evidence register's counts.
 *   4. "Reform ranges": what kind of range a reform's likely range is.
 * Rows 2 to 4 read `how-sure.json` (written by scripts/gen_how_sure.py from the public
 * methods note, the evidence register and assumptions/evidence_classes.yaml). Every number is
 * one of those files' own; nothing is typed here. A part the files do not carry is left out
 * (`null` row), never guessed.
 *
 * No fit score is shown: the card says why (`r2Note`), in the note's own words. A fit score
 * is never presented as a check of the ranges.
 */

const NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];

/** A whole count with thousands separators ("8,943"). */
export function count(n) {
  const v = Number(n);
  return Number.isFinite(v) ? Math.round(v).toLocaleString("en-US") : "—";
}

/** A small count as a word ("two"), a larger one as digits. */
export function countWord(n) {
  const v = Number(n);
  return Number.isInteger(v) && v >= 0 && v < NUMBER_WORDS.length ? NUMBER_WORDS[v] : count(v);
}

/**
 * A share as a whole percent; a share strictly between 0 and 1 never prints as 0% or 100%
 * (the report card's rule, `shareText` in screens/method.js).
 */
export function share(v) {
  const x = Number(v);
  if (v === null || v === undefined || !Number.isFinite(x)) return "—";
  const whole = `${Math.round(x * 100)}%`;
  if (!(x > 0 && x < 1) || (whole !== "0%" && whole !== "100%")) return whole;
  return whole === "0%" ? "0.1%" : "99.9%";
}

/** The first letter in capitals (a tag read from a file starts in lower case). */
const cap = (s) => (s ? `${s[0].toUpperCase()}${s.slice(1)}` : s);

/** Row 1: the baseline back-test, from the state's validation reply. */
export function backTestRow(reliability, kinds = null) {
  const kind = kinds?.back_tested_range || null;
  const st = reliability?.state_range;
  const co = reliability?.county_ranges;
  const lines = [];
  if (st?.cases) {
    lines.push(
      `State ranges caught the real five-year total in ${count(st.covered)} of ${count(st.cases)} overlapping past windows, about ${countWord(st.independent)} independent.`,
    );
  }
  if (co?.cases) {
    lines.push(
      `County ranges caught it in ${count(co.covered)} of ${count(co.cases)} (${share(co.coverage ?? co.covered / co.cases)}), about ${countWord(co.independent)} independent periods.`,
    );
  }
  // A state whose range missed most past windows gets the engine's plain-words note
  // (reliability.state_note: every number in it is read from the study's counts).
  if (st?.cases && reliability?.state_note) lines.push(String(reliability.state_note));
  return {
    id: "back-test",
    label: "Baseline back-test",
    tag: cap(kind?.tag || ""),
    words: kind?.words || "",
    lines,
    none: lines.length ? "" : kind?.no_count_words || "No back-test count for this state yet.",
    link: { jump: "validation", text: "See the back-test" },
  };
}

/** Row 2: the two baseline studies. */
export function studiesRow(file) {
  const s = file?.studies;
  if (!s?.first || !s?.second) return null;
  const f = s.first;
  const t = s.second;
  const lines = [
    `${f.places} study: ${f.passed ? "a challenger passed its pass test" : "no challenger passed its pass test"}.`,
    `All-county study, rules fixed in advance: ${t.passed ? "a candidate passed" : "no candidate passed"}; ${
      t.rechecks_all_reproduced ? `${t.rechecks === 2 ? "both" : `all ${countWord(t.rechecks)}`} separate rechecks reproduced every figure` : "the rechecks did not reproduce every figure"
    }.`,
    `It tested ${count(t.county_cases)} county cases from start years ${t.test_origins[0]} to ${t.test_origins[1]}: ${countWord(t.independent_periods)} independent five-year period${t.independent_periods === 1 ? "" : "s"}, so a weak check.`,
  ];
  if (s.baseline_rule_stays) lines.push("So the baseline rule stays as it is.");
  return {
    id: "studies",
    label: "Richer forecasts tried",
    tag: cap(s.status || ""),
    words: "",
    lines,
    none: "",
    link: { doc: s.doc, text: "Read the study" },
  };
}

/** Row 3: the evidence register. */
export function factsRow(file) {
  const r = file?.register;
  if (!r?.rows) return null;
  return {
    id: "facts",
    label: "Facts behind the inputs",
    tag: r.reviewers === 2 ? "Checked twice" : `Checked by ${countWord(r.reviewers)} reviewers`,
    words: "",
    lines: [
      `${count(r.confirmed)} of ${count(r.rows)} facts confirmed by ${countWord(r.reviewers)} independent reviewers, each reading the original source.`,
      `${count(r.not_yet_confirmed)} not yet confirmed; ${count(r.unavailable)} could not be read.`,
    ],
    none: "",
    link: { doc: r.doc, text: "Open the evidence register" },
  };
}

/** Row 4: reform ranges are simulation ranges. */
export function reformRow(file) {
  const k = file?.range_kinds?.simulation_range;
  if (!k?.tag) return null;
  return {
    id: "reform",
    label: "Reform ranges",
    tag: cap(k.tag),
    words: "",
    lines: [k.words],
    none: "",
    link: { jump: "ledger", text: "See the assumptions" },
  };
}

/** The four rows (a row the files do not carry is left out). */
export function howSureRows(reliability, file) {
  return [backTestRow(reliability, file?.range_kinds), studiesRow(file), factsRow(file), reformRow(file)].filter(Boolean);
}

/** Why no fit score is shown, in the methods note's own words ("" when the file has none). */
export function r2Note(file) {
  const w = file?.studies?.r2_words;
  return w ? `No fit score is shown here. ${w}` : "";
}
