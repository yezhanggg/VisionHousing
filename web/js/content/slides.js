/**
 * The slide deck of a scenario, as the engine writes it.
 *
 * The explanation layer builds the deck from one run (`explanation.slides`): a summary, one
 * slide per reform, the top drivers (a reform run alone), the package waterfall (several
 * reforms) and the limits. Each slide carries its title, a big likely range, a chart spec,
 * body sentences and its sources; every number in them is cited to a run record. This module
 * only turns that spec into the plain shape the Slides view draws. It adds words, no numbers.
 */

/** The stamp printed in every slide footer: the run's three fingerprints. */
export function stampOf(run) {
  const s = run?.explanation?.stamp || run?.hashes || {};
  return { code: s.code || "", data: s.data || "", assumptions: s.assumptions || "", disclaimer: s.disclaimer || "" };
}

/** The reform key of a record ref "reform_results.KEY.added", else "". */
function reformOf(ref) {
  const m = /^reform_results\.([^.]+)\.added$/.exec(ref || "");
  return m ? m[1] : "";
}

/**
 * A chart row's label in the glossary's plain words. The engine names the baseline's row with
 * its back-test record ("Baseline: homes permitted under current law, range (state baseline
 * back-test, caught 8 of 8 overlapping past windows, about 2 independent)"); on a slide or a
 * story page the row reads "Baseline: homes permitted under current law, likely range". The
 * back-test record stays on the How sure section and the Methods page. Only words are taken
 * away; no number is added or changed.
 */
export function plainLabel(label) {
  const text = label?.text || "";
  const m = /^(Baseline: [^,(]+), range \(.*\)$/.exec(text);
  return m ? { ...label, text: `${m[1]}, likely range` } : label;
}

/**
 * Each slide's name in its deck: its kind and its place among the slides of that kind
 * (`{ kind: "reform", nth: 1 }` is the second reform slide). A slide pressed in one copy of a
 * deck names the same slide in another copy, even while one copy lacks a slide the other has
 * (the top drivers come with a run of their own).
 */
export function slideRefs(deck) {
  const seen = {};
  return (deck || []).map((s) => {
    const nth = seen[s.kind] || 0;
    seen[s.kind] = nth + 1;
    return { kind: s.kind, nth };
  });
}

/** The page of `deck` that `ref` (`{ kind, nth }`) names; 0, the first page, when it names none. */
export function pageOf(deck, ref) {
  if (!ref) return 0;
  const at = slideRefs(deck).findIndex((r) => r.kind === ref.kind && r.nth === ref.nth);
  return at < 0 ? 0 : at;
}

/**
 * The deck as plain slides: {kind, kicker, title, big, chart, body[], sources[]}.
 * A reform whose statewide range is hidden (the run's `status_views`, transit status) shows
 * the server's status words in place of its range: its own slide's big number becomes the
 * measured contribution, its bar leaves the interval chart, and a package slide carries the
 * server's package note.
 */
export function deckOf(run) {
  const views = run?.status_views || {};
  const hidden = (key) => (views[key] && views[key].shown === false ? views[key] : null);
  const notes = Object.values(views).map((v) => v.package_note).filter(Boolean);
  return (run?.explanation?.slides || []).map((s) => {
    const off = hidden(reformOf(s.big?.ref));
    const chart = s.chart?.type === "interval" && Array.isArray(s.chart.items)
      ? {
          ...s.chart,
          items: s.chart.items.filter((it) => !hidden(reformOf(it.ref))).map((it) => ({ ...it, label: plainLabel(it.label) })),
        }
      : s.chart || null;
    const dropped = (s.chart?.items || []).map((it) => hidden(reformOf(it.ref))).filter(Boolean);
    const body = (s.body || []).map((b) => b.text);
    return {
      kind: s.kind,
      kicker: s.kicker?.text || "",
      title: s.title?.text || "",
      big: off
        ? { label: off.hidden_word, text: (off.version >= 2 && off.measured?.text) || off.not_shown, middle: off.label }
        : s.big
          ? { label: s.big.label?.text || "", text: s.big.text?.text || "", middle: s.big.middle?.text || "" }
          : null,
      chart: off ? null : chart,
      body: off
        ? [off.text, ...body]
        : s.big?.ref === "package.combined"
          ? [...body, ...notes, ...dropped.filter((v) => !v.package_note).map((v) => v.text)]
          : [...body, ...dropped.map((v) => v.text)],
      sources: s.sources || [],
    };
  });
}
