# Restatement of the results published on 2026-11-26

Several method fixes and data rebuilds changed numbers first published on
2026-11-26. They are restated once, together, in this document. Every changed number
has a row here: the published value, the restated value, and the cause.

## How to read the table

- Every number is a likely range: the middle value (P50) and, in brackets, the low
  (P10) and high (P90) ends over 2,000 model draws, seed 0.
- "Published" is the value in the static files of 2026-11-26, read from the commit
  that published them (named in the table's title). A record that edition did not
  have reads "not published". "Restated" is the value the tool shows now, with the run
  id of the saved run it is shown from. Each carries its run id (state, result, the code, data and
  assumptions fingerprints, seed, draws), so it can be run again.
- The restatement first ran the old settings on the old data packs ("reproduce"),
  then turned the changes on one group at a time, in a fixed order: the as-of date,
  the baseline rule, the rebuilt data packs, the ADU headline scope. Every run shares
  the same draws, so a step's effect is the difference inside each draw, summarised
  afterwards. Ranges are never subtracted.
- Some changes kept no old setting. They are in every step. Where they move a row,
  the published value and the reproduced value differ, and the row names them; their
  size is that difference. The cause lines say how each was measured when it landed.
- A step's effect is listed only when it reaches half a home at the low end, the
  middle or the high end; effects print at three significant figures, homes whole.
- The Published and Restated cells keep the engine's own figures (two decimals for
  small counts), not the three-figure rounding the screens use, so each cell can be
  matched to its saved run record to the last printed place.
- A named-variant row names the causes measured on its own benchmark (the variant is
  paired with it draw by draw) and any cause written for that row. Where nothing was
  measured on the row, the cell says so and lists the causes that can reach it.
- Before the table was written, the restatement checked that every difference between
  the published and the reproduced values is explained by a listed cause.

The table and the cause lines below are written by `scripts/gen_docs_tables.py` from
`docs/restatement_2026-12.json` (written by `scripts/restatement.py --step table`) and
`assumptions/restatement_causes.yaml`. `make docs` fails if they are out of date.

<!-- generated: restatement_table -->
## Restatement: published 2026-11-26 (commit 744ec57) -> restated

### VT

| Row | Published | Restated | % of baseline | Causes |
|---|---|---|---|---|
| baseline | 12,243 (5,110 to 17,665) units<br>`VT/baseline/7f1ecb48147c.a4f758065678.e286f2181232/seed-0/draws-2000` | 12,340 (5,481 to 17,656) units<br>`VT/baseline/fdbb9d9418ff.619e1571731d.5e5ce8208815/seed-0/draws-2000` |  | baseline rule re-selected on the shipped range: 97 (−9 to 371) units |
| adu | 173.44 (69.09 to 371.46) units<br>`VT/adu/7f1ecb48147c.a4f758065678.e286f2181232/seed-0/draws-2000` | 102.96 (40.72 to 222.04) units<br>`VT/adu/fdbb9d9418ff.619e1571731d.5e5ce8208815/seed-0/draws-2000` | 1.54 (0.58 to 4.33) % of baseline -> 0.912 (0.336 to 2.48) % of baseline | ADU headline on the permit survey's scope: −68 (−157 to −27) units |
| missing_middle | 4.36 (1.17 to 16.86) units<br>`VT/missing_middle/7f1ecb48147c.a4f758065678.e286f2181232/seed-0/draws-2000` | 4.36 (1.17 to 16.86) units<br>`VT/missing_middle/fdbb9d9418ff.619e1571731d.5e5ce8208815/seed-0/draws-2000` | 0.0398 (0.00938 to 0.185) % of baseline -> 0.039 (0.00927 to 0.179) % of baseline | unchanged |
| tod | 0 (0 to 0) units<br>`VT/tod/7f1ecb48147c.a4f758065678.e286f2181232/seed-0/draws-2000` | 0 (0 to 0) units<br>`VT/tod/fdbb9d9418ff.619e1571731d.5e5ce8208815/seed-0/draws-2000` | 0 (0 to 0) % of baseline -> 0 (0 to 0) % of baseline | unchanged |
| parking | 82.5 (33.63 to 166.41) units<br>`VT/parking/7f1ecb48147c.a4f758065678.e286f2181232/seed-0/draws-2000` | 70.98 (30.08 to 143.4) units<br>`VT/parking/fdbb9d9418ff.619e1571731d.5e5ce8208815/seed-0/draws-2000` | 0.753 (0.428 to 1.18) % of baseline -> 0.638 (0.365 to 1.02) % of baseline | baseline rule re-selected on the shipped range: 3 (2 to 5) units; also fee and parking ramps |
| fees | 483.18 (182.69 to 1,026) units<br>`VT/fees/7f1ecb48147c.a4f758065678.e286f2181232/seed-0/draws-2000` | 441.16 (173.9 to 916.5) units<br>`VT/fees/fdbb9d9418ff.619e1571731d.5e5ce8208815/seed-0/draws-2000` | 4.56 (2.16 to 7.94) % of baseline -> 4.07 (1.94 to 7.12) % of baseline | baseline rule re-selected on the shipped range: 5 (under 1 to 18) units; also fee and parking ramps |
| package | 813.24 (424.98 to 1,450) units<br>`VT/package/7f1ecb48147c.a4f758065678.e286f2181232/seed-0/draws-2000` | 663.32 (340.27 to 1,205) units<br>`VT/package/fdbb9d9418ff.619e1571731d.5e5ce8208815/seed-0/draws-2000` | 7.52 (4.52 to 12.12) % of baseline -> 6.13 (3.58 to 9.66) % of baseline | baseline rule re-selected on the shipped range: 9 (4 to 22) units; ADU headline on the permit survey's scope: −70 (−162 to −28) units; also fee and parking ramps, package interactions read per draw, package counts missing-middle homes in transit areas once (bug fix) |

Named variants (Alternatives rows):

