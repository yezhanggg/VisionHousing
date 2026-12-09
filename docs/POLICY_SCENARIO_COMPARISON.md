# Policy Scenario Comparison

**VisionHousing tells a state housing analyst how many more homes a rule change would likely get permitted over five years, where, why, how sure we are, and what would change that answer.**

For readers who are not modellers (limit: 4 pages). Five answers, in the tool's order: **the question, the answer, where and why, how sure, use it.** Every number is copied by a script from the tool's saved runs; none is typed. Method: [Model and Assumptions Overview](MODEL_AND_ASSUMPTIONS.md).

## 1. The question

What does a state get if it changes one housing rule? The tool counts **homes added**: extra housing units authorized by building permits in 2027 to 2031, compared with passing nothing. It is decision support, not a forecast.

**The baseline** is what happens under **current law**: today's rules, laws already passed (from their start dates) and today's economics, carried forward by a rule picked on past years ([method](MODEL_AND_ASSUMPTIONS.md#42-baseline)). Every result gives its frozen date.

**Two Pennsylvania bills, HB 2186 and SB 1346, did not pass (session ended 30 Nov 2026).** They are kept as what-ifs. They reach the same lots as the ADU reform, so they are compared with it, never added to it.

## 2. The answer (Pennsylvania)

Each answer is a **likely range** (eight of ten simulated futures fall inside it) and a **middle**. Read the middle with its range, never alone.

<!-- generated: headline_table_pa -->
*Generated from the default runs saved in `web/public/data/PA/runs/` (seed 0, 2,000 draws). Range = P10 to P90 of the draws: eight in ten simulated futures fall inside it. A reform's range is its likely range. The baseline's range is not called likely: its row says how often ranges like it caught the real total in the past. Frozen as of 2026-12-02.*

| Run | Added homes permitted, 2027-2031: range (P10-P90) | Change against the baseline | Net added homes (after homes torn down) |
|---|---|---|---|
| Baseline (no reform): homes permitted | 55,900 to 154,000 (middle 126,000); past ranges like it caught the real total: state ranges 8 of 8 (100%), county ranges 614 of 996 (62%) | - | - |
| Accessory dwelling units | 1,970 to 9,030 (middle 4,570) | 1.69% to 10.4% (middle 4.18%) | 1,970 to 9,030 (middle 4,570) |
| Missing middle | 119 to 1,890 (middle 560) | 0.101% to 1.97% (middle 0.525%) | 88 to 1,410 (middle 415) |
| Transit-oriented density | 2 to 1,300 (middle 314) | 0.00192% to 1.28% (middle 0.299%) | 2 to 1,200 (middle 293) |
| Parking requirement reduction | 486 to 2,040 (middle 1,080) | 0.578% to 1.59% (middle 0.986%) | 486 to 2,040 (middle 1,080) |
| Development fee reduction | 1,870 to 9,310 (middle 4,640) | 2.07% to 7.58% (middle 4.37%) | 1,870 to 9,310 (middle 4,640) |
| Pennsylvania HB 2186: one ADU by right on any residential lot | 1,980 to 9,090 (middle 4,600) | 1.7% to 10.5% (middle 4.2%) | 1,980 to 9,090 (middle 4,600) |
| Pennsylvania SB 1346: ADUs on single-family detached lots outside Philadelphia and Pittsburgh | 1,950 to 8,890 (middle 4,490) | 1.67% to 10.3% (middle 4.09%) | 1,950 to 8,890 (middle 4,490) |
| All five together | 7,600 to 19,500 (middle 12,700) | 7.25% to 19.3% (middle 11.8%) | - |

*The baseline row counts all homes permitted with no reform. Every other row counts the homes a reform adds to that, in the same simulated futures. Net added homes are shown where the saved run carries them (missing middle and transit-oriented density replace some existing homes); `-` means not in the saved run.*

*Accessory dwelling units: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,570 (1,970-9,030) counted by the permit survey; up to 6,330 if attached ADUs are reported as new units; 8,010 counting every locally authorized ADU.*

*Pennsylvania HB 2186: one ADU by right on any residential lot: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,600 (1,980-9,090) counted by the permit survey; up to 6,410 if attached ADUs are reported as new units; 8,120 counting every locally authorized ADU.*

*Pennsylvania SB 1346: ADUs on single-family detached lots outside Philadelphia and Pittsburgh: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,490 (1,950-8,890) counted by the permit survey; up to 6,070 if attached ADUs are reported as new units; 7,600 counting every locally authorized ADU.*

*What changed since the first results: [the restatement](restatement_2026-12.md) lists each old and new value with its cause.*
<!-- /generated: headline_table_pa -->

**Change against the baseline** is the same as a share of all homes the state would permit anyway. **Net added homes** subtract homes torn down.

**Reforms together.** Reforms do not simply add up. A lot can be used only once, and savings from one reform help the others.

<!-- generated: package_waterfall_pa -->
*Generated from `web/public/data/PA/runs/package.json`. The means add up step by step (sum - overlap + interaction = all five together); the middle values need not, because a middle of a sum is not the sum of the middles.*

| Step | Homes, 2027-2031: range (P10-P90) | Mean over the draws |
|---|---|---|
| Each reform alone, added up | 7,440 to 19,100 (middle 12,500) | 13,000 |
| Minus lots counted twice (overlap) | 4 to 124 (middle 31) | 53 |
| Plus savings that help another reform (interaction) | 108 to 616 (middle 249) | 325 |
| Then all five together | 7,600 to 19,500 (middle 12,700) | 13,300 |
<!-- /generated: package_waterfall_pa -->

## 3. Each reform in five answers

**1. Accessory dwelling units (ADUs).** *Question:* allow one small second home on each single-family lot. *Answer:* its row above; the headline counts only ADUs the permit survey counts (detached ones), with attached and converted ADUs shown beside it. *Where and why:* homes appear where lots have room and a small rental pays back its cost; the owner's choice to build drives the size. *How sure:* take-up is team judgement; California's fitted rate sits beside it as an upper reference. *Use it:* compare ADU bills and find the counties with the most lots that qualify.

**2. Missing middle (2 to 6 homes on a lot).** *Question:* allow small apartment buildings where only single houses are allowed. *Answer:* its row above. *Where and why:* on few lots is a new building worth more than the house it replaces. *How sure:* outside counties whose zoning was read, the share of lots zoned for single houses only is judgement. *Use it:* the order of magnitude, statewide.

**3. Transit-oriented density.** *Question:* allow mid-rise buildings near frequent transit. *Answer:* its row above, small. *Where and why:* at today's construction costs and the yields investors ask, a new mid-rise building pays for itself on few sites, even with more floor area and less parking. *How sure:* cost and yield move it most (table below). *Use it:* to see whether a density bonus alone is enough.

**4. Parking reduction.** *Question:* end parking minimums. *Answer:* its row above. *Where and why:* the saving per space not built; transit-rich tracts save most. *How sure:* an upper bound for apartments and 2 to 4 unit buildings (every minimum binds); one-unit townhouses left out; lender response not measured. *Use it:* the size and place of the saving.

**5. Development fee reduction.** *Question:* cut development fees by half (the Challenge's set cut). *Answer:* its row above. *Where and why:* how much of the cut reaches the decision to build, rather than raising land prices. *How sure:* that share is the single largest input (table below). *Use it:* weigh homes added against revenue given up; the public cost per added home is high because most of the cut goes to homes that would have been built anyway.

## 4. How sure

**ADUs or fees first? Too close to call.** The middles are close and the likely ranges overlap, so neither leads. No single input decides it: four inputs flip the order inside their ranges (the share of lots where ADUs are already legal, fee pass-through, the fee cut's first-year response and years to full response), and more flip it at one end of their range (block below).

<!-- generated: near_tie_pa -->
*Generated from `web/public/data/PA/comparisons/ranking.json` (seed 0, 2,000 draws). Each row pins one input at one end of its range, the others central, and lists it only when the order of these two reforms flips. 9 more such rows are in the same saved file.*

Too close to call at the middle: Development fee reduction adds more homes than Accessory dwelling units in 51% of the modeled draws (Monte Carlo standard error 1.1 percentage points, 2,000 draws). Development fee reduction adds more at the central value of Share of eligible lots where an ADU is already effectively legal (15%); Accessory dwelling units adds more if it is below about 14%. Development fee reduction adds more at the central value of Share of a fee cut that reaches the decision to build (50%); Accessory dwelling units adds more if it is below about 47%. Development fee reduction adds more at the central value of First-year permit response to the fee cut as a share of the full yearly response (50%); Accessory dwelling units adds more if it is below about 46%. Development fee reduction adds more at the central value of Years for the permit response to the fee cut to reach its full yearly level (2 years); Accessory dwelling units adds more if it is above about 2.32 years.

| Input | End | Value | Adds more | Accessory dwelling units, middle | Development fee reduction, middle |
|---|---|---|---|---|---|
| `adu.already_legal_share` | low | 9% | Accessory dwelling units | 4,920 | 4,640 |
| `adu.takeup_feasible_annual` | high | 2.5% a year | Accessory dwelling units | 10,900 | 4,640 |
<!-- /generated: near_tie_pa -->

**The input that matters most, per reform.** Each is moved alone from its low to its high value; the Overview lists three per reform.

<!-- generated: top_drivers_pa -->
*Generated from the tornado saved with each reform's run in `web/public/data/PA/runs/`. Each input is moved alone from its low to its high value (Assumption Ledger) while the others stay central; the figures are the five-year homes the reform adds at each end.*

| Reform | Input | Added homes at its low value | At its high value |
|---|---|---|---|
| Accessory dwelling units | Share of feasible lots that add an ADU each year (`adu.takeup_feasible_annual`) | 1,500 at 0.003 | 12,500 at 0.025 |
| Missing middle | Share of feasible lots redeveloped each year (`missing_middle.redevelopment_hazard_annual`) | 97 at 0.0005 | 1,950 at 0.01 |
| Transit-oriented density | Capitalisation rate used to value a finished mid-rise building (`multifamily.cap_rate`) | 1,250 at 0.045 | 0.732 at 0.07 |
| Parking requirement reduction | Extra units a small site can hold when parking is not required (`parking.site_yield_gain`) | 693 at 0 | 1,890 at 0.15 |
| Development fee reduction | Share of a fee cut that reaches the decision to build (`fees.passthrough_k`) | 545 at 0.05 | 10,900 at 1 |
<!-- /generated: top_drivers_pa -->

Take-up and the share of a saving that reaches builders are the largest uncertainties. Each range holds the published evidence the team found; every value, its source and what would change it are in the Assumption Ledger ([Overview, section 2](MODEL_AND_ASSUMPTIONS.md#2-core-assumptions-and-their-rationale)).

**Other states, one line each.** The same method runs, unchanged, where data is thinner, and ranges widen where inputs are missing ([Vermont next to Pennsylvania](MODEL_AND_ASSUMPTIONS.md#34-a-state-with-thin-data-vermont-next-to-pennsylvania)). In Vermont and Wyoming transit-oriented density adds no homes because a mid-rise building does not pay for itself there; in Maine, where about half of the bus stops have measured service, it adds none in its likely range on the measured part. Massachusetts state law already allows one ADU by right in single-family districts (appendix G.3 of the [Technical Appendix](TECHNICAL_APPENDIX.md)).

<!-- generated: state_lines -->
*Generated from the default runs saved in `web/public/data/VT/runs/`, `web/public/data/MA/runs/`, `web/public/data/WY/runs/`. Each range is P10 to P90 of the draws; the middle is P50.*

- **Vermont.** Baseline, homes permitted 2027-2031: 5,480 to 17,700 (middle 12,300). Homes added, middle (likely range), largest first: Development fee reduction 441 (174 to 917); Accessory dwelling units 103 (41 to 222); Parking requirement reduction 71 (30 to 143); Missing middle 4 (1 to 17); adds none: Transit-oriented density. All five together: 663 (340 to 1,200).
- **Massachusetts.** Baseline, homes permitted 2027-2031: 29,900 to 115,000 (middle 66,700). Homes added, middle (likely range), largest first: Development fee reduction 1,850 (706 to 4,180); Accessory dwelling units 1,390 (523 to 3,010); Parking requirement reduction 1,170 (480 to 2,520); Transit-oriented density 1,150 (3 to 3,890); Missing middle 656 (78 to 2,610). All five together: 7,730 (4,220 to 12,700).
- **Wyoming.** Baseline, homes permitted 2027-2031: 4,860 to 17,800 (middle 10,100). Homes added, middle (likely range), largest first: Development fee reduction 337 (133 to 755); Accessory dwelling units 212 (91 to 415); Parking requirement reduction 23 (9 to 51); Missing middle 4 (0 to 27); adds none: Transit-oriented density. All five together: 646 (349 to 1,110).
<!-- /generated: state_lines -->

**What the tool cannot tell you.** Permits, not finished homes; five years only; no answer for one parcel; not who lives in the homes or what they pay; not whether towns comply; no shortage of builders, materials or sewer capacity.

## 5. Use it

**Share and export**, on every screen, gives a brief, a hearing brief, a CSV table, slides and a share link: the same run as this page, dated, with its run id and limits.
