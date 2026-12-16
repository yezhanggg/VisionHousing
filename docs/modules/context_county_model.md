# National county model

Code: `src/visionhousing/context/county_model/`. Settings and the fixed rules:
`assumptions/context/county_model.yaml` (the `scoring` block). Pre-registration:
`assumptions/context/county_model_prereg.yaml`. Results (generated):
`assumptions/context/county_model_results.yaml`. Command:
`visionhousing context county-model {check, fixture, score, fit, static}`.
Address: `GET /api/v1/context/county-model`. Static file:
`web/public/data/US/county_model.json`. Tests: `tests/test_county_model_*.py`
on the synthetic example in `tests/fixtures/context/county_model/`. Part of the
[state context layer](context.md): shown beside the estimate, never used in it.

## What it is for

The baseline gives each state's likely range of homes authorized by permit over
2027 to 2031 if nothing changes. The county model asks the same question for
every county in the country with a different, fully tested method, and sets its
answer beside the baseline: **a second opinion, not part of any estimate.** It
never replaces the baseline in this edition, whatever the test shows. Its output
is called "the county model's likely range".

## What it reads

| Input | Source | Used for |
|---|---|---|
| Homes authorized by permit, every county, 1990 to 2025, by building size, with the reported (not imputed) count | Census Building Permits Survey county files (`bps_county_annual`), read by the baseline studies' reader `validation.donor_pool.build_national_panel` | the target and every input |
| Residents: one fixed count per county, the 2020 estimates base | Census county population file, Vintage 2025 (`census_popest_county_components`) | rates per 1,000 residents; size; distance |
| Population change, net domestic migration and natural change, 2020 to 2025 | the same file | growth types only, never an input to a fit |
| County centres | the county outline file (`data/context/US/county_centres.csv`, written by the county outline script) | the distance input |

A county is kept only when it is in every yearly permit file, has a resident
count and has a centre. Every county left out is listed with its reason:
`no_continuous_record` (for example Connecticut, whose counties became planning
regions in the permit files after 2022, and boroughs whose boundaries changed),
`no_residents_count`, `no_permit_office`, `no_centre`. The reply lists current
counties only; old or non-county codes of the permit files (retired codes,
balance-of-state rows) are given as one count.

One renumbering is undone before the continuity test, and it is part of the fixed
rules (`counties.recode`): Miami-Dade County, Florida, is 12025 in the permit files
up to 1998 and 12086 after, the same county renumbered by the Census Bureau in
1997, so every year is read under 12086. A year holding both codes would be
refused. No other code is changed.

## What it estimates

For a county `c` and an **origin** `o` (the last year a model may read), the
target is the homes authorized over the baseline's own window,
`Y = u[o+2] + ... + u[o+6]` (lead 2, horizon 5; the command checks both against
the ledger entries `baseline.first_year` and `baseline.horizon_years`), shown as
a yearly rate per 1,000 residents, `R = 1000 x Y / (5 x N)`, where `N` is the
fixed 2020 count. The newest origin, 2025, gives 2027 to 2031.

Limit: in a county that grew fast before 2020, its older rates read lower than
they would on that year's own residents. The fit is not hurt much, because the
county's own past rates use the same count.

## The fifteen inputs

All from years up to the origin (`lg(x) = log(x + 0.1)`; a rate is homes per
1,000 residents a year):

| Input | Rule |
|---|---|
| recent rate | `lg` of the mean rate, `o-2..o` |
| five-year rate | `lg` of the mean rate, `o-4..o` |
| earlier rate | `lg` of the mean rate, `o-9..o-5` |
| trend | five-year rate minus earlier rate |
| swing | standard deviation of `lg(rate)`, `o-9..o` |
| gap to peak | five-year rate minus `lg` of the county's highest yearly rate since 1990 |
| apartment share | homes in buildings of 5 or more units, share of all, `o-4..o` |
| 2-4 unit share | homes in buildings of 2 to 4 units, share of all, `o-4..o` |
| empty years | share of years with no permits, `o-9..o` |
| size | log of residents |
| division rate | `lg` of the rate of the rest of its Census division, `o-4..o` |
| state rate | `lg` of the rate of the rest of its state (the division rate when the county is alone in its state) |
| national cycle | national rate `o-2..o` over national rate `o-9..o` |
| distance | log of (1 + km) to the nearest county of 250,000 residents or more |
| imputed share | share of homes from imputed reports, `o-4..o` |

The first origin with ten years of history is 1999.

## Four models

