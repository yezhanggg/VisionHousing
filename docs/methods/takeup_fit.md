# Take-up fitted to real places

## What this is

Two of the tool's biggest inputs are team judgement:

- the share of feasible lots that add an ADU each year (`adu.takeup_feasible_annual`), and
- the share of feasible lots rebuilt as a 2-6 unit building each year
  (`missing_middle.redevelopment_hazard_annual`).

"Feasible" means three things at once: the change is legal, it fits on the lot, and the
numbers work for the owner or the builder.

This study asks a plain question: what would these two numbers be if they followed what
real places did? The answer is used in two different ways:

- **ADUs.** A new ledger entry, `adu.takeup_feasible_annual_ca_fit`, used by one named
  alternative, `adu_takeup_ca_fit`. It is an **upper reference**, not an expectation. It sits
  in the Alternatives sheet with the tag "upper reference, fitted to California"; every other
  row there is tagged "team judgement".
- **Missing middle.** Evidence only: no ledger entry and no alternative. The record and its
  bridge are printed below, beside the benchmark.

The benchmark entries do not change, and the benchmark stays the headline. No decision card,
grade, ranking or brief front page uses the fitted entry. The "widest swing" on the
Alternatives sheet and on the slides never names the fitted row.

Command: `visionhousing validate-takeup`. It writes `assumptions/calibration/takeup_fit.yaml`
and the fitted entry at the end of `assumptions/parameters.yaml` (between two marker lines).
`visionhousing validate-takeup --check` confirms that the ledger equals the study output, so
no number is typed by hand. The rules were fixed in advance: the blocks `takeup_fit_adu` and
`takeup_fit_mm` of `assumptions/validation_takeup.yaml` carry fingerprints in
`assumptions/preregistration.yaml`, and the command refuses to fit if either block changed.
Honest note: California's statewide ADU rates, the rates of three cities (Los Angeles, San
Diego and San José) and the six-city pooled result had already been published in this project
before the rules were written. Los Angeles later turned out to be the weighted 90th
percentile of the city rates, so the top of the fitted range rests on one city. No
jurisdiction-level fit and no bridge number had been computed then.

Two choices came after a first, provisional run, and say so here: missing middle is kept as
evidence only (the registered bridge gave an impossible top; see below), and the "widest
swing" never names a fitted row. Neither changes a fit rule; both rule blocks keep their
fingerprints. A third choice, to leave out the version adjusted for home values, was allowed
by the plan in advance.

## ADUs: California's annual progress reports

**What was measured.** Every California city and county files an Annual Progress Report with
the state. Table A2 lists each building permit, with its date and its homes. We count ADU
homes whose permit was issued in the reporting year (the same rule as the California
validation study). We divide by the city's one-unit detached homes (Census, American
Community Survey 2020-2024). We keep cities with at least 5,000 such homes that filed a
report in every study year. The study years are years 3 to 6 after the state's 2020 ADU
laws, so they match the steady yearly rate the tool uses after its ramp. Each city's rate is
its mean yearly ADU permits per detached home. We take the 10th, 50th and 90th percentiles
across cities, weighted by detached homes, so a lot in a large city counts as much as a lot
in a small one.

**What was bounded, not measured.** The reports count permits per *home*. The tool needs
take-up per *feasible lot*. Nobody has measured what share of California lots are feasible
for an ADU. So we bound it:

- top: every lot is feasible (share 1). This gives the lowest take-up;
- bottom: California is at least as feasible as the tool's own Pennsylvania benchmark (the
  10th percentile of its draws, read draw by draw from one benchmark run). This gives the
  highest take-up;
- middle: the geometric mean of the two.

Take-up per feasible lot = permits per detached home ÷ feasible share. The low uses the 10th
percentile rate and the top bound; the central value uses the median rate and the middle
bound; the high uses the 90th percentile rate and the bottom bound.

<!-- generated: takeup_fit_adu -->
*Generated from `assumptions/calibration/takeup_fit.yaml` (written by `visionhousing validate-takeup`; rules fixed in advance in block `takeup_fit_adu`, fingerprint `4f868c67c10c`).*

|  | Value |
|---|---|
| Cities kept | 265 of 288 with at least 5,000 detached homes (23 left out for a missing yearly report) |
| ADU permits per detached home a year, 2022 to 2025 (10th / 50th / 90th percentile, weighted by detached homes) | 0.000571 / 0.00279 / 0.0126 |
| Feasible share of host lots, bounded, not measured (bottom / middle / top) | 0.0335 / 0.183 / 1 |
| Fitted take-up per feasible lot a year (`adu.takeup_feasible_annual_ca_fit`) | 0.000571 to 0.376, central value 0.0153 (calibrated) |
| Benchmark take-up, unchanged (`adu.takeup_feasible_annual`) | 0.003 to 0.025, central value 0.01 (judgement) |