| Reform | Variant | Published | Restated | Paired difference | Causes |
|---|---|---|---|---|---|
| adu | adu_finance_budget | 348 (143 to 625) | 203 (82 to 375) | +159 (+57 to +282) -> +93 (+32 to +170) | ADU headline on the permit survey's scope |
| adu | adu_finance_budget_loan | 287 (118 to 547) | 169 (69 to 326) | +103 (+34 to +201) -> +61 (+20 to +122) | ADU headline on the permit survey's scope |
| adu | adu_timing_conserved | 183 (73 to 392) | 109 (43 to 232) | +8 (+3 to +20) -> +5 (+2 to +12) | ADU headline on the permit survey's scope |
| adu | adu_timing_reliable | 187 (74 to 401) | 111 (44 to 239) | +12 (+5 to +30) -> +7 (+3 to +18) | ADU headline on the permit survey's scope |
| adu | adu_hazard_reference | 170 (68 to 362) | 101 (40 to 217) | −3 (−10 to −0.89) -> −2 (−6 to −under 1) | ADU headline on the permit survey's scope |
| adu | census_comparable | 103 (41 to 222) | now the headline | −68 (−157 to −27) ->  | ADU headline on the permit survey's scope |
| adu | adu_financing_tight | 159 (64 to 343) | 94 (37 to 202) | −12 (−44 to −0.46) -> −8 (−25 to −2) | ADU headline on the permit survey's scope |
| adu | adu_financing_easy | 176 (71 to 384) | 105 (42 to 226) | +3 (−9 to +22) -> +2 (−3 to +11) | ADU headline on the permit survey's scope |
| adu | adu_full_installed_cost | 152 (62 to 324) | 90 (36 to 190) | −19 (−59 to −5) -> −11 (−36 to −3) | ADU headline on the permit survey's scope |
| adu | adu_financing_access | 318 (126 to 772) | 189 (71 to 444) | +133 (+32 to +407) -> +79 (+19 to +243) | ADU headline on the permit survey's scope |
| adu | adu_both | 341 (135 to 815) | 202 (76 to 477) | +156 (+43 to +466) -> +93 (+25 to +277) | ADU headline on the permit survey's scope |
| adu | capacity_screen | 144 (58 to 316) | 86 (34 to 186) | −28 (−62 to −11) -> −17 (−37 to −7) | ADU headline on the permit survey's scope |
| adu | market_choice | 174 (69 to 372) | 103 (41 to 225) | +0.84 (−4 to +7) -> +under 1 (−1 to +5) | ADU headline on the permit survey's scope |
| adu | market_choice_capacity | 127 (41 to 334) | 78 (19 to 202) | −2 (−142 to +5) -> −under 1 (−87 to +3) | ADU headline on the permit survey's scope |
| adu | correlated_stress | 175 (70 to 419) | 104 (41 to 250) | −0.62 (−97 to +141) -> −under 1 (−58 to +83) | ADU headline on the permit survey's scope |
| adu | adu_takeup_ca_fit | not published | 533 (92 to 1,710) |  -> +428 (+44 to +1,500) |  |
| adu | adu_readings_by_municipality | not published | 111 (43 to 236) |  -> +5 (−under 1 to +19) | municipal ADU readings by tract (named variant), owner-occupancy conditions void from 2026-07-01 (Vermont) |
| adu | adu_all_work_types | not published | 173 (69 to 371) |  -> +68 (+27 to +157) | ADU headline on the permit survey's scope |
| adu | adu_with_attached | not published | 138 (55 to 298) |  -> +33 (+13 to +78) | ADU headline on the permit survey's scope |
| adu | adu_cost_all_in | not published | 151 (58 to 337) |  -> +45 (+15 to +125) |  |
| missing_middle | missing_middle_prototype_choice | 32 (10 to 114) | 32 (10 to 114) | +26 (+8 to +98) -> +26 (+8 to +97) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | vt_missing_middle_town_bylaws | 4 (1 to 17) | 4 (1 to 16) | 0 (0 to 0) -> −under 1 (−under 1 to 0) | as-of date 2026-11-24 -> 2026-12-15 |
| missing_middle | capacity_screen | 4 (1 to 14) | 4 (1 to 14) | −0.44 (−3 to −0.086) -> −under 1 (−3 to −under 1) | display rounding, no record changed |
| missing_middle | market_choice | 47 (14 to 241) | 38 (12 to 171) | +41 (+12 to +218) -> +33 (+10 to +147) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | market_choice_capacity | 30 (3 to 169) | 23 (under 1 to 120) | +25 (−0.21 to +147) -> +19 (−2 to +101) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | correlated_stress | 4 (0.88 to 26) | 4 (under 1 to 26) | +0.076 (−8 to +16) -> +under 1 (−8 to +16) | display rounding, no record changed |
| missing_middle | sf_only_state_floor | not published | 6 (2 to 22) |  -> +1 (+under 1 to +5) |  |
| tod | tod_network_half_mile | 0 (0 to 0) | 0 (0 to 0) | 0 (0 to 0) -> 0 (0 to 0) |  |
| tod | tod_network_quarter_mile | 0 (0 to 0) | 0 (0 to 0) | 0 (0 to 0) -> 0 (0 to 0) |  |
| tod | tod_network_three_quarter_mile | 0 (0 to 0) | 0 (0 to 0) | 0 (0 to 0) -> 0 (0 to 0) |  |
| tod | tod_lowrise | 0 (0 to 51) | 0 (0 to 51) | 0 (0 to +49) -> 0 (0 to +51) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark |
| tod | capacity_screen | 0 (0 to 0) | 0 (0 to 0) | 0 (0 to 0) -> 0 (0 to 0) |  |
| tod | market_choice | 0 (0 to 0) | 0 (0 to 0) | 0 (0 to 0) -> 0 (0 to 0) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark |
| tod | market_choice_capacity | 0 (0 to 0) | 0 (0 to 0) | 0 (0 to 0) -> 0 (0 to 0) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark |
| tod | correlated_stress | 0 (0 to 0) | 0 (0 to 0) | 0 (0 to 0) -> 0 (0 to 0) |  |
| tod | tod_fee_into_proforma | not published | 0 (0 to 0) |  -> 0 (0 to 0) |  |
| parking | parking_verified_minimums | 82 (34 to 166) | 71 (30 to 143) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | vt_parking_town_bylaws | 82 (34 to 166) | 26 (11 to 55) | −0.7 (−3 to +2) -> −44 (−89 to −19) | fee and parking ramps, baseline rule re-selected on the shipped range, as-of date 2026-11-24 -> 2026-12-15 |
| parking | parking_voluntary_floor | 156 (60 to 339) | 134 (54 to 284) | +71 (+14 to +186) -> +61 (+13 to +158) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | parking_provided_spaces | 141 (50 to 328) | 121 (45 to 279) | +60 (−4 to +181) -> +52 (−4 to +154) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | parking_no_response | 0 (0 to 0) | 0 (0 to 0) | −82 (−166 to −34) -> −71 (−143 to −30) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | parking_all_surface | 53 (21 to 111) | 46 (18 to 95) | −26 (−65 to −10) -> −23 (−56 to −9) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | parking_all_structured | 153 (60 to 326) | 131 (54 to 278) | +67 (+24 to +175) -> +58 (+21 to +147) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | capacity_screen | 77 (31 to 156) | 66 (28 to 134) | −5 (−13 to −1) -> −4 (−11 to −1) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | market_choice | 82 (34 to 166) | 71 (30 to 143) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | market_choice_capacity | 45 (11 to 111) | 39 (9 to 95) | 0 (−130 to 0) -> 0 (−113 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | correlated_stress | 83 (34 to 153) | 71 (30 to 133) | −2 (−66 to +62) -> −under 1 (−56 to +51) | fee and parking ramps, baseline rule re-selected on the shipped range |
| parking | vt_parking_cap | not published | 54 (23 to 108) |  -> −16 (−37 to −6) |  |
| fees | fees_funded_backfill | 483 (183 to 1,030) | 441 (174 to 917) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_delayed_capacity | 412 (156 to 887) | 374 (148 to 796) | −69 (−166 to −24) -> −62 (−149 to −22) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_deferral | 85 (32 to 200) | 78 (30 to 177) | −397 (−848 to −147) -> −361 (−762 to −140) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | capacity_screen | 445 (168 to 934) | 405 (159 to 838) | −35 (−107 to −9) -> −32 (−97 to −9) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | market_choice | 483 (183 to 1,030) | 441 (174 to 917) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | market_choice_capacity | 305 (111 to 696) | 295 (87 to 654) | 0 (−653 to 0) -> 0 (−575 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | correlated_stress | 476 (194 to 1,040) | 434 (179 to 958) | −6 (−400 to +389) -> +under 1 (−352 to +344) | fee and parking ramps, baseline rule re-selected on the shipped range |

Ranking pairs:

- fees over adu: Development fee reduction adds more homes than Accessory dwelling units in 86% of the modeled draws (Monte Carlo standard error 0.8 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Accessory dwelling units in 94% of the modeled draws (give or take 0.5 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
  - Other scope, restated: Development fee reduction adds more homes than Accessory dwelling units in 89% of the modeled draws (give or take 0.7 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too); the likely ranges overlap.
  - Other scope, restated: Development fee reduction adds more homes than Accessory dwelling units in 84% of the modeled draws (give or take 0.8 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU); the likely ranges overlap.
- fees over parking: Development fee reduction adds more homes than Parking requirement reduction in 100.0% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Parking requirement reduction in 100.0% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- fees over missing_middle: Development fee reduction adds more homes than Missing middle in 99.9% of the modeled draws (Monte Carlo standard error 0.1 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Missing middle in 99.9% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- fees over tod: Development fee reduction adds more homes than Transit-oriented density in 100% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Transit-oriented density in 100% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- adu over parking: Accessory dwelling units adds more homes than Parking requirement reduction in 80% of the modeled draws (Monte Carlo standard error 0.9 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Parking requirement reduction in 67% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
  - Other scope, restated: Accessory dwelling units adds more homes than Parking requirement reduction in 77% of the modeled draws (give or take 0.9 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too); the likely ranges overlap.
  - Other scope, restated: Accessory dwelling units adds more homes than Parking requirement reduction in 84% of the modeled draws (give or take 0.8 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU); the likely ranges overlap.
- adu over missing_middle: Accessory dwelling units adds more homes than Missing middle in 99.2% of the modeled draws (Monte Carlo standard error 0.2 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Missing middle in 98.0% of the modeled draws (give or take 0.3 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Missing middle in 98.8% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Accessory dwelling units adds more homes than Missing middle in 99.2% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- adu over tod: Accessory dwelling units adds more homes than Transit-oriented density in 99.9% of the modeled draws (Monte Carlo standard error 0.1 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Transit-oriented density in 99.9% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Transit-oriented density in 99.9% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Accessory dwelling units adds more homes than Transit-oriented density in 99.9% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- parking over missing_middle: Parking requirement reduction adds more homes than Missing middle in 97.8% of the modeled draws (Monte Carlo standard error 0.3 percentage points, 2,000 draws). -> Parking requirement reduction adds more homes than Missing middle in 97.1% of the modeled draws (give or take 0.4 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- parking over tod: Parking requirement reduction adds more homes than Transit-oriented density in 99.8% of the modeled draws (Monte Carlo standard error 0.1 percentage points, 2,000 draws). -> Parking requirement reduction adds more homes than Transit-oriented density in 99.8% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- missing_middle over tod: Missing middle adds more homes than Transit-oriented density in 98.0% of the modeled draws (Monte Carlo standard error 0.3 percentage points, 2,000 draws). -> Missing middle adds more homes than Transit-oriented density in 98.0% of the modeled draws (give or take 0.3 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).

Budget grid, $20 million and $25,000 awards, with the law change:

- added: not published -> 202.75 (82.16 to 375.2) units
- program_added_comparable: not published -> 96.25 (32.94 to 175.46) units
- cost_per_added_comparable: not published -> 161,618 (109,893 to 245,851) $/unit
- cost_per_added_unit: not published -> 161,618 (109,893 to 245,851) $/unit

### MA

| Row | Published | Restated | % of baseline | Causes |
|---|---|---|---|---|
| baseline | 66,715 (30,812 to 114,793) units<br>`MA/baseline/7f1ecb48147c.54020b606237.43a888e34e4b/seed-0/draws-2000` | 66,715 (29,911 to 114,793) units<br>`MA/baseline/fdbb9d9418ff.956beb84a763.332f15e1ecbd/seed-0/draws-2000` |  | baseline rule re-selected on the shipped range: −under 1 (−901 to 0) units |
| adu | 2,365 (913.9 to 4,977) units<br>`MA/adu/7f1ecb48147c.54020b606237.43a888e34e4b/seed-0/draws-2000` | 1,385 (523.46 to 3,009) units<br>`MA/adu/fdbb9d9418ff.956beb84a763.332f15e1ecbd/seed-0/draws-2000` | 3.58 (1.26 to 10.02) % of baseline -> 2.16 (0.725 to 6.17) % of baseline | ADU headline on the permit survey's scope: −950 (−2,100 to −355) units |
| missing_middle | 656.21 (77.97 to 2,613) units<br>`MA/missing_middle/7f1ecb48147c.54020b606237.43a888e34e4b/seed-0/draws-2000` | 656.21 (77.97 to 2,613) units<br>`MA/missing_middle/fdbb9d9418ff.956beb84a763.332f15e1ecbd/seed-0/draws-2000` | 0.984 (0.121 to 4.73) % of baseline -> 0.996 (0.121 to 4.81) % of baseline | unchanged |
| tod | 1,155 (3.5 to 3,903) units<br>`MA/tod/7f1ecb48147c.54020b606237.43a888e34e4b/seed-0/draws-2000` | 1,155 (3.5 to 3,892) units<br>`MA/tod/fdbb9d9418ff.956beb84a763.332f15e1ecbd/seed-0/draws-2000` | 1.85 (0.0051 to 6.35) % of baseline -> 1.86 (0.00519 to 6.37) % of baseline | baseline rule re-selected on the shipped range: 0 (−18 to 0) units |
| parking | 1,424 (598.37 to 3,074) units<br>`MA/parking/7f1ecb48147c.54020b606237.43a888e34e4b/seed-0/draws-2000` | 1,167 (479.95 to 2,516) units<br>`MA/parking/fdbb9d9418ff.956beb84a763.332f15e1ecbd/seed-0/draws-2000` | 2.23 (1.3 to 3.53) % of baseline -> 1.82 (1.07 to 2.89) % of baseline | baseline rule re-selected on the shipped range: −under 1 (−16 to 0) units; newly paired transit schedules: 66 (27 to 149) units; also fee and parking ramps, stale stops no longer major (parking) |
| fees | 2,082 (805.87 to 4,672) units<br>`MA/fees/7f1ecb48147c.54020b606237.43a888e34e4b/seed-0/draws-2000` | 1,845 (705.64 to 4,182) units<br>`MA/fees/fdbb9d9418ff.956beb84a763.332f15e1ecbd/seed-0/draws-2000` | 3.36 (1.6 to 5.89) % of baseline -> 3.01 (1.44 to 5.29) % of baseline | baseline rule re-selected on the shipped range: −under 1 (−30 to 0) units; also fee and parking ramps |
| package | 9,755 (5,551 to 15,485) units<br>`MA/package/7f1ecb48147c.54020b606237.43a888e34e4b/seed-0/draws-2000` | 7,727 (4,224 to 12,665) units<br>`MA/package/fdbb9d9418ff.956beb84a763.332f15e1ecbd/seed-0/draws-2000` | 14.56 (8.82 to 26.49) % of baseline -> 11.71 (7.02 to 20.76) % of baseline | baseline rule re-selected on the shipped range: −under 1 (−64 to 0) units; newly paired transit schedules, stale stops no longer major (transit columns), small data fixes: 66 (27 to 149) units; ADU headline on the permit survey's scope: −982 (−2,160 to −367) units; also fee and parking ramps, package interactions read per draw, stale stops no longer major (parking), package counts missing-middle homes in transit areas once (bug fix) |

Named variants (Alternatives rows):

| Reform | Variant | Published | Restated | Paired difference | Causes |
|---|---|---|---|---|---|
| adu | adu_finance_budget | 2,570 (1,180 to 5,080) | 1,520 (679 to 3,080) | +206 (+103 to +288) -> +121 (+59 to +175) | ADU headline on the permit survey's scope |
| adu | adu_finance_budget_loan | 2,490 (1,090 to 5,010) | 1,470 (634 to 3,040) | +135 (+29 to +214) -> +78 (+17 to +129) | ADU headline on the permit survey's scope |
| adu | adu_timing_conserved | 2,500 (970 to 5,230) | 1,470 (554 to 3,140) | +114 (+36 to +280) -> +66 (+21 to +164) | ADU headline on the permit survey's scope |
| adu | adu_timing_reliable | 2,550 (979 to 5,380) | 1,490 (564 to 3,220) | +167 (+60 to +414) -> +100 (+34 to +245) | ADU headline on the permit survey's scope |
| adu | adu_hazard_reference | 2,330 (901 to 4,820) | 1,360 (515 to 2,930) | −47 (−132 to −12) -> −27 (−80 to −7) | ADU headline on the permit survey's scope |
| adu | ma_adu_state_floor | 4,290 (1,720 to 9,080) | 2,550 (993 to 5,380) | +1,870 (+645 to +4,290) -> +1,110 (+380 to +2,560) | ADU headline on the permit survey's scope |
| adu | census_comparable | 1,390 (523 to 3,010) | now the headline | −950 (−2,100 to −355) ->  | ADU headline on the permit survey's scope |
| adu | adu_financing_tight | 2,080 (791 to 4,540) | 1,220 (444 to 2,640) | −261 (−717 to −13) -> −167 (−347 to −60) | ADU headline on the permit survey's scope |
| adu | adu_financing_easy | 2,470 (955 to 5,160) | 1,430 (558 to 3,060) | +59 (−162 to +356) -> +36 (−62 to +175) | ADU headline on the permit survey's scope |
| adu | adu_full_installed_cost | 1,940 (739 to 4,210) | 1,140 (424 to 2,500) | −418 (−879 to −132) -> −248 (−506 to −96) | ADU headline on the permit survey's scope |
| adu | adu_financing_access | 4,480 (1,700 to 10,400) | 2,640 (970 to 6,170) | +1,950 (+459 to +5,960) -> +1,140 (+269 to +3,580) | ADU headline on the permit survey's scope |
| adu | adu_both | 4,830 (1,800 to 11,200) | 2,850 (1,050 to 6,630) | +2,270 (+633 to +6,670) -> +1,340 (+369 to +4,000) | ADU headline on the permit survey's scope |
| adu | capacity_screen | 1,770 (691 to 3,760) | 1,050 (394 to 2,260) | −586 (−1,300 to −214) -> −341 (−772 to −124) | ADU headline on the permit survey's scope |
| adu | market_choice | 2,170 (821 to 4,610) | 1,280 (485 to 2,800) | −157 (−547 to −5) -> −75 (−279 to +6) | ADU headline on the permit survey's scope |
| adu | market_choice_capacity | 1,750 (469 to 4,270) | 1,070 (288 to 2,580) | −294 (−1,720 to −28) -> −146 (−957 to −6) | ADU headline on the permit survey's scope |
| adu | correlated_stress | 2,380 (836 to 5,630) | 1,400 (476 to 3,360) | −11 (−1,750 to +2,130) -> −6 (−1,020 to +1,230) | ADU headline on the permit survey's scope |
| adu | adu_takeup_ca_fit | not published | 7,100 (1,210 to 23,000) |  -> +5,750 (+616 to +20,100) |  |
| adu | adu_all_work_types | not published | 2,360 (914 to 4,980) |  -> +950 (+355 to +2,100) | ADU headline on the permit survey's scope |
| adu | adu_with_attached | not published | 1,870 (723 to 3,980) |  -> +466 (+172 to +1,080) | ADU headline on the permit survey's scope |
| adu | adu_cost_all_in | not published | 2,130 (899 to 4,250) |  -> +702 (+339 to +1,320) |  |
| missing_middle | missing_middle_prototype_choice | 2,460 (479 to 7,810) | 2,460 (479 to 7,810) | +1,690 (+282 to +5,450) -> +1,690 (+282 to +5,450) |  |
| missing_middle | capacity_screen | 331 (40 to 1,370) | 331 (40 to 1,370) | −316 (−1,280 to −39) -> −316 (−1,280 to −39) |  |
| missing_middle | market_choice | 3,720 (882 to 10,900) | 3,100 (688 to 9,300) | +2,940 (+685 to +8,450) -> +2,300 (+496 to +7,040) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | market_choice_capacity | 2,810 (423 to 9,070) | 2,390 (344 to 7,990) | +2,130 (+88 to +7,110) -> +1,700 (+38 to +5,790) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | correlated_stress | 660 (52 to 3,130) | 660 (53 to 3,130) | +16 (−1,230 to +1,690) -> +16 (−1,230 to +1,690) | display rounding, no record changed |
| tod | tod_ma_acre_share | 876 (3 to 3,330) | 873 (3 to 3,320) | −185 (−681 to 0) -> −183 (−681 to 0) | baseline rule re-selected on the shipped range |
| tod | tod_ma_3a_q_scaled | 1,180 (4 to 3,970) | 1,180 (4 to 3,950) | +7 (+0.002 to +54) -> +7 (+under 1 to +53) | baseline rule re-selected on the shipped range |
| tod | tod_network_half_mile | 1,120 (1 to 3,720) | 1,110 (1 to 3,700) | −41 (−250 to +48) -> −40 (−247 to +48) | baseline rule re-selected on the shipped range |
| tod | tod_network_quarter_mile | 657 (0.35 to 2,560) | 656 (under 1 to 2,540) | −402 (−1,420 to −3) -> −396 (−1,420 to −3) | baseline rule re-selected on the shipped range |
| tod | tod_network_three_quarter_mile | 1,510 (4 to 4,360) | 1,500 (4 to 4,370) | +177 (0 to +757) -> +182 (0 to +755) | baseline rule re-selected on the shipped range |
| tod | tod_lowrise | 2,830 (1,090 to 6,400) | 2,800 (1,080 to 6,370) | +1,420 (+219 to +3,680) -> +1,530 (+395 to +3,300) | baseline rule re-selected on the shipped range |
| tod | capacity_screen | 892 (3 to 2,890) | 885 (3 to 2,890) | −267 (−1,020 to −0.99) -> −266 (−1,020 to −under 1) | baseline rule re-selected on the shipped range |
| tod | market_choice | 1,150 (4 to 3,900) | 1,150 (3 to 3,890) | 0 (0 to 0) -> 0 (0 to 0) | baseline rule re-selected on the shipped range |
| tod | market_choice_capacity | 1,020 (2 to 3,400) | 1,040 (2 to 3,450) | 0 (−583 to 0) -> 0 (−451 to 0) | baseline rule re-selected on the shipped range |
| tod | correlated_stress | 1,180 (0 to 5,060) | 1,170 (0 to 5,060) | 0 (−1,980 to +3,210) -> 0 (−1,980 to +3,210) | baseline rule re-selected on the shipped range |
| tod | tod_fee_into_proforma | not published | 1,380 (35 to 4,300) |  -> +179 (+4 to +538) |  |
| parking | parking_verified_minimums | 1,420 (598 to 3,070) | 1,170 (480 to 2,520) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_voluntary_floor | 2,010 (803 to 4,380) | 1,640 (646 to 3,600) | +552 (+40 to +1,640) -> +448 (+32 to +1,350) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_provided_spaces | 1,960 (785 to 4,330) | 1,610 (627 to 3,540) | +514 (−28 to +1,590) -> +420 (−23 to +1,310) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_no_response | 0 (0 to 0) | 0 (0 to 0) | −1,420 (−3,070 to −598) -> −1,170 (−2,520 to −480) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_all_surface | 805 (334 to 1,770) | 661 (266 to 1,470) | −548 (−1,390 to −208) -> −446 (−1,140 to −168) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_all_structured | 2,120 (885 to 4,570) | 1,730 (715 to 3,800) | +617 (+217 to +1,720) -> +502 (+177 to +1,420) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | capacity_screen | 1,270 (540 to 2,770) | 1,040 (433 to 2,260) | −128 (−363 to −37) -> −106 (−298 to −29) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | market_choice | 1,420 (598 to 3,070) | 1,170 (480 to 2,520) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | market_choice_capacity | 1,240 (592 to 2,400) | 1,020 (473 to 2,010) | 0 (−1,010 to 0) -> 0 (−762 to 0) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | correlated_stress | 1,430 (623 to 2,800) | 1,170 (483 to 2,320) | −14 (−1,290 to +1,170) -> −6 (−1,100 to +1,040) | fee and parking ramps, stale stops no longer major (parking), baseline rule re-selected on the shipped range, newly paired transit schedules |
| fees | fees_funded_backfill | 2,080 (806 to 4,670) | 1,850 (706 to 4,180) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_delayed_capacity | 1,770 (682 to 3,990) | 1,580 (596 to 3,570) | −297 (−750 to −104) -> −265 (−673 to −90) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_deferral | 368 (140 to 907) | 327 (123 to 816) | −1,700 (−3,810 to −651) -> −1,530 (−3,390 to −568) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | capacity_screen | 1,820 (709 to 4,050) | 1,630 (620 to 3,650) | −229 (−723 to −66) -> −202 (−646 to −58) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | market_choice | 2,080 (806 to 4,670) | 1,850 (706 to 4,180) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | market_choice_capacity | 1,640 (691 to 3,510) | 1,470 (619 to 3,230) | 0 (−2,240 to 0) -> 0 (−1,930 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | correlated_stress | 2,040 (859 to 4,700) | 1,820 (735 to 4,300) | −26 (−1,960 to +1,870) -> −8 (−1,820 to +1,780) | fee and parking ramps, baseline rule re-selected on the shipped range |

Ranking pairs:

- fees over adu: Accessory dwelling units adds more homes than Development fee reduction in 54% of the modeled draws (Monte Carlo standard error 1.1 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Accessory dwelling units in 61% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
  - Other scope, restated: Too close to call at the middle: Development fee reduction adds more homes than Accessory dwelling units in 50% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Too close to call at the middle: Development fee reduction adds more homes than Accessory dwelling units in 41% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- fees over parking: Development fee reduction adds more homes than Parking requirement reduction in 78% of the modeled draws (Monte Carlo standard error 0.9 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Parking requirement reduction in 82% of the modeled draws (give or take 0.9 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- fees over tod: Development fee reduction adds more homes than Transit-oriented density in 68% of the modeled draws (Monte Carlo standard error 1.0 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Transit-oriented density in 65% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- fees over missing_middle: Development fee reduction adds more homes than Missing middle in 81% of the modeled draws (Monte Carlo standard error 0.9 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Missing middle in 78% of the modeled draws (give or take 0.9 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- adu over parking: Accessory dwelling units adds more homes than Parking requirement reduction in 71% of the modeled draws (Monte Carlo standard error 1.0 percentage points, 2,000 draws). -> Too close to call at the middle: Accessory dwelling units adds more homes than Parking requirement reduction in 57% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Parking requirement reduction in 69% of the modeled draws (give or take 1.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too); the likely ranges overlap.
  - Other scope, restated: Accessory dwelling units adds more homes than Parking requirement reduction in 78% of the modeled draws (give or take 0.9 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU); the likely ranges overlap.
- adu over tod: Accessory dwelling units adds more homes than Transit-oriented density in 72% of the modeled draws (Monte Carlo standard error 1.0 percentage points, 2,000 draws). -> Too close to call at the middle: Accessory dwelling units adds more homes than Transit-oriented density in 57% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Transit-oriented density in 66% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too); the likely ranges overlap.
  - Other scope, restated: Accessory dwelling units adds more homes than Transit-oriented density in 72% of the modeled draws (give or take 1.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU); the likely ranges overlap.
- adu over missing_middle: Accessory dwelling units adds more homes than Missing middle in 83% of the modeled draws (Monte Carlo standard error 0.8 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Missing middle in 71% of the modeled draws (give or take 1.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
  - Other scope, restated: Accessory dwelling units adds more homes than Missing middle in 78% of the modeled draws (give or take 0.9 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too); the likely ranges overlap.
  - Other scope, restated: Accessory dwelling units adds more homes than Missing middle in 83% of the modeled draws (give or take 0.8 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU); the likely ranges overlap.
- parking over tod: Parking requirement reduction adds more homes than Transit-oriented density in 56% of the modeled draws (Monte Carlo standard error 1.1 percentage points, 2,000 draws). -> Too close to call at the middle: Parking requirement reduction adds more homes than Transit-oriented density in 50% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- parking over missing_middle: Parking requirement reduction adds more homes than Missing middle in 72% of the modeled draws (Monte Carlo standard error 1.0 percentage points, 2,000 draws). -> Parking requirement reduction adds more homes than Missing middle in 66% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- tod over missing_middle: Transit-oriented density adds more homes than Missing middle in 58% of the modeled draws (Monte Carlo standard error 1.1 percentage points, 2,000 draws). -> Too close to call at the middle: Transit-oriented density adds more homes than Missing middle in 58% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).

Budget grid, $20 million and $25,000 awards, with the law change:

- added: not published -> 1,515 (679.24 to 3,081) units
- program_added_comparable: not published -> 153.66 (112.76 to 200.55) units
- cost_per_added_comparable: not published -> 130,152 (99,726 to 176,874) $/unit
- cost_per_added_unit: not published -> 130,152 (99,726 to 176,874) $/unit

### WY

| Row | Published | Restated | % of baseline | Causes |
|---|---|---|---|---|
| baseline | 10,090 (4,934 to 17,764) units<br>`WY/baseline/7f1ecb48147c.83076450364e.8c427f285917/seed-0/draws-2000` | 10,090 (4,860 to 17,764) units<br>`WY/baseline/fdbb9d9418ff.f4c342a3f682.235f4c561cf0/seed-0/draws-2000` |  | baseline rule re-selected on the shipped range: −under 1 (−74 to 0) units |
| adu | 361.86 (158.23 to 699.21) units<br>`WY/adu/7f1ecb48147c.83076450364e.8c427f285917/seed-0/draws-2000` | 211.63 (91.26 to 415.08) units<br>`WY/adu/fdbb9d9418ff.f4c342a3f682.235f4c561cf0/seed-0/draws-2000` | 3.49 (1.34 to 9.34) % of baseline -> 2.07 (0.788 to 5.63) % of baseline | ADU headline on the permit survey's scope: −143 (−298 to −60) units |
| missing_middle | 3.67 (0 to 27.42) units<br>`WY/missing_middle/7f1ecb48147c.83076450364e.8c427f285917/seed-0/draws-2000` | 3.67 (0 to 27.42) units<br>`WY/missing_middle/fdbb9d9418ff.f4c342a3f682.235f4c561cf0/seed-0/draws-2000` | 0.0362 (0 to 0.308) % of baseline -> 0.0363 (0 to 0.309) % of baseline | unchanged |
| tod | 0 (0 to 0) units<br>`WY/tod/7f1ecb48147c.83076450364e.8c427f285917/seed-0/draws-2000` | 0 (0 to 0) units<br>`WY/tod/fdbb9d9418ff.f4c342a3f682.235f4c561cf0/seed-0/draws-2000` | 0 (0 to 0) % of baseline -> 0 (0 to 0) % of baseline | status not measured -> measured: newly paired transit schedules |
| parking | 21.18 (8.35 to 48.05) units<br>`WY/parking/7f1ecb48147c.83076450364e.8c427f285917/seed-0/draws-2000` | 22.87 (9.36 to 50.81) units<br>`WY/parking/fdbb9d9418ff.f4c342a3f682.235f4c561cf0/seed-0/draws-2000` | 0.22 (0.105 to 0.385) % of baseline -> 0.237 (0.125 to 0.385) % of baseline | newly paired transit schedules: 5 (2 to 12) units; also fee and parking ramps |
| fees | 380.1 (148.51 to 835.12) units<br>`WY/fees/7f1ecb48147c.83076450364e.8c427f285917/seed-0/draws-2000` | 336.59 (132.64 to 755.17) units<br>`WY/fees/fdbb9d9418ff.f4c342a3f682.235f4c561cf0/seed-0/draws-2000` | 3.99 (1.88 to 6.89) % of baseline -> 3.54 (1.68 to 6.12) % of baseline | baseline rule re-selected on the shipped range: −under 1 (−3 to 0) units; also fee and parking ramps |
| package | 857.47 (479.65 to 1,415) units<br>`WY/package/7f1ecb48147c.83076450364e.8c427f285917/seed-0/draws-2000` | 645.54 (349.48 to 1,109) units<br>`WY/package/fdbb9d9418ff.f4c342a3f682.235f4c561cf0/seed-0/draws-2000` | 8.5 (4.86 to 14.67) % of baseline -> 6.51 (3.74 to 10.63) % of baseline | baseline rule re-selected on the shipped range: −under 1 (−3 to 0) units; newly paired transit schedules: 5 (2 to 12) units; ADU headline on the permit survey's scope: −145 (−304 to −61) units; also fee and parking ramps, package interactions read per draw, package counts missing-middle homes in transit areas once (bug fix) |

Named variants (Alternatives rows):

| Reform | Variant | Published | Restated | Paired difference | Causes |
|---|---|---|---|---|---|
| adu | adu_finance_budget | 455 (199 to 876) | 269 (115 to 522) | +82 (+28 to +191) -> +49 (+16 to +115) | ADU headline on the permit survey's scope |
| adu | adu_finance_budget_loan | 427 (188 to 832) | 251 (108 to 493) | +58 (+19 to +140) -> +34 (+11 to +84) | ADU headline on the permit survey's scope |
| adu | adu_timing_conserved | 380 (167 to 733) | 224 (97 to 433) | +16 (+6 to +39) -> +10 (+4 to +23) | ADU headline on the permit survey's scope |
| adu | adu_timing_reliable | 388 (169 to 753) | 229 (98 to 447) | +25 (+10 to +58) -> +15 (+6 to +35) | ADU headline on the permit survey's scope |
| adu | adu_hazard_reference | 355 (155 to 682) | 208 (90 to 404) | −7 (−19 to −2) -> −4 (−11 to −1) | ADU headline on the permit survey's scope |
| adu | wy_adu_local |  |  |  |  |
| adu | census_comparable | 212 (91 to 415) | now the headline | −143 (−298 to −60) ->  | ADU headline on the permit survey's scope |
| adu | adu_financing_tight | 341 (147 to 663) | 200 (86 to 392) | −16 (−56 to −0.66) -> −11 (−29 to −2) | ADU headline on the permit survey's scope |
| adu | adu_financing_easy | 368 (161 to 715) | 216 (93 to 424) | +3 (−11 to +28) -> +2 (−4 to +14) | ADU headline on the permit survey's scope |
| adu | adu_full_installed_cost | 332 (144 to 650) | 194 (83 to 386) | −27 (−74 to −5) -> −16 (−43 to −4) | ADU headline on the permit survey's scope |
| adu | adu_financing_access | 635 (267 to 1,360) | 381 (153 to 805) | +253 (+66 to +714) -> +147 (+40 to +423) | ADU headline on the permit survey's scope |
| adu | adu_both | 683 (288 to 1,450) | 408 (165 to 875) | +299 (+92 to +808) -> +175 (+53 to +484) | ADU headline on the permit survey's scope |
| adu | capacity_screen | 294 (129 to 584) | 173 (75 to 344) | −62 (−130 to −25) -> −37 (−76 to −15) | ADU headline on the permit survey's scope |
| adu | market_choice | 363 (159 to 703) | 213 (92 to 419) | +1 (−7 to +10) -> +under 1 (−3 to +6) | ADU headline on the permit survey's scope |
| adu | market_choice_capacity | 324 (128 to 661) | 191 (79 to 386) | −3 (−125 to +7) -> −5 (−76 to +4) | ADU headline on the permit survey's scope |
| adu | correlated_stress | 360 (160 to 759) | 212 (93 to 453) | −0.55 (−138 to +178) -> −under 1 (−81 to +106) | ADU headline on the permit survey's scope |
| adu | adu_takeup_ca_fit | not published | 1,100 (191 to 3,340) |  -> +884 (+90 to +2,940) |  |
| adu | adu_all_work_types | not published | 362 (158 to 699) |  -> +143 (+60 to +298) | ADU headline on the permit survey's scope |
| adu | adu_with_attached | not published | 286 (126 to 558) |  -> +70 (+29 to +148) | ADU headline on the permit survey's scope |
| adu | adu_cost_all_in | not published | 274 (118 to 539) |  -> +58 (+22 to +145) |  |
| missing_middle | missing_middle_prototype_choice | 17 (0.67 to 95) | 17 (under 1 to 95) | +13 (+0.24 to +71) -> +13 (+under 1 to +71) | display rounding, no record changed |
| missing_middle | capacity_screen | 2 (0 to 18) | 2 (0 to 18) | −1 (−10 to 0) -> −1 (−10 to 0) |  |
| missing_middle | market_choice | 38 (4 to 158) | 27 (3 to 125) | +32 (+4 to +131) -> +22 (+2 to +101) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | market_choice_capacity | 23 (2 to 135) | 16 (under 1 to 111) | +18 (+0.14 to +110) -> +11 (−under 1 to +85) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | correlated_stress | 3 (0 to 37) | 3 (0 to 37) | 0 (−14 to +23) -> 0 (−14 to +23) |  |
| tod | tod_network_half_mile | 0 (not shown) | 0 (0 to 0) | 0 (not shown) -> 0 (0 to 0) | range text, no record changed |
| tod | tod_network_quarter_mile | 0 (not shown) | 0 (0 to 0) | 0 (not shown) -> 0 (0 to 0) | range text, no record changed |
| tod | tod_network_three_quarter_mile | 0 (not shown) | 0 (0 to 0) | 0 (not shown) -> 0 (0 to 0) | range text, no record changed |
| tod | tod_lowrise | 0 (not shown) | 0 (0 to 4) | 0 (not shown) -> 0 (0 to +4) | newly paired transit schedules |
| tod | capacity_screen | 0 (not shown) | 0 (0 to 0) | 0 (not shown) -> 0 (0 to 0) | range text, no record changed |
| tod | market_choice | 0 (not shown) | 0 (0 to 0) | 0 (not shown) -> 0 (0 to 0) | newly paired transit schedules |
| tod | market_choice_capacity | 0 (not shown) | 0 (0 to 0) | 0 (not shown) -> 0 (0 to 0) | newly paired transit schedules |
| tod | correlated_stress | 0 (not shown) | 0 (0 to 0) | 0 (not shown) -> 0 (0 to 0) | range text, no record changed |
| tod | tod_fee_into_proforma | not published | 0 (0 to 0) |  -> 0 (0 to 0) |  |
| parking | parking_verified_minimums | 21 (8 to 48) | 23 (9 to 51) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, newly paired transit schedules |
| parking | wy_parking_local | 21 (8 to 48) | 23 (9 to 51) | 0 (0 to 0) -> −under 1 (−under 1 to −under 1) | fee and parking ramps, newly paired transit schedules, as-of date 2026-11-24 -> 2026-12-15 |
| parking | parking_voluntary_floor | 55 (22 to 124) | 51 (20 to 116) | +32 (+9 to +84) -> +27 (+7 to +70) | fee and parking ramps, newly paired transit schedules |
| parking | parking_provided_spaces | 47 (16 to 116) | 45 (16 to 109) | +25 (−0.29 to +78) -> +22 (+under 1 to +66) | fee and parking ramps, newly paired transit schedules |
| parking | parking_no_response | 0 (0 to 0) | 0 (0 to 0) | −21 (−48 to −8) -> −23 (−51 to −9) | fee and parking ramps, newly paired transit schedules |
| parking | parking_all_surface | 17 (6 to 39) | 16 (6 to 36) | −4 (−10 to −1) -> −6 (−16 to −2) | fee and parking ramps, newly paired transit schedules |
| parking | parking_all_structured | 54 (20 to 131) | 52 (20 to 125) | +32 (+11 to +86) -> +28 (+10 to +77) | fee and parking ramps, newly paired transit schedules |
| parking | capacity_screen | 18 (7 to 43) | 20 (8 to 45) | −2 (−6 to −0.54) -> −2 (−6 to −under 1) | fee and parking ramps, newly paired transit schedules |
| parking | market_choice | 21 (8 to 48) | 23 (9 to 51) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, newly paired transit schedules |
| parking | market_choice_capacity | 19 (8 to 41) | 21 (9 to 42) | 0 (−6 to 0) -> 0 (−11 to 0) | fee and parking ramps, newly paired transit schedules |
| parking | correlated_stress | 21 (9 to 46) | 23 (10 to 48) | +0.012 (−20 to +18) -> +under 1 (−22 to +20) | fee and parking ramps, newly paired transit schedules |
| fees | fees_funded_backfill | 380 (149 to 835) | 337 (133 to 755) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_delayed_capacity | 320 (126 to 727) | 287 (112 to 650) | −54 (−135 to −19) -> −48 (−120 to −17) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_deferral | 67 (26 to 165) | 59 (23 to 148) | −309 (−685 to −122) -> −275 (−618 to −108) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | capacity_screen | 339 (133 to 750) | 303 (117 to 673) | −35 (−112 to −10) -> −31 (−101 to −9) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | market_choice | 380 (149 to 835) | 337 (133 to 755) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | market_choice_capacity | 318 (122 to 657) | 279 (120 to 554) | 0 (−276 to 0) -> 0 (−306 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | correlated_stress | 374 (156 to 857) | 336 (137 to 779) | −2 (−352 to +355) -> +under 1 (−326 to +324) | fee and parking ramps, baseline rule re-selected on the shipped range |

Ranking pairs:

- fees over adu: Development fee reduction adds more homes than Accessory dwelling units in 53% of the modeled draws (Monte Carlo standard error 1.1 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Accessory dwelling units in 70% of the modeled draws (give or take 1.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
  - Other scope, restated: Too close to call at the middle: Development fee reduction adds more homes than Accessory dwelling units in 58% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Too close to call at the middle: Development fee reduction adds more homes than Accessory dwelling units in 48% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- fees over parking: Development fee reduction adds more homes than Parking requirement reduction in 100% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Parking requirement reduction in 100% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- fees over missing_middle: Development fee reduction adds more homes than Missing middle in 100.0% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Missing middle in 100.0% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- fees over tod: Development fee reduction adds more homes than Transit-oriented density in 100% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Transit-oriented density in 100% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- adu over parking: Accessory dwelling units adds more homes than Parking requirement reduction in 100.0% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Parking requirement reduction in 99.2% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Parking requirement reduction in 99.9% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Accessory dwelling units adds more homes than Parking requirement reduction in 100.0% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- adu over missing_middle: Accessory dwelling units adds more homes than Missing middle in 100% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Missing middle in 99.5% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Missing middle in 99.8% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Accessory dwelling units adds more homes than Missing middle in 100% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- adu over tod: Accessory dwelling units adds more homes than Transit-oriented density in 100% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Transit-oriented density in 100% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Transit-oriented density in 100% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Accessory dwelling units adds more homes than Transit-oriented density in 100% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- parking over missing_middle: Parking requirement reduction adds more homes than Missing middle in 85% of the modeled draws (Monte Carlo standard error 0.8 percentage points, 2,000 draws). -> Parking requirement reduction adds more homes than Missing middle in 85% of the modeled draws (give or take 0.8 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- parking over tod: Parking requirement reduction adds more homes than Transit-oriented density in 100.0% of the modeled draws (Monte Carlo standard error 0.0 percentage points, 2,000 draws). -> Parking requirement reduction adds more homes than Transit-oriented density in 100% of the modeled draws (give or take 0.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- missing_middle over tod: Missing middle adds more homes than Transit-oriented density in 77% of the modeled draws (Monte Carlo standard error 0.9 percentage points, 2,000 draws). -> Missing middle adds more homes than Transit-oriented density in 77% of the modeled draws (give or take 0.9 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.

Budget grid, $20 million and $25,000 awards, with the law change:

- added: not published -> 269.13 (114.9 to 522.05) units
- program_added_comparable: not published -> 53.76 (18.53 to 125.54) units
- cost_per_added_comparable: not published -> 192,072 (132,460 to 289,151) $/unit
- cost_per_added_unit: not published -> 192,072 (132,460 to 289,151) $/unit

### PA

| Row | Published | Restated | % of baseline | Causes |
|---|---|---|---|---|
| baseline | 151,882 (71,363 to 192,239) units<br>`PA/baseline/7f1ecb48147c.f476cd0d694f.f0c8955eeb56/seed-0/draws-2000` | 126,398 (55,887 to 153,628) units<br>`PA/baseline/fdbb9d9418ff.d745d6c5eb85.721c360547af/seed-0/draws-2000` |  | baseline rule re-selected on the shipped range: −25,500 (−38,600 to −15,500) units |
| adu | 8,011 (3,481 to 15,671) units<br>`PA/adu/7f1ecb48147c.f476cd0d694f.f0c8955eeb56/seed-0/draws-2000` | 4,573 (1,970 to 9,030) units<br>`PA/adu/fdbb9d9418ff.d745d6c5eb85.721c360547af/seed-0/draws-2000` | 5.79 (2.37 to 14.44) % of baseline -> 4.18 (1.69 to 10.41) % of baseline | ADU headline on the permit survey's scope: −3,290 (−6,820 to −1,390) units |
| missing_middle | 560.12 (118.52 to 1,886) units<br>`PA/missing_middle/7f1ecb48147c.f476cd0d694f.f0c8955eeb56/seed-0/draws-2000` | 560.12 (118.52 to 1,886) units<br>`PA/missing_middle/fdbb9d9418ff.d745d6c5eb85.721c360547af/seed-0/draws-2000` | 0.422 (0.0815 to 1.57) % of baseline -> 0.525 (0.101 to 1.97) % of baseline | unchanged |
| tod | 367.18 (3.96 to 1,721) units<br>`PA/tod/7f1ecb48147c.f476cd0d694f.f0c8955eeb56/seed-0/draws-2000` | 313.6 (2.4 to 1,301) units<br>`PA/tod/fdbb9d9418ff.d745d6c5eb85.721c360547af/seed-0/draws-2000` | 0.287 (0.00277 to 1.35) % of baseline -> 0.299 (0.00192 to 1.28) % of baseline | baseline rule re-selected on the shipped range: −48 (−256 to 0) units; also Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| parking | 2,633 (1,231 to 5,049) units<br>`PA/parking/7f1ecb48147c.f476cd0d694f.f0c8955eeb56/seed-0/draws-2000` | 1,079 (486.24 to 2,045) units<br>`PA/parking/fdbb9d9418ff.d745d6c5eb85.721c360547af/seed-0/draws-2000` | 1.96 (1.16 to 3.21) % of baseline -> 0.986 (0.578 to 1.59) % of baseline | baseline rule re-selected on the shipped range: −897 (−1,750 to −429) units; newly paired transit schedules: 61 (27 to 122) units; also fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| fees | 6,433 (2,672 to 12,979) units<br>`PA/fees/7f1ecb48147c.f476cd0d694f.f0c8955eeb56/seed-0/draws-2000` | 4,636 (1,869 to 9,305) units<br>`PA/fees/fdbb9d9418ff.d745d6c5eb85.721c360547af/seed-0/draws-2000` | 4.96 (2.34 to 8.59) % of baseline -> 4.37 (2.07 to 7.58) % of baseline | baseline rule re-selected on the shipped range: −1,140 (−2,280 to −493) units; also fee and parking ramps |
| package | 20,468 (12,379 to 31,313) units<br>`PA/package/7f1ecb48147c.f476cd0d694f.f0c8955eeb56/seed-0/draws-2000` | 12,718 (7,596 to 19,517) units<br>`PA/package/fdbb9d9418ff.d745d6c5eb85.721c360547af/seed-0/draws-2000` | 15.19 (9.55 to 24.93) % of baseline -> 11.77 (7.25 to 19.34) % of baseline | baseline rule re-selected on the shipped range: −2,190 (−3,950 to −1,150) units; newly paired transit schedules, stale stops no longer major (transit columns), small data fixes: 61 (27 to 123) units; ADU headline on the permit survey's scope: −3,370 (−7,000 to −1,420) units; also fee and parking ramps, package interactions read per draw, stale stops no longer major (parking), package counts missing-middle homes in transit areas once (bug fix), Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |

Named variants (Alternatives rows):

| Reform | Variant | Published | Restated | Paired difference | Causes |
|---|---|---|---|---|---|
| adu | adu_finance_budget | 8,080 (3,680 to 15,400) | 4,610 (2,080 to 8,980) | +80 (−191 to +220) -> +45 (−108 to +127) | ADU headline on the permit survey's scope |
| adu | adu_finance_budget_loan | 8,030 (3,620 to 15,400) | 4,580 (2,050 to 8,950) | +20 (−257 to +155) -> +12 (−148 to +92) | ADU headline on the permit survey's scope |
| adu | adu_timing_conserved | 8,450 (3,680 to 16,400) | 4,840 (2,090 to 9,510) | +373 (+131 to +851) -> +215 (+76 to +506) | ADU headline on the permit survey's scope |
| adu | adu_timing_reliable | 8,630 (3,730 to 16,800) | 4,940 (2,130 to 9,770) | +568 (+220 to +1,260) -> +329 (+124 to +746) | ADU headline on the permit survey's scope |
| adu | adu_hazard_reference | 7,850 (3,430 to 15,200) | 4,480 (1,950 to 8,800) | −160 (−428 to −42) -> −91 (−251 to −24) | ADU headline on the permit survey's scope |
| adu | adu_zoning_districts | 7,930 (3,450 to 15,500) | 4,520 (1,950 to 8,930) | −85 (−171 to −37) -> −49 (−101 to −21) | ADU headline on the permit survey's scope |
| adu | adu_zoning_districts_guidance | 7,930 (3,450 to 15,500) | 4,520 (1,950 to 8,930) | −86 (−172 to −37) -> −50 (−101 to −21) | ADU headline on the permit survey's scope |
| adu | census_comparable | 4,570 (1,970 to 9,030) | now the headline | −3,290 (−6,820 to −1,390) ->  | ADU headline on the permit survey's scope |
| adu | adu_financing_tight | 7,350 (3,160 to 14,400) | 4,180 (1,800 to 8,260) | −598 (−1,840 to −30) -> −374 (−926 to −123) | ADU headline on the permit survey's scope |
| adu | adu_financing_easy | 8,200 (3,550 to 16,100) | 4,680 (2,020 to 9,260) | +140 (−401 to +911) -> +82 (−142 to +434) | ADU headline on the permit survey's scope |
| adu | adu_full_installed_cost | 7,010 (3,010 to 13,600) | 4,020 (1,730 to 7,870) | −921 (−2,420 to −269) -> −547 (−1,320 to −196) | ADU headline on the permit survey's scope |
| adu | adu_financing_access | 14,700 (6,230 to 31,500) | 8,520 (3,440 to 18,400) | +6,020 (+1,550 to +17,300) -> +3,470 (+879 to +10,100) | ADU headline on the permit survey's scope |
| adu | adu_both | 15,800 (6,680 to 34,000) | 9,150 (3,720 to 19,900) | +7,080 (+2,130 to +19,500) -> +4,080 (+1,190 to +11,500) | ADU headline on the permit survey's scope |
| adu | capacity_screen | 6,760 (2,890 to 13,200) | 3,870 (1,670 to 7,700) | −1,210 (−2,550 to −502) -> −704 (−1,460 to −289) | ADU headline on the permit survey's scope |
| adu | market_choice | 7,590 (3,280 to 14,900) | 4,400 (1,870 to 8,800) | −330 (−954 to −40) -> −160 (−483 to −6) | ADU headline on the permit survey's scope |
| adu | market_choice_capacity | 5,180 (1,460 to 12,900) | 3,710 (851 to 8,020) | −866 (−7,800 to −116) -> −244 (−3,180 to −27) | ADU headline on the permit survey's scope |
| adu | correlated_stress | 7,880 (3,360 to 17,200) | 4,580 (1,920 to 9,960) | −35 (−4,340 to +5,740) -> −21 (−2,440 to +3,230) | ADU headline on the permit survey's scope |
| adu | adu_takeup_ca_fit | not published | 24,100 (4,180 to 73,500) |  -> +19,200 (+1,990 to +64,300) |  |
| adu | adu_readings_by_municipality | not published | 4,550 (1,950 to 8,970) |  -> −30 (−86 to −5) | municipal ADU readings by tract (named variant) |
| adu | adu_all_work_types | not published | 8,010 (3,480 to 15,700) |  -> +3,290 (+1,390 to +6,820) | ADU headline on the permit survey's scope |
| adu | adu_with_attached | not published | 6,330 (2,740 to 12,300) |  -> +1,620 (+664 to +3,540) | ADU headline on the permit survey's scope |
| adu | adu_cost_all_in | not published | 6,580 (2,840 to 12,900) |  -> +1,890 (+776 to +4,170) |  |
| missing_middle | missing_middle_prototype_choice | 1,820 (512 to 5,010) | 1,820 (512 to 5,010) | +1,140 (+297 to +3,370) -> +1,140 (+297 to +3,370) |  |
| missing_middle | capacity_screen | 418 (86 to 1,420) | 418 (85 to 1,420) | −145 (−498 to −30) -> −145 (−498 to −30) | display rounding, no record changed |
| missing_middle | market_choice | 2,560 (752 to 7,390) | 2,170 (632 to 6,210) | +1,920 (+560 to +5,610) -> +1,510 (+424 to +4,450) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | market_choice_capacity | 1,420 (30 to 5,820) | 1,710 (165 to 5,230) | +999 (−657 to +4,280) -> +1,150 (−184 to +3,670) | not measured on this row; can reach it: baseline rule re-selected on the shipped range, variants paired by rank with the benchmark, package means, uncertainty sentence, comparability marks |
| missing_middle | correlated_stress | 569 (82 to 2,270) | 569 (82 to 2,270) | +17 (−859 to +1,180) -> +17 (−859 to +1,180) |  |
| tod | tod_network_half_mile | 434 (10 to 1,540) | 349 (2 to 1,130) | +22 (−187 to +112) -> +6 (−182 to +74) | baseline rule re-selected on the shipped range, Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| tod | tod_network_quarter_mile | 291 (3 to 1,050) | 240 (2 to 837) | −85 (−621 to 0) -> −79 (−448 to 0) | baseline rule re-selected on the shipped range, Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| tod | tod_network_three_quarter_mile | 625 (21 to 1,900) | 456 (2 to 1,320) | +158 (0 to +427) -> +68 (−25 to +236) | baseline rule re-selected on the shipped range, Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| tod | tod_lowrise | 1,530 (484 to 3,790) | 1,110 (381 to 2,520) | +993 (+238 to +2,470) -> +712 (+294 to +1,440) | baseline rule re-selected on the shipped range, Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| tod | capacity_screen | 303 (3 to 1,390) | 264 (2 to 1,090) | −67 (−312 to −0.45) -> −51 (−192 to −under 1) | baseline rule re-selected on the shipped range, Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| tod | market_choice | 367 (4 to 1,720) | 314 (2 to 1,300) | 0 (0 to 0) -> 0 (0 to 0) | baseline rule re-selected on the shipped range, Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| tod | market_choice_capacity | 278 (3 to 1,320) | 280 (2 to 1,130) | 0 (−523 to 0) -> 0 (−161 to 0) | baseline rule re-selected on the shipped range, Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| tod | correlated_stress | 372 (0 to 2,200) | 317 (0 to 1,650) | 0 (−767 to +1,350) -> 0 (−605 to +1,030) | baseline rule re-selected on the shipped range, Pittsburgh-area bus schedule no longer read (site does not allow automated reading) |
| tod | tod_fee_into_proforma | not published | 387 (68 to 1,480) |  -> +55 (+2 to +218) |  |
| parking | parking_verified_minimums | 2,450 (1,150 to 4,600) | 1,040 (472 to 1,950) | −196 (−428 to −78) -> −40 (−120 to +12) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_verified_minimums_bar | 2,640 (1,230 to 5,050) | 1,080 (486 to 2,050) | +2 (+0.98 to +5) -> +under 1 (−under 1 to +1) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_voluntary_floor | 3,640 (1,650 to 7,320) | 1,620 (710 to 3,230) | +1,040 (+69 to +2,750) -> +541 (+77 to +1,370) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_baseline_window_pa_2022_2025 | 2,250 (1,050 to 4,320) | 1,110 (500 to 2,100) | −380 (−728 to −177) -> +31 (+14 to +58) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_provided_spaces | 3,560 (1,610 to 7,220) | 1,560 (671 to 3,160) | +980 (−42 to +2,710) -> +486 (−7 to +1,340) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_no_response | 0 (0 to 0) | 0 (0 to 0) | −2,630 (−5,050 to −1,230) -> −1,080 (−2,040 to −486) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_all_surface | 1,390 (631 to 2,630) | 605 (269 to 1,150) | −1,160 (−2,630 to −474) -> −442 (−1,010 to −175) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | parking_all_structured | 4,080 (1,880 to 8,190) | 1,790 (796 to 3,610) | +1,360 (+522 to +3,380) -> +675 (+266 to +1,670) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | capacity_screen | 2,560 (1,190 to 4,890) | 1,030 (471 to 1,960) | −69 (−178 to −21) -> −36 (−93 to −11) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | market_choice | 2,630 (1,230 to 5,050) | 1,080 (486 to 2,040) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | market_choice_capacity | 2,350 (1,180 to 4,240) | 986 (481 to 1,840) | 0 (−1,100 to 0) -> 0 (−407 to 0) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| parking | correlated_stress | 2,640 (1,270 to 4,680) | 1,090 (491 to 1,920) | −80 (−1,710 to +1,610) -> −23 (−713 to +686) | fee and parking ramps, stale stops no longer major (parking), Pittsburgh-area bus schedule no longer read (site does not allow automated reading), baseline rule re-selected on the shipped range, newly paired transit schedules |
| fees | fees_funded_backfill | 6,430 (2,670 to 13,000) | 4,640 (1,870 to 9,310) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_delayed_capacity | 5,420 (2,270 to 11,200) | 3,900 (1,580 to 8,030) | −901 (−2,110 to −342) -> −641 (−1,510 to −239) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_baseline_window_pa_2022_2025 | 5,510 (2,290 to 11,100) | 4,770 (1,920 to 9,570) | −927 (−1,870 to −385) -> +132 (+53 to +264) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_documented_local | 1,680 (668 to 3,990) | 1,340 (510 to 3,180) | −4,590 (−9,470 to −1,850) -> −3,130 (−6,580 to −1,250) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | fees_deferral | 1,130 (471 to 2,480) | 816 (326 to 1,790) | −5,290 (−10,700 to −2,160) -> −3,770 (−7,700 to −1,520) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | capacity_screen | 5,900 (2,470 to 12,000) | 4,200 (1,700 to 8,460) | −426 (−1,240 to −122) -> −350 (−1,030 to −100) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | market_choice | 6,430 (2,670 to 13,000) | 4,640 (1,870 to 9,310) | 0 (0 to 0) -> 0 (0 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | market_choice_capacity | 4,910 (2,180 to 9,680) | 3,840 (1,340 to 8,090) | −0.13 (−5,790 to 0) -> 0 (−3,650 to 0) | fee and parking ramps, baseline rule re-selected on the shipped range |
| fees | correlated_stress | 6,390 (2,760 to 13,000) | 4,590 (1,910 to 9,460) | −56 (−4,210 to +4,220) -> +9 (−3,160 to +3,130) | fee and parking ramps, baseline rule re-selected on the shipped range |

Ranking pairs:

- fees over adu: Accessory dwelling units adds more homes than Development fee reduction in 60% of the modeled draws (Monte Carlo standard error 1.1 percentage points, 2,000 draws). -> Too close to call at the middle: Development fee reduction adds more homes than Accessory dwelling units in 51% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Development fee reduction adds more homes than Accessory dwelling units in 36% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too); the likely ranges overlap.
  - Other scope, restated: Development fee reduction adds more homes than Accessory dwelling units in 26% of the modeled draws (give or take 1.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU); the likely ranges overlap.
- fees over parking: Development fee reduction adds more homes than Parking requirement reduction in 94% of the modeled draws (Monte Carlo standard error 0.5 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Parking requirement reduction in 99.5% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- fees over missing_middle: Development fee reduction adds more homes than Missing middle in 98.4% of the modeled draws (Monte Carlo standard error 0.3 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Missing middle in 96.1% of the modeled draws (give or take 0.4 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- fees over tod: Development fee reduction adds more homes than Transit-oriented density in 98.8% of the modeled draws (Monte Carlo standard error 0.2 percentage points, 2,000 draws). -> Development fee reduction adds more homes than Transit-oriented density in 98.9% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
- adu over parking: Accessory dwelling units adds more homes than Parking requirement reduction in 92% of the modeled draws (Monte Carlo standard error 0.6 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Parking requirement reduction in 96.2% of the modeled draws (give or take 0.4 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
  - Other scope, restated: Accessory dwelling units adds more homes than Parking requirement reduction in 98.7% of the modeled draws (give or take 0.3 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Accessory dwelling units adds more homes than Parking requirement reduction in 99.4% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- adu over missing_middle: Accessory dwelling units adds more homes than Missing middle in 99.0% of the modeled draws (Monte Carlo standard error 0.2 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Missing middle in 96.0% of the modeled draws (give or take 0.4 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Missing middle in 98.0% of the modeled draws (give or take 0.3 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Accessory dwelling units adds more homes than Missing middle in 99.0% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- adu over tod: Accessory dwelling units adds more homes than Transit-oriented density in 99.7% of the modeled draws (Monte Carlo standard error 0.1 percentage points, 2,000 draws). -> Accessory dwelling units adds more homes than Transit-oriented density in 99.2% of the modeled draws (give or take 0.2 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).
  - Other scope, restated: Accessory dwelling units adds more homes than Transit-oriented density in 99.8% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting attached ADUs too).
  - Other scope, restated: Accessory dwelling units adds more homes than Transit-oriented density in 99.9% of the modeled draws (give or take 0.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws) (counting every locally authorized ADU).
- parking over missing_middle: Parking requirement reduction adds more homes than Missing middle in 92% of the modeled draws (Monte Carlo standard error 0.6 percentage points, 2,000 draws). -> Parking requirement reduction adds more homes than Missing middle in 71% of the modeled draws (give or take 1.0 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- parking over tod: Parking requirement reduction adds more homes than Transit-oriented density in 94% of the modeled draws (Monte Carlo standard error 0.6 percentage points, 2,000 draws). -> Parking requirement reduction adds more homes than Transit-oriented density in 82% of the modeled draws (give or take 0.9 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.
- missing_middle over tod: Missing middle adds more homes than Transit-oriented density in 59% of the modeled draws (Monte Carlo standard error 1.1 percentage points, 2,000 draws). -> Missing middle adds more homes than Transit-oriented density in 64% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws); the likely ranges overlap.

Budget grid, $20 million and $25,000 awards, with the law change:

- added: 8,085 (3,676 to 15,450) units -> 4,615 (2,082 to 8,980) units (ADU headline on the permit survey's scope, budget grid credits the program with its own homes, budget and hazard variants on the headline scope)
- program_added_comparable: not published -> 140.14 (99.29 to 188.56) units
- cost_per_added_comparable: 4,334 (2,227 to 9,582) $/unit -> 142,719 (106,064 to 201,426) $/unit (ADU headline on the permit survey's scope, budget grid credits the program with its own homes, budget and hazard variants on the headline scope)
- cost_per_added_unit: not published -> 142,719 (106,064 to 201,426) $/unit
<!-- /generated: restatement_table -->

## Causes

<!-- generated: restatement_causes -->
- **fee and parking ramps.** The fee cut and the parking reform now scale the baseline homes they reach by the same start delay and ramp as the yearly shares, so a later start or a slower ramp gives fewer homes. Before, the five-year total was the full response in every year, only spread by the ramp. No old setting is kept, so it is in every stage. How it was measured when it landed: Paired run on the same draws: old equals new divided by the ramp factor, in every state, for the fee cut and the parking reform. The table's fee and parking rows carry the published and reproduced figures.
- **as-of date 2026-11-24 -> 2026-12-15.** The model is frozen at the day of the second re-check of the state laws. A law reading counts only when it was checked by that date and is in force on it; readings checked between 2026-11-25 and 2026-12-15 now count (the Oregon, Washington and Maine state law rows, the Pennsylvania bills that did not pass, and the second re-check). Measured in this run, inside each draw (see the stage effects above). Setting: `outcome.yaml` as_of 2026-11-24 -> 2026-12-15; `outcome.yaml` as_of_tests in_force -> known_and_in_force.
- **baseline rule re-selected on the shipped range.** The rule contest now scores each rule's coverage on the range shape it would ship. The written choosing rule then picks the last-three-years mean in Pennsylvania and Vermont; the small-sample prior follows Pennsylvania's pick, which moves the low ends in Massachusetts, Vermont and Wyoming. The earlier pick stays as the named alternative. Measured in this run, inside each draw (see the stage effects above). Setting: `backtest.yaml` range_scoring.shape scored -> shipped; `backtest.yaml` small_sample.prior.rule top_down_share -> last_3_mean; `backtest.yaml` small_sample.prior.ratio_quantiles.0.1 0.4877 -> 0.4778; `backtest.yaml` small_sample.prior.ratio_quantiles.0.2 0.6028 -> 0.6175; `backtest.yaml` small_sample.prior.ratio_quantiles.0.5 1.038 -> 1.0807; `backtest.yaml` small_sample.prior.ratio_quantiles.0.8 1.2967 -> 1.3074; `backtest.yaml` small_sample.prior.ratio_quantiles.0.9 1.3138 -> 1.3135.
- **ADU headline on the permit survey's scope.** The ADU headline counts only the ADUs the Census permit survey counts, the same universe as the baseline. Every locally authorized ADU (conversions included) and the count with attached ADUs stay beside it as named alternatives. Measured in this run, inside each draw (see the stage effects above). Setting: `outcome.yaml` headline_scope.adu all_work_types -> comparable.
- **newly paired transit schedules.** Bus schedules paired through the national transit feed list: more bus stops have a counted schedule, so more stops can qualify as major. Measured in this run, inside each draw (see the stage effects above).
- **stale stops no longer major (transit columns).** The packs' precomputed transit columns are rebuilt with stops whose schedule has expired left out of the major-stop rule. Measured in this run, inside each draw (see the stage effects above).
- **small data fixes.** Massachusetts income limits joined by town, recoded towns mapped to the current census codes, the latest town population estimates for the local-law weights. Measured in this run, inside each draw (see the stage effects above).
- **package interactions read per draw.** Inside the package, the fee cut and the parking reform pass their own drawn value to the ADU and missing-middle pro formas in each draw (the fee cut through the builder's pass-through for missing middle), instead of a single central share. No old setting is kept, so it is in every stage. How it was measured when it landed: Paired run on the same draws: the Pennsylvania package is lower in every draw; each reform alone is identical draw for draw; the Testland package is unchanged.
- **stale stops no longer major (parking).** The parking reform's transit-rich test leaves out bus stops whose schedule has expired. No old setting is kept, so it is in every stage. How it was measured when it landed: Paired run: parking slightly lower in Pennsylvania and Massachusetts, because fewer tracts count as transit-rich.
- **variants paired by rank with the benchmark.** A variant whose range differs from the benchmark's is drawn in the benchmark's draw order, so the paired difference compares like with like. Benchmarks unchanged. No old setting is kept, so it is in every stage. How it was measured when it landed: Pennsylvania: the shares of draws in which the financing variants and the hidden-data ADU variant fall below or above the benchmark now compare like with like.
- **municipal ADU readings by tract (named variant).** Verified municipal ADU rules placed on tracts, as a named variant beside the county rule; Vermont town readings as structured categories. No old setting is kept, so it is in every stage. How it was measured when it landed: A new Alternatives row in Pennsylvania and Vermont, beside the benchmark; its figures are in the variant rows.
- **budget grid credits the program with its own homes.** Each budget cell's cost per home is set against the matching arm without the program, so the law's homes are not credited to the program. No old setting is kept, so it is in every stage. How it was measured when it landed: The cost per comparable ADU of a budget cell now counts only the program's own homes, so it is much higher than before. The table's budget grid lines carry the first edition's and this edition's records.
- **budget and hazard variants on the headline scope.** The budget-capped and hazard ADU variants count homes on the headline scope, the same as the benchmark. No old setting is kept, so it is in every stage. How it was measured when it landed: The budget-capped variants now count homes on the headline scope, so their added homes fall with the benchmark's. The table's budget grid lines carry the first edition's and this edition's records.
- **package means, uncertainty sentence, comparability marks.** The package waterfall chains means that add exactly; the uncertainty sentence compares relative widths; built missing-middle rows whose method drops the state floor are marked not comparable; the run contract prints the as-of test beside the as-of date. No old setting is kept, so it is in every stage. How it was measured when it landed: Pennsylvania's package waterfall now adds exactly in means; the Pennsylvania uncertainty sentences now compare relative widths; Vermont missing-middle rows are marked not comparable.
- **owner-occupancy conditions void from 2026-07-01 (Vermont).** Vermont Act 179 voids local owner-occupancy conditions on ADUs from 2026-07-01, so the town owner-occupancy texts no longer restrict ADUs in the municipal-readings variant. The benchmark reads the state floor and does not change. No old setting is kept, so it is in every stage. How it was measured when it landed: The Vermont municipal-readings variant falls; the benchmark is unchanged.
- **display rounding, no record changed.** Every record now prints at three significant figures everywhere it is shown (headline, slides, brief, question box, Compare, funnel, appendix); sentences and slides printed two before. The words "too close to call at the middle" appear for any two ranked reforms whose likely ranges overlap and where one adds more in 40% to 60% of the draws (the band is set in assumptions/decision.yaml). Text only: no record value changes. No old setting is kept, so it is in every stage. How it was measured when it landed: Every record value equal before and after; only the printed text changed.
- **range text, no record changed.** A zero range that printed "not shown" now prints its low and high ends as a range. Text only: no record value changes. No old setting is kept, so it is in every stage. How it was measured when it landed: Every record value equal before and after; only the range text changed.
- **package counts missing-middle homes in transit areas once (bug fix).** Bug fix. A lot inside a TOD transit area counts under TOD only: when the package holds TOD and missing middle, the missing-middle units left on those lots (after the ADU lots) are removed in the package's overlap step, tract by tract (engine.packages.tod_middle_rows). The rule was written and documented but never called, so earlier packages counted those units under both reforms. Each reform alone is unchanged. No old setting is kept, so it is in every stage. How it was measured when it landed: Each reform alone identical draw for draw; the package equal or lower in every draw, lower only where TOD and missing middle both add homes in the same tracts (Vermont and Wyoming add almost no TOD homes). The size of the move comes from the X11 re-run, never from this text.
- **Pittsburgh-area bus schedule no longer read (site does not allow automated reading).** Data source change. The tool reads a transit schedule only where the publisher's robots.txt allows it; a robots.txt that cannot be read or that redirects counts as not allowed. The Pittsburgh-area catalogue feed fails that rule, so its bus stops are no longer measured (the measured share of Pennsylvania's bus stops is printed by the transit-stops step). Stops that are not measured add no transit-oriented density and keep their parking minimums, so the TOD, parking and package records move in Pennsylvania only. No old setting is kept, so it is in every stage. How it was measured when it landed: Only Pennsylvania moves; every other state's records are equal before and after. The size of the move comes from the re-run, never from this text.
<!-- /generated: restatement_causes -->
