# Policy Scenario Comparison

Written for readers who are not modellers (limit: 4 pages). Every number below is copied by a script from the tool's own saved runs; none is typed by hand. The method is in the [Model and Assumptions Overview](MODEL_AND_ASSUMPTIONS.md).

## What the tool does

VisionHousing estimates how many **more homes a state would likely permit over five years (2027 to 2031)** if it passed a reform, compared with passing nothing. It counts housing units authorized by building permits. It gives a likely range, not a single number: in eight of ten simulated futures the answer falls inside it. It is decision support, not a forecast.

**The baseline** is what happens under today's rules and economics. Each county's recent permits are carried forward by a simple rule. Seven simple rules were tested on past years. None caught the real total as often as an 80% range should, so each state uses the rule that came closest. The range around the baseline says how often ranges like it caught the real total in the past ([method](MODEL_AND_ASSUMPTIONS.md#42-baseline)).

## The reforms compared (Pennsylvania)

<!-- generated: headline_table_pa -->
*Generated from the default runs saved in `web/public/data/PA/runs/` (seed 0, 2,000 draws). Range = P10 to P90 of the draws: eight in ten simulated futures fall inside it. A reform's range is its likely range. The baseline's range is not called likely: its row says how often ranges like it caught the real total in the past. Frozen as of 2026-11-30.*

| Run | Added homes permitted, 2027-2031: range (P10-P90) | Change against the baseline | Net added homes (after homes torn down) |
|---|---|---|---|
| Baseline (no reform): homes permitted | 55,900 to 154,000 (middle 126,000); past ranges like it caught the real total: state ranges 8 of 8 (100%), county ranges 614 of 996 (62%) | - | - |
| Accessory dwelling units | 1,970 to 9,030 (middle 4,570) | 1.7% to 10.4% (middle 4.2%) | 1,970 to 9,030 (middle 4,570) |
| Missing middle | 119 to 1,890 (middle 560) | 0.1% to 2.0% (middle 0.5%) | 88 to 1,410 (middle 415) |
| Transit-oriented density | 4 to 1,470 (middle 319) | 0.0% to 1.4% (middle 0.3%) | 4 to 1,350 (middle 300) |
| Parking requirement reduction | 595 to 2,530 (middle 1,320) | 0.7% to 2.0% (middle 1.2%) | 595 to 2,530 (middle 1,320) |
| Development fee reduction | 1,870 to 9,310 (middle 4,640) | 2.1% to 7.6% (middle 4.4%) | 1,870 to 9,310 (middle 4,640) |
| Pennsylvania HB 2186: one ADU by right on any residential lot | 1,980 to 9,090 (middle 4,600) | 1.7% to 10.5% (middle 4.2%) | 1,980 to 9,090 (middle 4,600) |
| Pennsylvania SB 1346: ADUs on single-family detached lots outside Philadelphia and Pittsburgh | 1,950 to 8,890 (middle 4,490) | 1.7% to 10.3% (middle 4.1%) | 1,950 to 8,890 (middle 4,490) |
| All five together | 7,810 to 20,000 (middle 13,100) | 7.5% to 19.8% (middle 12.1%) | - |

*The baseline row counts all homes permitted with no reform. Every other row counts the homes a reform adds to that, in the same simulated futures. Net added homes are shown where the saved run carries them (missing middle and transit-oriented density replace some existing homes); `-` means not in the saved run.*

*Accessory dwelling units: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,570 (1,970-9,030) counted by the permit survey; up to 6,330 if attached ADUs are reported as new units; 8,010 counting every locally authorized ADU.*

*Pennsylvania HB 2186: one ADU by right on any residential lot: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,600 (1,980-9,090) counted by the permit survey; up to 6,410 if attached ADUs are reported as new units; 8,120 counting every locally authorized ADU.*

*Pennsylvania SB 1346: ADUs on single-family detached lots outside Philadelphia and Pittsburgh: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,490 (1,950-8,890) counted by the permit survey; up to 6,070 if attached ADUs are reported as new units; 7,600 counting every locally authorized ADU.*

*What changed since the first results: [the restatement](restatement_2026-12.md) lists each old and new value with its cause.*
<!-- /generated: headline_table_pa -->

**Added homes** are the extra homes permitted because of the reform, in the same simulated future as the baseline. Each range is wide for its size. Read the middle value with its range, never alone. **Change against the baseline** is the same thing as a share of all homes the state would permit anyway. **Net added homes** subtract homes torn down (only missing middle and transit-oriented density replace homes).

**1. Accessory dwelling units (ADUs).** *Drives it:* how many single-family lots have room, whether a small rental pays back its cost, and how many owners choose to build. *Use it for:* comparing statewide ADU bills and seeing which counties have the most eligible lots. *Cannot tell you:* who lives in the units or what they rent for. The headline counts only ADUs the permit survey counts (detached ones); attached and converted ADUs are shown beside it.

**2. Missing middle (2 to 6 homes on a lot).** *Drives it:* whether a small apartment building is worth more than the house on the lot, and how often lots are redeveloped. Outside the counties whose zoning has been read, the share of lots zoned only for single-family homes is a judgement range, and it is in the sensitivity list. *Use it for:* the order of magnitude, statewide. *Cannot tell you:* change street by street, or effects on prices.

**3. Transit-oriented density.** *Drives it:* how much land is near frequent transit, and whether a mid-rise building pays for itself at local rents. The result is small because, at today's construction costs and the yields investors ask, a new mid-rise building pays for itself on few sites, even with more floor area and less parking; the cost and yield inputs in the table below show how fast it grows if that changes. *Use it for:* seeing whether a density bonus alone is enough. *Cannot tell you:* whether the new homes are new to the state or moved from elsewhere in the region.

**4. Parking reduction.** *Drives it:* how many spaces builders still choose to build, and what each space costs. *Use it for:* the size of the cost saving and where it lands (transit-rich tracts save most). *Cannot tell you:* effects on street parking or traffic.

**5. Development fee reduction.** *Drives it:* how much of the Challenge's set fee cut (half of $50,000 per home) reaches the decision to build, rather than raising land prices. *Use it for:* weighing homes added against revenue given up; the tool shows the public cost per added home, which is high because most of the cut goes to homes that would have been built anyway. *Cannot tell you:* how local governments would replace the lost revenue.

**Pennsylvania bills.** HB 2186 and the SB 1346 variant are ADU bills. They reach the same lots as the ADU reform, with different rules on which lots qualify, so they are compared with the ADU reform, not added to it.

**Reforms together.** Reforms do not simply add up. A lot can be used only once, and savings from one reform help the others.

<!-- generated: package_waterfall_pa -->
*Generated from `web/public/data/PA/runs/package.json`. The means add up step by step (sum - overlap + interaction = all five together); the middle values need not, because a middle of a sum is not the sum of the middles.*

| Step | Homes, 2027-2031: range (P10-P90) | Mean over the draws |
|---|---|---|
| Each reform alone, added up | 7,630 to 19,600 (middle 12,700) | 13,300 |
| Minus lots counted twice (overlap) | 2 to 30 (middle 9) | 13 |
| Plus savings that help another reform (interaction) | 108 to 616 (middle 249) | 325 |
| Then all five together | 7,810 to 20,000 (middle 13,100) | 13,600 |
<!-- /generated: package_waterfall_pa -->

## The assumptions that matter most

<!-- generated: top_drivers_pa -->
*Generated from the tornado saved with each reform's run in `web/public/data/PA/runs/`. Each input is moved alone from its low to its high value (Assumption Ledger) while the others stay central; the figures are the five-year homes the reform adds at each end.*

| Reform | Input | Added homes at its low value | At its high value |
|---|---|---|---|
| Accessory dwelling units | Share of feasible lots that add an ADU each year (`adu.takeup_feasible_annual`) | 1,500 at 0.003 | 12,500 at 0.025 |
| Accessory dwelling units | Construction cost of a new detached ADU per square foot (`adu.hard_cost_per_sqft`) | 9,700 at 175 | 2,630 at 375 |
| Missing middle | Share of feasible lots redeveloped each year (`missing_middle.redevelopment_hazard_annual`) | 97 at 0.0005 | 1,950 at 0.01 |
| Missing middle | Capitalisation rate used to value the finished building (`missing_middle.cap_rate`) | 1,480 at 0.05 | 139 at 0.075 |
| Transit-oriented density | Capitalisation rate used to value a finished mid-rise building (`multifamily.cap_rate`) | 1,400 at 0.045 | 0.991 at 0.07 |
| Transit-oriented density | Construction cost per square foot, mid-rise apartment building (`multifamily.hard_cost_per_sqft`) | 1,290 at 230 | 4 at 400 |
| Parking requirement reduction | Medium-run supply response to a change in profit per unit (`supply.elasticity_medium_run`) | 726 at 0.3 | 2,220 at 2 |
| Parking requirement reduction | Extra units a small site can hold when parking is not required (`parking.site_yield_gain`) | 877 at 0 | 2,270 at 0.15 |
| Development fee reduction | Share of a fee cut that reaches the decision to build (`fees.passthrough_k`) | 545 at 0.05 | 10,900 at 1 |
| Development fee reduction | Medium-run supply response to a change in profit per unit (`supply.elasticity_medium_run`) | 1,640 at 0.3 | 10,900 at 2 |
<!-- /generated: top_drivers_pa -->

For each reform, the share of new permissions that owners or builders actually use each year, and the share of a saving that reaches builders, are the largest uncertainties. **Why these ranges are reasonable:** each range is wide enough to hold the published evidence the team found, such as ADU permit counts in cities and states that legalised ADUs, studies of who keeps a cut in development fees, and published construction and parking costs. Every value, its source and what would change it are in the Assumption Ledger ([Overview, section 2](MODEL_AND_ASSUMPTIONS.md#2-core-assumptions-and-their-rationale)). ADU take-up fitted to California's permits sits beside the benchmark as an upper reference, never in its place.

## A state with thin data (Vermont)

The same method runs, unchanged, for Vermont, which has none of Pennsylvania's local data. Ranges are wider where inputs are missing, and transit-oriented density adds nothing: Vermont has frequent bus stops, but a mid-rise building does not pay for itself at Vermont rents ([comparison](MODEL_AND_ASSUMPTIONS.md#34-a-state-with-thin-data-vermont-next-to-pennsylvania)).

<!-- generated: headline_table_vt -->
*Generated from the default runs saved in `web/public/data/VT/runs/` (seed 0, 2,000 draws). Range = P10 to P90 of the draws: eight in ten simulated futures fall inside it. A reform's range is its likely range. The baseline's range is not called likely: its row says how often ranges like it caught the real total in the past. Frozen as of 2026-11-30.*

| Run | Added homes permitted, 2027-2031: range (P10-P90) | Change against the baseline | Net added homes (after homes torn down) |
|---|---|---|---|
| Baseline (no reform): homes permitted | 5,480 to 17,700 (middle 12,300); past ranges like it caught the real total: state ranges 8 of 8 (100%), county ranges 133 of 210 (63%) | - | - |
| Accessory dwelling units | 41 to 222 (middle 103) | 0.3% to 2.5% (middle 0.9%) | 41 to 222 (middle 103) |
| Missing middle | 1 to 17 (middle 4) | 0.0% to 0.2% (middle 0.0%) | 0.977 to 14 (middle 4) |
| Transit-oriented density | 0 to 0 (middle 0) | 0.0% to 0.0% (middle 0.0%) | 0 to 0 (middle 0) |
| Parking requirement reduction | 30 to 143 (middle 71) | 0.4% to 1.0% (middle 0.6%) | 30 to 143 (middle 71) |
| Development fee reduction | 174 to 917 (middle 441) | 1.9% to 7.1% (middle 4.1%) | 174 to 917 (middle 441) |
| All five together | 340 to 1,200 (middle 663) | 3.6% to 9.7% (middle 6.1%) | - |

*The baseline row counts all homes permitted with no reform. Every other row counts the homes a reform adds to that, in the same simulated futures. Net added homes are shown where the saved run carries them (missing middle and transit-oriented density replace some existing homes); `-` means not in the saved run.*

*Accessory dwelling units: the headline counts detached ADUs, which the permit survey counts. By permit scope: 103 (41-222) counted by the permit survey; up to 138 if attached ADUs are reported as new units; 173 counting every locally authorized ADU.*
<!-- /generated: headline_table_vt -->

## What the tool cannot tell you

- It counts permits, not finished or occupied homes, and it stops at five years.
- It gives no answer for a single parcel or address, and cannot say who will live in new homes or what they will pay.
- It assumes local governments apply the state rule as written, and treats approval delays as illustrative only.
- It does not model shortages of builders, materials or water and sewer capacity.
- Where data is thin, the range is wider, and in Ohio and Michigan the results rest on national default ranges. Every number shows its data tier.
