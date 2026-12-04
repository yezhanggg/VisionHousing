# Testing a richer baseline: the ground rules (draft)

**Status: draft. Research only. Nothing here changes an estimate.** The tool's
baseline stays as it is. This note sets out how a challenger to it would be
tested, and what was checked before any model was fitted. The code is in
`src/visionhousing/context/robust_forecast/` (state context layer, outside the
engine's code fingerprint; the engine never imports it).

## The question

Would a forecast that uses more data, all of it available at the time, predict
homes authorized by building permit over a five-year window better than the
rule the tool ships today? "Better" is fixed in advance: for Pennsylvania's
five-year state total first, and without making county accuracy, likely ranges
or results in thinner-data states worse.

A better forecast of all permits is not evidence about what a reform adds. The
reform estimates have their own evidence; this study is only about the
no-change baseline.

## Step 1: freeze what is being compared against

Before the study, the current production results are written down: for each
state, the baseline rule in use, the law as-of date, the permit-survey release
the run reads, the five benchmark presets, the run fingerprints (code, data,
assumptions) and each benchmark's likely range. The record is read from the
saved exports, not from a new run, so it is exactly what a reader sees.
Pennsylvania is the main case and Vermont the thin-data case.

## Step 2: what a past forecast could have known

Each past test stands at an **origin**: the last year of permits the forecast
may read. It mirrors the shipped run, which reads permits to 2025, is dated
December 2026, skips 2026 and covers 2027-2031. So a test at origin `o` is
dated December of `o + 1` and covers `o + 2` to `o + 6`.

- **Inputs.** An input counts only if it was published by that date. A field
  list records, for every input, who publishes it, for which places and years,
  when it is released, which version is read, how missing or filled-in values
  are marked, how it is transformed, what role it may play, what happens when
  it is missing, and its licence.
- **Old versions.** The permit survey's past files are read as published today
  (revised history). No archive of each year's first release is on disk, so this
  is disclosed as a stand-in, and the publication date of each year's file is set
  by a stated convention (end of May of the next year).
- **Population.** The existing county study uses one fixed 2020 population for
  every origin. For origins before that count was published, this looks ahead.
  The strict comparison therefore uses the population estimate published by
  each origin's date, or leaves population out; the fixed-2020 version is run
  only as a labelled diagnostic on the same rows.
- **Training rows.** A fitted model at origin `o` learns only from earlier
  origins whose five forecast years had all been published by `o`'s date (in
  practice, origins at least six years earlier). A check refuses any plan where
  a later year slips in.

## Step 3: permit offices, towns and counties

The permit survey reports by **permit office**. Most offices are towns, but some
counties issue permits for several towns, and some offices cover
"unincorporated areas". An office with no record in a year is **missing**, which
is kept apart from a **reported zero** and from a figure the Census Bureau
**filled in** for an office that did not report.

The audit matches offices to the official list of towns (county subdivisions)
by county and town code, and writes one row for every town with no office
record, every office outside the list and every office that appears under more
than one town code. Units that cannot be placed in a town stay as a **county
remainder**; none is spread by guess. For every county and year, matched units
plus the remainder must equal the county total the survey publishes, before any
town result is scored or mapped. A town that spans two counties goes whole into
one test group, so it is never on both sides of a test.

## Step 4: the rules, fixed before any fit

A registration file lists the candidates (the production rule replayed with only
what was known at each origin; flat three- and five-year means; a Poisson count
model with a penalty; and one shallow tree model on the same rows), the origins
each is scored on, the error measures and the adoption rule. Its fingerprint was
recorded with the date before any model was fitted. Changing a rule later means
a new, dated amendment with its own fingerprint.

- **Main error:** `|log(1 + forecast middle) - log(1 + actual)|` for the state's
  five-year total, each origin weighted equally.
- **Range quality:** how often the P10-P90 range caught the actual total, and
  the 80% interval score: range width plus ten times any distance the actual
  total falls outside the range, in homes. Widening every range does not pass.
- **Adoption:** at least 5% lower main error than the production rule with the
  gain holding across separate time periods; state coverage aimed at 80% and
  inside 75-85% where the sample supports it; an interval score at least as good;
  and county accuracy and other-state results no more than 5% worse. If the
  answer is unclear, the current baseline stays.

## Step 5: every draw adds up

Likely ranges come from many simulated draws. In every draw, counties must add
to the state and the five years to the five-year total; P10, P50 and P90 are
taken only after that sum. When county totals are spread to towns, each county's
units go to its towns by fixed weights, a town spanning two counties gets its
share from both, and nothing is counted twice.

## Limits

- The past test years hold about four separate five-year periods, all after the
  late-2000s crash; a coverage verdict on so few periods is weak, and the rules
  say so.
- Most past origins were already looked at by earlier tests in this tool. Results
  on them are retrospective evidence; a prospective record of the 2027-2031
  forecast is the only truly unseen test.
- Many richer inputs exist on disk only in today's version, so they cannot enter
  a fair historical test until past versions are fetched.

Tests: `tests/test_robust_forecast_permits.py`, `tests/test_robust_forecast_splits.py`,
`tests/test_robust_forecast_accounting.py` (made-up data; run offline).
