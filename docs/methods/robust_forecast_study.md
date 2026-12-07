# Testing a richer baseline: the ground rules and the results

**Status: research only. Nothing here changes an estimate.** The tool's
baseline stays as it is. This note sets out how a challenger to it is
tested, and what was checked before any model was fitted. Steps 1-5 are the
rules of the first study (Pennsylvania and Vermont); no challenger passed it.
A second study, with its own registered rules, compared candidates on the
counties of every state; its results are in the last section. The code is in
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
baseline.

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

- The past test years hold only a few separate five-year periods, all after the
  late-2000s crash, and the second study's test side holds one; a coverage
  verdict on so few periods is weak, and the rules say so.
- Most past origins were already looked at by earlier tests in this tool. Results
  on them are retrospective evidence; a prospective record of the 2027-2031
  forecast is the only truly unseen test.
- Many richer inputs exist on disk only in today's version, so they cannot enter
  a fair historical test until past versions are fetched.

## The second study: counties in every state

**Question.** On counties and years held out from fitting, does any candidate
predict the five-year total of homes authorized by permit better than the rule
the tool ships, without worse likely ranges? The rules (candidates, splits,
error measures and a nine-part pass test) were registered with a fingerprint
and a time before any fit. No result of this study changes the tool by itself.

**Candidates.** Rules: the mean of the last three years (`last_3_mean`, the
first comparator), the mean of the last five years, a damped trend, and a
top-down rule (the state total of the three-year mean, split by each county's
share of the last ten years). Learned models: a Poisson count model with a
penalty, shallow boosted trees, and a random forest. All three learned models
were written for the study with NumPy only, so no new dependency was added.
The second comparator is the shipped rule itself, replayed at each past date
with only the data known then. It exists for the ten shipped states only.

**Splits.** An origin is the last year of permits a forecast may read; it
covers the five years from two years later. Origins 1994-2009 only train,
2010-2012 choose settings, 2013-2016 are left out so that no five-year window
sits on both sides, and 2017-2019 are the test, scored once after every
setting was frozen. A model may learn only from origins whose whole window
was published by the test date. In the main test, whole states are held out
in five groups, so a county is never on both sides; a second design splits by
time only. Likely ranges come from each candidate's own past errors by county
size, 2,000 draws, seed 0; state ranges are taken after counties are summed
inside each draw. The shipped rule cannot choose a rule at origins before 2005
(the permit record starts in 1990 and its rule contest needs ten years of
history), so in the comparison with it every candidate's past errors start
in 2005.

**Results, main test, origins 2017-2019 (permit years 2019-2025, one
independent five-year period).** "Error" is the median of |log(1 + middle) -
log(1 + actual)|. "Bias" is the mean of log(1 + middle) - log(1 + actual);
below zero means too low. "Interval score" is the 80% interval score in units
(lower is better). "Coverage" is the share of actual totals inside P10-P90.
R² is 1 minus the squared error over the variance around the pooled mean, on
the log(1 + units) scale and, for counties, also in units.

Counties, all states (n = 8,943 county-origins):

| Candidate | Error | Bias | Interval score (units) | Coverage | R² log | R² units |
|---|---|---|---|---|---|---|
| Last 3 years (comparator) | 0.392 | -0.256 | 4,204 | 0.714 | 0.882 | 0.901 |
| Last 5 years | 0.418 | -0.243 | 6,007 | 0.564 | 0.885 | 0.882 |
| Damped trend | 0.379 | -0.225 | 4,179 | 0.821 | 0.870 | 0.914 |
| Top-down share | 0.390 | -0.053 | 4,408 | 0.762 | 0.893 | 0.891 |
| Poisson model | 0.400 | +0.368 | 5,063 | 0.691 | 0.852 | 0.898 |
| Boosted trees | 0.427 | -0.144 | 8,246 | 0.579 | 0.898 | 0.538 |
| Random forest | 0.447 | -0.202 | 7,981 | 0.582 | 0.891 | 0.538 |

States (n = 150 state-origins):

| Candidate | Error | Bias | Interval score (units) | Coverage | R² log |
|---|---|---|---|---|---|
| Last 3 years (comparator) | 0.184 | -0.145 | 163,621 | 0.860 | 0.963 |
| Last 5 years | 0.231 | -0.183 | 350,024 | 0.393 | 0.944 |
| Damped trend | 0.146 | -0.092 | 164,870 | 1.000 | 0.974 |
| Top-down share | 0.184 | -0.145 | 151,994 | 0.900 | 0.963 |
| Poisson model | 0.146 | +0.044 | 281,371 | 0.540 | 0.964 |
| Boosted trees | 0.228 | -0.119 | 471,421 | 0.540 | 0.909 |
| Random forest | 0.208 | -0.229 | 456,603 | 0.500 | 0.902 |

