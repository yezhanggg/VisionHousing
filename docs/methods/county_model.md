# County model method: a second opinion on the baseline, never part of the estimate

The tool's baseline gives each state's likely range of homes authorized by
building permit over its five-year window if no rule changes. The national
county model asks the same question for every county in the country with a
different method, tests that method on past years, and sets its answer beside
the baseline. **It is a check. It never changes an estimate, whatever the test
shows.** Its output is called "the county model's likely range". The code is
described in [the module note](../modules/context_county_model.md); it is part
of the [state context layer](context.md).

## What it found (first run)

The result first: on past years both fitted models missed by more than the
simple rule the baseline already uses, and no model's likely ranges reached the
target band. Every number below is generated from the saved results.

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

How to read this:

- **Less accurate means less accurate.** The rule for these words was fixed
  before the first fit: a fitted model is "more accurate than the shipped rule"
  only when its typical miss on later years is at least 5% smaller *and* its
  ranges catch between 75% and 85% of past outcomes. Neither model met it. The
  map still shows the Poisson model, because the rule for which model the map
  shows was also fixed in advance; the county panel shows the shipped rule's
  figure beside it.
- **The "shipped rule" row is not the shipped baseline's own test.** Its middle
  is the baseline's fallback rule (the mean of the last three years, held flat),
  but its likely range is built by this test's own range method, around that
  middle. It does not test the ranges the baseline ships, which have their own
  back-test (Overview section 4.2).
- **Few independent periods.** Each county has a tested window for every start
  year, but the windows overlap by four of five years. So many windows hold only
  a few independent five-year periods, and they all come from one stretch of
  history, the recovery after the housing crash. The test says nothing about a
  downturn.
- **Regions.** With a whole region held out, the share of windows caught differs
  by region, and the middle missed by more than the shipped rule everywhere. A
  region whose coverage sits inside the band is not a region where the model can
  be relied on: the coverage there comes partly from wide ranges set off-centre.
  The model is weakest where homes were built fastest (the Sun Belt, and today's
  growing counties in the table below).
- **The amendment.** One correction was added to the rules after a review on
  synthetic data and before any real fit: each past year's typical miss of a
  fitted model is taken from the shipped rule, so that a bad year shared by every
  county is not understated. It moves ranges, not middles. The ranges as first
  registered are printed beside the corrected ones in the table below. It is not
  a fix for the coverage gap.
- **The penalty grid.** The Poisson model's penalty is chosen inside each fit
  from a fixed grid. Every fit chose the lightest one. Widening the grid now would
  be a choice made after seeing the results, so it is reported, not changed.

## Beside each state's baseline

<!-- generated: county_model_beside -->
*Generated from `web/public/data/US/county_model.json`, written by `visionhousing context county-model static` from `assumptions/context/county_model_results.yaml`, from each state's saved baseline run. Homes authorized by permit, likely range (P10 to P90) and middle (P50).*

| State | Shipped baseline, 2027-2031 | County model, 2027-2031 | Read |
|---|---|---|---|
| Massachusetts | 29,900 to 115,000 (middle 66,700) | 34,900 to 134,000 (middle 78,200) | The two ranges overlap. The county model's middle is inside the shipped range. |
| Maine | 10,600 to 44,500 (middle 31,400) | 13,600 to 50,400 (middle 29,700) | The two ranges overlap. The county model's middle is inside the shipped range. |
| Michigan | 28,900 to 193,000 (middle 108,000) | 62,000 to 235,000 (middle 138,000) | The two ranges overlap. The county model's middle is inside the shipped range. |
| North Carolina | 201,000 to 648,000 (middle 469,000) | - | Not compared: 1 of the state's 100 counties is left out of the county model. |
| Ohio | 62,200 to 206,000 (middle 154,000) | 79,300 to 299,000 (middle 176,000) | The two ranges overlap. The county model's middle is inside the shipped range. |
| Oregon | 29,000 to 139,000 (middle 77,800) | - | Not compared: 7 of the state's 36 counties are left out of the county model. |
| Pennsylvania | 55,900 to 154,000 (middle 126,000) | 73,500 to 280,000 (middle 164,000) | The two ranges overlap. The county model's middle is outside the shipped range. |
| Vermont | 5,480 to 17,700 (middle 12,300) | 5,430 to 20,300 (middle 11,900) | The two ranges overlap. The county model's middle is inside the shipped range. |
| Washington | 89,800 to 289,000 (middle 183,000) | 86,000 to 318,000 (middle 187,000) | The two ranges overlap. The county model's middle is inside the shipped range. |
| Wyoming | 4,860 to 17,800 (middle 10,100) | 3,770 to 14,300 (middle 8,360) | The two ranges overlap. The county model's middle is inside the shipped range. |
<!-- /generated: county_model_beside -->