- Measured: ADU permits per one-unit detached home in 265 California cities with at least 5,000 such homes, 2022 to 2025 (state reports, Table A2).
- Bounded, not measured: the share of host lots where an ADU is legal, fits and pays. Top bound 1 (every lot); bottom bound 0.0335 (the tool's own Pennsylvania share, 10th percentile of its draws); middle 0.183.
- Take-up per feasible lot = permits per detached home / feasible share.
- Feasibility in California is assumed to be at least Pennsylvania's modelled share.
- One period of homes (ACS 2020-2024) is used for every year.
- Unincorporated county areas are left out: they have no place rate.
- The reports count attached and converted ADUs too, so this compares with the tool's 'all locally authorized ADUs' scope.
- The tool's eligible lots include attached single-family homes; California's denominator counts detached homes only.
- California pairs strong state ADU law with very high rents, so this is an upper reference for most states, not an expectation.
<!-- /generated: takeup_fit_adu -->

**How to read the range.** The record is tight; the bridge is not. California's rates per
home are known well. The feasible share is known only between two bounds, and that gap makes
the range per feasible lot wide. The fitted range has a PERT shape like every other range in
the ledger. Its top is far above its central value, so most of its draws sit above that
value. Read the alternative's likely range and the middle of its draws, never the entry's
central value alone.

**What it gives in each state.** The fitted row, beside the ADU benchmark, from the saved
Alternatives:

<!-- generated: takeup_fit_states -->
*Generated from `web/public/data/<state>/alternatives.json` (row `adu_takeup_ca_fit`, seed 0, 2,000 draws, on the benchmark's headline scope). The change is worked out draw by draw, never as a difference of two middles. The fitted row is a reference, never the headline, and it is never named the widest swing.*

| State | ADU benchmark, middle (likely range) | Fitted upper reference, middle of the draws (likely range) | Paired change against the benchmark (same draws) | Draws above the benchmark |
|---|---|---|---|---|
| Massachusetts | 1,390 (523 to 3,010) | 7,100 (1,210 to 23,000) | +5,750 (+616 to +20,100) | 96% (MC SE 0.4 points) |
| Maine | 108 (40 to 244) | 554 (94 to 1,960) | +452 (+44 to +1,710) | 96% (MC SE 0.4 points) |
| Michigan | 4,150 (1,760 to 8,150) | 21,300 (3,730 to 64,800) | +17,000 (+1,820 to +57,300) | 96% (MC SE 0.4 points) |
| North Carolina | 3,440 (1,440 to 6,880) | 17,600 (3,030 to 55,400) | +14,100 (+1,450 to +48,100) | 96% (MC SE 0.4 points) |
| Ohio | 4,120 (1,780 to 8,120) | 21,300 (3,690 to 65,300) | +17,200 (+1,790 to +57,600) | 96% (MC SE 0.4 points) |
| Oregon | 958 (381 to 2,030) | 4,970 (839 to 15,900) | +3,980 (+425 to +14,000) | 96% (MC SE 0.4 points) |
| Pennsylvania | 4,570 (1,970 to 9,030) | 24,100 (4,180 to 73,500) | +19,200 (+1,990 to +64,300) | 96% (MC SE 0.4 points) |
| Vermont | 103 (41 to 222) | 533 (92 to 1,710) | +428 (+44 to +1,500) | 96% (MC SE 0.4 points) |
| Washington | 2,640 (985 to 5,570) | 13,400 (2,320 to 43,900) | +10,700 (+1,130 to +38,300) | 96% (MC SE 0.4 points) |
| Wyoming | 212 (91 to 415) | 1,100 (191 to 3,340) | +884 (+90 to +2,940) | 96% (MC SE 0.4 points) |
<!-- /generated: takeup_fit_states -->

The fitted row adds more ADUs than the benchmark in most draws. That is what an upper
reference should do: California pairs strong state ADU law with very high rents, and few
states have both.

## Missing middle: the six-city panel

**What was measured.** Six places let owners build 2 to 4 homes on single-family lots:
Minneapolis, Saint Paul, Portland, Raleigh, Spokane and Arlington County. The project's
pre-registered panel compares their permits for 2-4 unit buildings, per 1,000 homes a year,
before and after the change, against comparison cities that did not change. The pooled change
is close to zero, and its 90% interval includes zero, on both comparison pools.

**What was bounded, not measured.** The record counts homes per 1,000 existing homes. The
tool needs a yearly rate per feasible lot. The pre-registered bridge is

rate = change per 1,000 homes ÷ (1,000 × feasible single-family lots per home × homes per building).

The feasible lots per home in the six cities are not measured, so they are bounded: at most 1
(every home a feasible lot), at least the tool's own figure for Pennsylvania's urban tracts
(the 10th percentile of its draws). Homes per 2-4 unit building: 3 for the middle, 2 for the
top. The low is 0, because a reform cannot unbuild homes.

<!-- generated: takeup_fit_mm -->
*Generated from `assumptions/calibration/takeup_fit.yaml` (written by `visionhousing validate-takeup`; rules fixed in advance in block `takeup_fit_mm`, fingerprint `7a8676380487`).*

|  | Value |
|---|---|
| Change in 2-4 unit permits per 1,000 homes a year, original pool (81 offices, as pre-registered), audited treatment dates (used) | +0.004 (-0.25 to +0.27) |
| Same, current pool (68 offices, update), audited treatment dates (printed, not used) | -0.025 (-0.31 to +0.22) |
| Feasible single-family lots per home, bounded, not measured (bottom / middle / top) | 0.000001 / 0.00103 / 1 |
| What the pre-registered bridge gives per feasible lot a year (not used: evidence only) | 0 to 125, central value 0.00142 (pert) |
| Benchmark rate, unchanged (`missing_middle.redevelopment_hazard_annual`) | 0.0005 to 0.01, central value 0.003 (judgement) |
| The benchmark in the record's own units: new homes in 2-6 unit buildings per 1,000 existing homes a year, Pennsylvania (middle of the draws, 10th to 90th percentile) | 0.0239 (0.00511 to 0.0821) |

*Use: evidence only. As registered, the missing-middle bridge breaks. Its bottom bound of feasible lots per home is close to zero (about 1 in 940,000), so the top of the range would be 125 a year: impossible for a yearly share, which cannot pass 1. The record itself says permits for these buildings did not rise measurably. So the fit is kept as evidence only: no ledger entry and no variant. The method page shows the bridge table and the record in its own units instead.*

- Measured: the change in permits for 2-4 unit buildings per 1,000 homes a year after six local reforms, against comparison cities (pooled, 90% interval).
- Bounded, not measured: feasible single-family lots per existing home in the six cities. Top bound 1; bottom bound close to zero, about 1 in 940,000 (the tool's own Pennsylvania urban tracts, 10th percentile of its draws); middle 0.00103.
- Homes per 2-4 unit building: 3 for the middle, 2 for the top of the range.
- Yearly rate = change per 1,000 homes / (1,000 x lots per home x homes per building); never below 0.
- Five- and six-unit buildings fall in the survey's 5+ class, which large buildings dominate, so they are not counted here.

Each place on its own (for reading only; none is a variant):

| Place | Change per 1,000 homes a year | 90% interval |
|---|---|---|
| Minneapolis | -0.159 | -0.80 to +0.27 |
| Saint Paul | +0.157 | -1.06 to +0.81 |
| Raleigh | +0.007 | -0.73 to +0.69 |
| Portland | -0.389 | -1.12 to +0.29 |
| Arlington County | -0.185 | -1.40 to +0.47 |
| Spokane | +0.597 | -0.28 to +1.51 |
<!-- /generated: takeup_fit_mm -->

**Why it is evidence only.** The tool finds very few feasible missing-middle lots in
Pennsylvania's urban tracts. Dividing the top of a wide interval by a very small number gives
a very large top. So an alternative built from this bridge would show *more* missing middle
than the benchmark in most draws, while the record says permits did not rise. That would
mislead. The record is shown instead, in its own units, beside the benchmark.

**What a pooled effect of about zero means.**

- In six cities that allowed 2 to 4 homes on single-family lots, permits for those buildings
  did not rise measurably in the first five years.
- In the record's own units, the benchmark's pace sits inside the six cities' interval (the
  last row of the first table). The benchmark does not contradict the record. The record is
  too wide to tell the benchmark from zero.
- The benchmark stays the headline, for three stated reasons. First, the Challenge benchmark
  is more permissive than most of the six (up to six homes, three storeys, setbacks not
  binding). Second, the permit survey counts townhouses as one-unit buildings, so some middle
  housing is missed. Third, the record is six cities and at most five years, 2020 to 2025.
- So the honest reading is the judgement and the record shown side by side. The tool does
  not pick a winner.

## Limits

- Both bridges lean on bounds, not on a measurement. Bounds, not a point, set the low and the
  high, and every bound is printed.
- California and the six cities are not the states in this tool. Rents, land prices, lot
  sizes and local rules differ.
- The reports count attached and converted ADUs and junior ADUs too. The tool applies
  take-up to all ADU work types and then splits them, so California's all-ADU rate is on the
  same scope as the take-up it stands in for; the headline then shows its detached part, as it
  does for the benchmark.
- The tool's eligible lots include attached single-family homes; California's denominator
  counts detached homes only.
- One period of homes (American Community Survey 2020-2024) is used for every year.
  Unincorporated county areas are left out; they have no place rate.
- The six-city panel has one reformed place per case. Its interval reflects how much ordinary
  cities move, not a sample of many reforms. Five- and six-unit buildings fall in the permit
  survey's 5+ class, which large buildings dominate, so they are not counted.
- A version adjusted for local home values was planned and not built: it needs place-level
  home values for California that are not in this build, and a per-state input the engine
  does not take.

Code: [`docs/modules/validation_takeup.md`](../modules/validation_takeup.md).