The ten shipped states (counties n = 1,422; states n = 30; past errors from
2005):

| Candidate | County error | County interval score (units) | County coverage | State error | State coverage |
|---|---|---|---|---|---|
| Shipped rule (comparator) | 0.333 | 4,642 | 0.604 | 0.245 | 0.767 |
| Last 3 years | 0.316 | 4,222 | 0.732 | 0.237 | 0.933 |
| Last 5 years | 0.343 | 5,678 | 0.501 | 0.255 | 0.367 |
| Damped trend | 0.299 | 4,757 | 0.864 | 0.194 | 1.000 |
| Top-down share | 0.290 | 4,390 | 0.814 | 0.237 | 0.933 |
| Poisson model | 0.310 | 4,946 | 0.722 | 0.164 | 0.600 |
| Boosted trees | 0.363 | 7,502 | 0.570 | 0.235 | 0.500 |
| Random forest | 0.397 | 7,040 | 0.558 | 0.318 | 0.467 |

R² says nothing about whether likely ranges are calibrated. It measures only
how well the middle follows differences between places in this sample; in
units it is driven by the largest counties. Coverage here comes from one
independent period, so no claim of 80% calibration is made: thousands of
county rows in one period are not thousands of independent checks. A narrower
range counts as better only when its interval score is lower and its coverage
is not further from 80%.

**Pass test.** Each candidate had to hold all nine parts against both
comparators (18 parts): county error at least 5% lower; a state-clustered
bootstrap of that gain above zero; interval score not higher (county and
state); county coverage and state coverage each no further from 80%; state
total error not higher; and no shipped state's county error, no shipped
state's total error and no size class's county error more than 10% worse. **No candidate passed.** Parts held: top-down share 11, damped trend 10 (9 under another way of
drawing the bootstrap states),
Poisson model 4, last five years, boosted trees and random forest 0. The
results were recomputed twice from the saved predictions by separate code;
both runs reproduced every scorecard figure and the outcome.

What the tables do and do not show:

- On the ten shipped states, four candidates have a lower county error than the
  shipped rule (top-down share 0.290, damped trend 0.299, Poisson model 0.310,
  last three years 0.316, against 0.333). So "rules beat learned models" is
  not true there: the Poisson model is ahead of the shipped rule on that
  measure. The three of them that are candidates still fail other parts (the
  three-year mean is the other comparator).
- The damped trend has the lowest county error on all states, but that is
  3% below the three-year mean, not 5%; its state interval score is higher;
  its state ranges caught every actual total (coverage 1.000, further from 80%
  than the comparator); and some shipped states' totals are much worse. Its bootstrap part against the shipped
  rule sits on zero: it holds or fails depending on how the random states are
  drawn, which the rules did not fix. The outcome is the same either way.
- The top-down share is less than 1% better than the three-year mean on
  county error. Against the shipped rule it fails state coverage and the
  shipped-state check (one state's county error is 57% above the shipped
  rule's).
- The learned models were not better on this test. The random forest has the
  highest county error of all seven candidates (0.447 against 0.392).

**Why the shipped rule stays.** The pass test was fixed before the test
years were read, and every candidate fails at least one part. Picking a
candidate that wins on one measure after seeing the results would be choosing
by hindsight. So the honest result is that the tool keeps its shipped rule.

**Already examined.** Every validation and test origin here had been scored
before by earlier checks in this tool (the shipped rule on its ten states, the
three-year mean for every state, and a Poisson model, boosted trees and the
shipped rule on about 2,900 counties). The random forest had not been fitted
to these rows, but its inputs, settings and comparators were chosen after
those results were seen. So these are retrospective results. The only unseen
test is the record of each candidate's 2027-2031 likely range, written with
its file hash before any 2026 data was read; it is first checked once the
2031 permit file is published.

The study's scripts and full scorecard are research records kept outside the
tool's code; the tool does not need them to run.

Tests: `tests/test_robust_forecast_permits.py`, `tests/test_robust_forecast_splits.py`,
`tests/test_robust_forecast_accounting.py` (made-up data; run offline).