The two sentences in the last column are the only words the rules allow here:
whether the ranges overlap, and whether the county model's middle is inside the
shipped range. Where it is outside, read it with the test above: the county
model is the less accurate of the two on past years, so a middle outside the
shipped range is not a correction of the estimate.

## What it reads

- **Permits.** Homes authorized by permit in every county, 1990 to 2025, by
  building size, from the Census Bureau's Building Permits Survey county files.
- **Residents.** One fixed count per county, the 2020 estimates base from the
  Census county population file. Rates are homes per 1,000 residents a year.
- **County centres**, from the county outline file, for a distance input.
- Population change, migration and natural change from 2020 to 2025 are used
  only to group counties into growth types, never as an input to a fit, because
  they overlap the years being tested.

Counties whose permit record is broken by a boundary change (Connecticut's new
planning regions, some Alaska boroughs) are left out and listed, grey on the map.

## How it works, in short

1. **Target.** For a start year, the homes authorized over the next five-year
   window, with the same two-year lead and five-year length as the baseline
   (start 2025 gives 2027 to 2031).
2. **Inputs.** Fifteen facts known at the start year: the county's recent,
   five-year and earlier permit rates, trend, swing, gap to its own peak, shares
   of apartments and of 2-4 unit buildings, years with no permits, size, the
   rates of the rest of its division and state, the national cycle, distance to
   a large county, and the share of imputed reports.
3. **Four models.** A Poisson regression with a ridge penalty; boosted shallow
   trees; the shipped rule; and the national average (the "knows nothing about
   the county" floor).
4. **Likely ranges** from the errors each fit makes on its own training rows when
   they are held out by state, by size class.
5. **Tests with nothing peeked at:** fitted on earlier years only (out of time);
   one Census division held out at a time; and three named regions held out whole
   (Midwest, Sun Belt, Rust Belt; the team's lists, there is no official one).
   The held-out region's own past permits are still read, as they would be in
   use; only its outcomes are hidden.
6. **Pre-registration.** Every rule above, and the words used to report the
   result, were fixed and fingerprinted before the first fit on real data.

## Every test, every model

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

## By kind of place

<!-- generated: county_model_groups -->
*Generated from `web/public/data/US/county_model.json`, written by `visionhousing context county-model static` from `assumptions/context/county_model_results.yaml`. Poisson model, out of time.*

| Group | Place | Caught (windows) | Typical miss |
|---|---|---|---|
| Census region | Northeast | 87% (1,808 of 2,090) | 38% |
| Census region | Midwest | 81% (8,179 of 10,060) | 51% |
| Census region | South | 69% (9,010 of 13,050) | 73% |
| Census region | West | 66% (2,595 of 3,920) | 66% |
| Size (residents) | smallest quarter | 77% (5,606 of 7,280) | 85% |
| Size (residents) | second quarter | 71% (5,171 of 7,280) | 66% |
| Size (residents) | third quarter | 73% (5,339 of 7,280) | 56% |
| Size (residents) | largest quarter | 75% (5,476 of 7,280) | 46% |
| Permit trend at the start | falling | 73% (12,579 of 17,147) | 61% |
| Permit trend at the start | flat | 78% (3,598 of 4,608) | 57% |
| Permit trend at the start | rising | 74% (5,415 of 7,365) | 63% |
| Growth type (today's) | growing | 54% (2,815 of 5,220) | 82% |
| Growth type (today's) | steady | 80% (12,494 of 15,680) | 44% |
| Growth type (today's) | shrinking | 76% (6,283 of 8,220) | 95% |
<!-- /generated: county_model_groups -->

Growth types are today's (2020 to 2025) and are used only to group past errors.

## What it cannot say

- Why permits rise or fall. Its inputs are permit history, size and place; a
  coefficient describes the fit, not a cause.
- Anything about a reform. It has no policy input.
- How it would do in a downturn: the test years hold none.
- Anything about counties left out of the record.
- It is a check on the baseline and never changes an estimate.

Rebuild: `make county-model` (heavy; needs the national permit files and the
county outlines on disk).