| Model | What it does |
|---|---|
| Poisson model (ridge penalty) | `expected count = exp(b0 + b . z) x 5 x N / 1000`, `z` the inputs as z-scores of the fit's own training rows. Fitted by iteratively reweighted least squares in numpy. The penalty (`0.01 .. 100`, on the scaled coefficients, not the intercept) is weighed against the deviance divided by the total count. Counties with no permits are ordinary counts. |
| Boosted tree model | Squared error on `lg(R)`; trees of depth 1 or 2; 32 quantile bins per input; at least 50 rows per side of a question; each round on a random 70% of the rows (seed 0). Four settings tried. |
| Shipped rule | The baseline's fallback rule as a county rate: the mean of the last three years, held flat. |
| National average | The national rate of the last five years, the same for every county: the "knows nothing about the county" floor. |

The Poisson model's inputs are held at the edge of the values it was fitted on:
before scaling, each input is clipped to the smallest and largest value among the
fit's training rows. A straight line otherwise keeps going past what it has seen
(the national cycle has one value per year, so a fit at 2010 has seen six of them).
The fit itself is unchanged.

The penalty and the tree setting are chosen inside each fit's training rows by
five folds grouped by state (every county of a state in the same fold), by the
lowest median miss; every fit chooses again.

## How it is tested (no peeking)

- **Out of time.** At each origin 2010 to 2019 a fit learns only from earlier
  windows whose five target years had all happened (`o' + 6 <= o`, the baseline's
  own past rule) and is tested on every county's next window.
- **Space and time.** At each origin, one Census division at a time is left out:
  the fit learns from the other eight and is tested on the one left out.
- **Named groups.** Midwest (Census region 2), Sun Belt and Rust Belt are each
  left out whole in one extra fit per origin. These are the team's lists; there
  is no official one.
- **Leak guards in code and tests.** The input builder is handed the record cut
  at the origin, so a later year cannot be read; a test fills every later year
  with "not a number" and checks that every fitted number is unchanged; a test
  checks that no training row is unmatured and no held-out county is in any
  training set; scaling, bins, grid choice and error pools see training rows only.
  The poison is repeated with zero and with a huge count, and the held-out
  division's own targets are hidden at every origin, with no fitted number moving.
- The held-out region's own past permits are still read, as they would be in use;
  only its outcomes are hidden from the fit.

## Likely ranges

Each fit also estimates its own training rows out of fold (each fold by a model
that did not see that fold's states). Their errors, `lg(actual) - lg(estimate)`,
form a pool, split into four size classes of residents (a class with fewer than
200 errors uses the whole pool). The range's ends are rank order statistics of
the pool (`k = max(1, floor(0.1 (n + 1)))` and `k = min(n, ceil(0.9 (n + 1)))`,
the same rule as the baseline's calibration). P50 is the estimate. A state's
middle is its counties' middles added up; its range comes from the state-total
errors of the same out-of-fold rows, never from adding county ends.

**Amendment 1: a shared bad year.** The folds hold out states, not years, so a
fitted model (Poisson or trees) has already seen each past year's national swing,
and its own out-of-fold errors understate it. The shipped rule fits nothing, so
its errors carry each year's swing in full. So before the ends are taken, each past
year's typical error of a fitted model (the median over that year's training rows)
is replaced by the shipped rule's typical error of that year; the spread around it
is the model's own. The two reference rules are unchanged. This was added after a
review on synthetic data and fixed before any fit on the real panel. The ranges as
first registered are still computed and shown beside the amended ones; the words
rule reads the amended ones. Limit: 36 years hold only a few independent five-year
periods, and no rule can learn the spread of national swings from one or two of
them, so coverage may still come out under the band; it is reported as it comes.

## What is reported

For every model and hold-out: **coverage** (share of tested windows inside the
range; band 75% to 85%), **middle error** (median of `|lg(estimate) - lg(actual)|`;
the "typical miss" is `exp(error) - 1`), **width** (mean of `(P90 - P10) / P50`),
each also weighted by residents, the same for state totals, and the number of
**independent five-year periods** the overlapping windows hold. By group: Census
region, division, size class, today's growth type, trend class (falling, flat,
rising) and the named groups. All four rows are printed whatever they show.

## The words rule (fixed before the first real fit)

- The county model never replaces the shipped baseline in this edition.
- A model is "more accurate than the shipped rule" only when its out-of-time
  middle error is at least 5% lower **and** its coverage is inside the band;
  "less accurate" when its error is at least 5% higher; otherwise "about as
  accurate".
- The trees are named over the Poisson model only by the same 5% rule on the
  space-and-time test; otherwise the simpler model is shown on the map.
- Beside each state's baseline: "the two ranges overlap" or "do not overlap", and
  whether the county model's middle is inside the shipped range. Nothing else. A
  state with a county left out is not compared.

## Growth types

K-means with three types (the question asked: growing, steady, shrinking), on
five z-scored facts: the 2021 to 2025 permit rate, its trend, population change
2020 to 2025, net domestic migration and natural change per 1,000. k-means++
starts, 20 restarts from seed 0, the lowest within-type sum of squares kept;
types named by their centre's population change. The sum of squares for 2 to 6
types is printed: three is the question asked, not a finding. Types are today's
and only group past errors; they are never an input.

