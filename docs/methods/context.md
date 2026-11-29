# Context method: background facts, kept apart from the estimate

The state context layer shows general facts about a state and its counties
beside the estimate, never inside it. This note says how a context value is
made and how it should be read. The code is described in
[the module note](../modules/context.md).

## What context is for

An analyst reading an estimate often asks about the place itself: are people
moving in, are large firms adding jobs, how much home buying is financed for
investment properties, how rents compare with home values, how much sun a
backyard gets. Those facts help frame a question about a reform. They are not
inputs to it. The estimate of additional homes authorized is worked out
without them, and the code makes sure it stays that way (the import wall in
the module note).

## How a value is made

1. **From a published file, fetched by script.** Every source is in the source
   registry with its publisher, edition and licence. No context value is typed
   or stored in the repository; `make context STATE=ST` rebuilds them.
2. **One formula, written down.** Each indicator's formula and denominator are
   in its registry entry and travel with every value. A ratio of two medians
   is a ratio of the published medians for that place, not an average of
   smaller places' medians.
3. **Gaps stay gaps.** A value the publisher withheld, a place it did not
   report, or a source that failed to load each has its own value state and
   shows no number. None is ever shown as zero.
4. **Small counts are withheld.** A value built from fewer units than the
   privacy threshold in the settings (loans, tax filers, homes) is withheld.
5. **Thin data: widen the window and say so.** Where a count is small, years
   are pooled, ending at the latest year, until the count reaches the
   threshold. The years used are shown with the value. A value that never
   reaches the threshold is still shown, flagged "thin".
6. **Say what a value is not.** A label marks a value that is not what it
   might seem: a *proxy* (it stands in for something not measured directly),
   a *floor* (part of the count is withheld, so the true value is at least
   this), *at least* (the publisher caps the value), *assumed* (it rests on an
   assumed setting). A *modeled* value is worked out here, not measured by the
   publisher, and always carries a range.

## How to read a value

- **Rank within the state.** Counties are ranked from highest (1) to lowest
  among those with a number. The map colours by percentile rank. A county
  with no number is grey; it is never ranked last.
- **Words.** Titles say what is measured ("Share of home-purchase loans for
  investment properties"), not what it might stand for. Context text never
  uses words of merit or cause, and a value that resembles a market measure
  says what it is not ("Gross rent yield ... Not a cap rate: no vacancy, taxes
  or upkeep, and rented homes differ from owned homes"). The banned lists are
  in `assumptions/context/settings.yaml`.

## Patterns

A pattern sets two measures side by side across a state's counties. It is
descriptive: a prompt for a question, not a finding.

1. **Declared first.** The pairs are written down with a date in
   `assumptions/context/preregistration.yaml`, and their fingerprint (a
   SHA-256 hash of the pairs) is stored beside them before anything is
   computed. If the pairs change afterwards, nothing is shown. The number of
   pairs is capped (`max_pairs` in `patterns.yaml`).
2. **Rank correlation.** Spearman's rho: the correlation of the two measures'
   ranks across the counties that have a number for both (ties share the
   average rank). It reads how consistently one measure is higher where the
   other is higher, without assuming a straight line.
3. **Uncertainty, shown three ways.** An interval from a seeded bootstrap
   (counties resampled with replacement); the critical value for that number
   of counties, the size rho must reach to be unusual if the two measures were
   unrelated, computed by a seeded permutation of ranks rather than typed from
   a table; and rho recomputed with the most influential county left out.
4. **Fixed words.** "moves with" (in the same or the opposite direction) only
   when both hold: the interval leaves out zero, and rho (either sign) is at
   least the critical value printed beside it; otherwise "no clear pattern".
   This decision rule was written down on 2026-11-29, after the first
   computation, with its own fingerprint; it only made the test stricter (the
   first version needed the interval alone), and the file says so. Too few
   counties with both values also gives "no clear pattern". No fitted line is
   drawn. Every chart says: "A pattern across N counties is a prompt for a
   question, not a finding." When one side is a modeled result from the tool,
   the chart says "modeled result, not an observation".

5. **Every declared pair is shown.** The same pairs are used for every state.
   The screen lists them in a matrix (one cell per declared pair; a dash where
   no pair was declared, so nothing was computed there) and as one card per
   pair: rho, its 90% interval, the number of counties, the critical value for
   that number, and rho with the most influential county left out, named. A
   pair whose measure is not built yet says so; it is never dropped.
6. **One critical value per number of counties.** It is seeded by the number
   of counties, so two pairs over the same counties print the same figure.
7. **Modeled results.** A pair may set a measure against the tool's own
   result, for example the modeled accessory dwelling units added per 1,000
   homes (the middle of the modeled range, from the saved default run). It is
   read from a finished run; nothing is run for it and nothing goes back into
   the estimate. Such a pair carries the "Modeled" badge.

The declared pairs, each with its question and a one-line reason, are in
`assumptions/context/preregistration.yaml`, and so is the decision rule with
its settings (seed, interval level, number of draws, the critical value's
significance level, the minimum number of counties), each block with its own
fingerprint; if either no longer matches, nothing is shown. The fixed
sentences and the screen's words are in `assumptions/context/patterns.yaml`.

## Limits

- Context values come from different years and editions; each shows its own
  period.
- Shares of financed purchases leave out cash buyers.
- A county value can hide large differences between its towns.
- A pattern across a few dozen counties says nothing about why two measures
  move together, or whether a reform would change either.