## Explaining the fits

- **Coefficients** of the Poisson model, each with a sentence ("a county whose
  recent rate is twice as high gets an estimate about X% higher, other things
  equal").
- **Permutation importance** for both fitted models: shuffle one input across the
  tested rows of every out-of-time origin and measure the rise in the median miss
  (20 shuffles, seed 0, with their spread).
- **Partial dependence** for the shown model's six most important inputs: 20
  values from the 5th to the 95th percentile, other inputs as they are.
- **Per county** (live app): the three largest contributions (Poisson coefficient
  times the county's scaled value) and its past windows against their ranges.

These describe the fitted model, not the world.

## Pre-registration

Every rule above is in the `scoring` block of `assumptions/context/county_model.yaml`.
Its fingerprint (SHA-256 of the block as canonical JSON, the same method as
`assumptions/preregistration.yaml`) was recorded in
`assumptions/context/county_model_prereg.yaml` on 2026-11-29, before any fit on
the real national panel; the only outcomes seen before were the shipped rules'
own county errors. Amendment 1 (the shared-year correction, the Poisson input
edge and the Miami-Dade recode) was recorded the same evening, also before any real
fit; the first fingerprint is kept in the file's `history`, with the reason. `score` and `fit` refuse to run on a mismatch, before reading
any data. The fallback for the run budget (60 minutes) is every second
out-of-time origin, itself part of the fixed rules. The number of worker
processes (`--workers`) changes the time, never a number.

## Steps

```
visionhousing context county-model check      fixed rules, ledger, inputs on disk
visionhousing context county-model fixture --out DIR   the whole run on the synthetic example
visionhousing context county-model score [--workers N]  the test (heavy)
visionhousing context county-model fit        the newest fit (2027-2031), after score
visionhousing context county-model static     web/public/data/US/county_model.json
```

`make county-model` runs the four real steps in that order (`WORKERS=4` by default) and then
`scripts/gen_docs_tables.py`, so the documents' generated blocks follow the new results.

`score` writes the measures, groups, verdicts and chosen settings to the results
file and every tested window to the git-ignored sidecar `data/context/US/county_model/`.
`static` reads the results, the sidecar and each state's finished baseline
(`summary.json`: run id, P10, P50, P90), and must be re-run after any export
because run ids change. Its budget is 260,000 bytes raw and 90,000 bytes gzip,
outside the context layer's budget; over it, partial dependence is left out first,
then the per-county past-error columns.

## The synthetic example

`tests/fixtures/context/county_model/` holds a made-up country (180 counties, 9
divisions, 36 years; county codes end in `9xx`, names say "Sample") in the real
files' layout, written byte for byte by `context/county_model/synthetic.py`. Four
extra counties test the "left out" list. The tests run the whole pipeline on it
with smaller settings (the `fixture` block), so they stay quick and offline.

## Results of the first real run

Generated from the saved static file (`scripts/gen_docs_tables.py`); the plain-words
reading, the state comparison and the results by kind of place are on the
[methods page](../methods/county_model.md). The "shipped rule" row puts this test's
range method around the baseline's fallback middle; it does not test the ranges
the baseline ships.

<!-- generated: county_model_findings -->
*Generated from `web/public/data/US/county_model.json`, written by `visionhousing context county-model static` from `assumptions/context/county_model_results.yaml`, built 2026-11-30.*

- Tested on earlier years, both fitted models (a Poisson model and a boosted tree model) are less accurate than the shipped rule: their typical miss was 61% and 64%, against 47% for the shipped rule, over 29,120 past five-year windows of 2,912 counties.
- Every model's likely ranges fall under the 75% to 85% band, the shipped rule included, out of time and with a Census division held out: out of time they caught 74% (Poisson model), 63% (boosted tree model), 74% (shipped rule) and 74% (national average) of past county windows, and the overlapping windows (target years 2012 to 2025) hold only about 2 independent five-year periods, all in the recovery after the late-2000s housing crash.
- With a named region held out whole, the Poisson model's ranges caught 83% of windows in the Midwest, 64% of windows in the Sun Belt and 82% of windows in the Rust Belt; in all three its middle missed by more than the shipped rule's, and the Sun Belt has the lowest coverage for every model, the shipped rule included (62%).
- Beside the shipped baseline, the two ranges overlap in all 8 states compared, and the county model's middle is inside the shipped range in Massachusetts, Maine, Michigan, Ohio, Vermont, Washington and Wyoming; in Pennsylvania its middle (164,000) sits above the shipped range (55,900 to 154,000), and as the county model is the less accurate of the two on past years, this is not a correction of the estimate; North Carolina is not set beside it (not compared: 1 of the state's 100 counties is left out of the county model); Oregon is not set beside it (not compared: 7 of the state's 36 counties are left out of the county model).
- The correction for a shared bad year (made before any real fit) moves ranges, not middles, so the verdicts do not depend on it. It changed little for counties (the Poisson model caught 74% of windows with the ranges as first registered, 74% with the correction) and lowered its state-total coverage from 76% to 70%.
- Every one of the 130 fits chose the smallest Poisson penalty on the pre-registered grid (0.01, of 0.01, 0.1, 1, 10 and 100).
- The map shows the Poisson model. The trees did not miss by at least 5% less than the Poisson model with one Census division held out (with coverage inside the band), so the simpler model is shown.
- 2,912 of the 3,144 counties of the 50 states and DC have a result; the other 232 are left out and listed with their reason (grey on the map).
- Growth types (three, the question asked, not a finding): growing 522, steady 1,568 and shrinking 822 counties.
- The input the Poisson model leans on most is the recent rate (last three years): shuffling it raises the median log miss by 0.325, against 0.0203 for the next input.
<!-- /generated: county_model_findings -->

<!-- generated: county_model_scores -->
*Generated from `web/public/data/US/county_model.json`, written by `visionhousing context county-model static` from `assumptions/context/county_model_results.yaml`, built 2026-11-30. Caught: share of past county windows inside the likely range. Typical miss: exp(median |log error|) - 1. Width: mean of (P90 - P10) / P50.*

| Test | Model | Caught (windows) | Band 75%-85% | Caught, ranges as first registered | Typical miss | Width | Independent periods |
|---|---|---|---|---|---|---|---|
| Out of time: fitted on earlier years only | Poisson model | 74% (21,592 of 29,120) | under | 74% | 61% | 159% | 2 |
| Out of time: fitted on earlier years only | Boosted tree model | 63% (18,349 of 29,120) | under | 64% | 64% | 164% | 2 |
| Out of time: fitted on earlier years only | Shipped rule | 74% (21,460 of 29,120) | under | 74% | 47% | 187% | 2 |
| Out of time: fitted on earlier years only | National average | 74% (21,406 of 29,120) | under | 74% | 111% | 139% | 2 |
| Space and time: one Census division held out | Poisson model | 74% (21,497 of 29,120) | under | 74% | 62% | 159% | 2 |
| Space and time: one Census division held out | Boosted tree model | 62% (18,133 of 29,120) | under | 63% | 65% | 165% | 2 |
| Space and time: one Census division held out | Shipped rule | 74% (21,476 of 29,120) | under | 74% | 47% | 186% | 2 |
| Space and time: one Census division held out | National average | 73% (21,151 of 29,120) | under | 73% | 111% | 142% | 2 |
| Midwest held out | Poisson model | 83% (8,375 of 10,060) | inside | 84% | 54% | 170% | 2 |
| Midwest held out | Boosted tree model | 71% (7,179 of 10,060) | under | 72% | 54% | 185% | 2 |
| Midwest held out | Shipped rule | 82% (8,234 of 10,060) | inside | 82% | 42% | 205% | 2 |
| Midwest held out | National average | 85% (8,507 of 10,060) | inside | 85% | 101% | 151% | 2 |
| Sun Belt held out | Poisson model | 64% (6,696 of 10,480) | under | 65% | 79% | 146% | 2 |
| Sun Belt held out | Boosted tree model | 53% (5,592 of 10,480) | under | 54% | 81% | 153% | 2 |
| Sun Belt held out | Shipped rule | 62% (6,472 of 10,480) | under | 62% | 57% | 172% | 2 |
| Sun Belt held out | National average | 63% (6,634 of 10,480) | under | 63% | 151% | 136% | 2 |
| Rust Belt held out | Poisson model | 82% (4,471 of 5,460) | inside | 84% | 54% | 164% | 2 |
| Rust Belt held out | Boosted tree model | 75% (4,068 of 5,460) | under | 73% | 46% | 163% | 2 |
| Rust Belt held out | Shipped rule | 84% (4,574 of 5,460) | inside | 84% | 35% | 178% | 2 |
| Rust Belt held out | National average | 81% (4,400 of 5,460) | inside | 81% | 98% | 150% | 2 |
<!-- /generated: county_model_scores -->

## What it cannot say

- It does not say why permits rise or fall; the inputs are permit history, size and
  place, and a coefficient describes the fit, not a cause.
- Residents are one fixed 2020 count; migration, lending and jobs are not inputs
  (an optional add-on is registered but not built).
- Past windows overlap, so ten yearly origins hold about two independent five-year
  periods.
- Counties whose boundaries changed are left out and listed (Connecticut, some
  Alaska and Virginia areas); Miami-Dade's renumbering is the one code undone.
- It is a check on the baseline and never changes an estimate.
