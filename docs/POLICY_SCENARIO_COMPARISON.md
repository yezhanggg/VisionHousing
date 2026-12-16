# Policy Scenario Comparison

**VisionHousing tells a state housing analyst how many more homes a rule change would likely get permitted over five years, where, why, how sure we are, and what would change that answer.**

For readers who are not modellers, in the tool's five answers: **the question, the answer, where and why, how sure, use it.** A script copies every number from the tool's saved runs. Method: [Model and Assumptions Overview](MODEL_AND_ASSUMPTIONS.md).

## 1. The question

What does a state get if it changes one housing rule? The tool counts **homes added**: extra homes given building permits in 2027 to 2031, compared with changing nothing. It helps compare choices; it is not a forecast.

**The baseline** is the benchmark: what happens under **current law** (today's rules, laws already passed, today's economy), carried forward by a rule picked on past years ([method](MODEL_AND_ASSUMPTIONS.md#42-baseline)).

**Pennsylvania bills HB 2186 and SB 1346 did not pass** (session ended 30 Nov 2026). They are kept as what-ifs beside the ADU reform, never added to it.

## 2. The answer (Pennsylvania)

Each answer is a **likely range** (eight in ten simulated futures fall inside it) and a **middle**. Read the middle with its range, never alone. **Change against the baseline** is the result as a share of all homes the state would permit anyway.

<!-- generated: headline_table_pa -->
*Generated from the default runs saved in `web/public/data/PA/runs/` (seed 0, 2,000 draws). Range = P10 to P90 of the draws: eight in ten simulated futures fall inside it. A reform's range is its likely range. The baseline's range is not called likely: its row says how often ranges like it caught the real total in the past. Frozen as of 2026-12-15.*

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

*The baseline row counts all homes permitted with no reform. Every other row counts the homes a reform adds to that, in the same simulated futures. The change against the baseline is worked out in each future, so its middle need not equal the middle homes divided by the middle baseline. Net added homes are shown where the saved run carries them (missing middle and transit-oriented density replace some existing homes); `-` means not in the saved run.*

*Accessory dwelling units: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,570 (1,970-9,030) counted by the permit survey; up to 6,330 if attached ADUs are reported as new units; 8,010 counting every locally authorized ADU.*

*What changed since the first results: [the restatement](restatement_2026-12.md) lists each old and new value with its cause.*
<!-- /generated: headline_table_pa -->

**Reforms together** do not simply add up: a lot is used only once, and one reform's savings help another.

<!-- generated: package_waterfall_pa -->
*Generated from `web/public/data/PA/runs/package.json`. The means (averages) add up step by step: each alone, minus overlap, plus interaction, equals all five together. The middles need not add up: the middle of a sum is not the sum of the middles.*

| Step | Homes, 2027-2031: range (P10-P90) | Mean over the draws |
|---|---|---|
| Each reform alone, added up | 7,440 to 19,100 (middle 12,500) | 13,000 |
| Minus lots counted twice (overlap) | 4 to 124 (middle 31) | 53 |
| Plus savings that help another reform (interaction) | 108 to 616 (middle 249) | 325 |
| Then all five together | 7,600 to 19,500 (middle 12,700) | 13,300 |
<!-- /generated: package_waterfall_pa -->

## 3. Where and why

- **ADUs (a small second home on a single-family lot).** Homes appear where a lot has room and a small rental pays back its cost. How many owners build is team judgement.
- **Missing middle (2 to 6 homes on a lot zoned for one house).** A builder must buy and tear down a house, so homes are added only where the new building is worth more. The share of lots zoned for one house only is team judgement.
- **Transit-oriented density (taller buildings near frequent transit).** A new mid-rise must pay for itself at today's building costs and investors' returns, even with more floor space and less parking. Often it does not.
- **Parking reduction (no parking minimums).** Builders save the cost of spaces they need not build, most near good transit. Lenders and buyers still want parking, so many are still built.
- **Fee reduction (fees cut by half).** What matters is how much of the cut reaches builders rather than raising land prices. Most of the cut goes to homes that would be built anyway, so the public cost per added home is high.

## 4. How sure: the assumptions that matter most

**The input that matters most, per reform:**

<!-- generated: top_drivers_pa -->
*Generated from the tornado saved with each reform's run in `web/public/data/PA/runs/`. Each input is moved alone from its low to its high value (Assumption Ledger) while the others stay central; the figures are the five-year homes the reform adds at each end.*

| Reform | Input | Added homes at its low value | At its high value |
|---|---|---|---|
| Accessory dwelling units | Share of feasible lots that add an ADU each year | 1,500 at 0.3% a year | 12,500 at 2.5% a year |
| Missing middle | Share of feasible lots redeveloped each year | 97 at 0.05% a year | 1,950 at 1% a year |
| Transit-oriented density | Capitalisation rate used to value a finished mid-rise building | 1,250 at 4.5% a year | under 1 at 7% a year |
| Parking requirement reduction | Extra units a small site can hold when parking is not required | 693 at 0% | 1,890 at 15% |
| Development fee reduction | Share of a fee cut that reaches the decision to build | 545 at 5% | 10,900 at 100% |
<!-- /generated: top_drivers_pa -->

How many owners build, and how much of a saving reaches builders, are the largest unknowns. Each range holds the published evidence found ([Overview, section 2](MODEL_AND_ASSUMPTIONS.md#2-core-assumptions-and-their-rationale)).

**ADUs or fees first?** How often each adds more, and the inputs that flip the order:

<!-- generated: near_tie_pa -->
*Generated from `web/public/data/PA/comparisons/ranking.json` (seed 0, 2,000 draws). Each row is one input that, moved on its own while the others stay central, changes which of these two reforms adds more. 7 more such rows are in the same saved file.*

Too close to call at the middle: Development fee reduction adds more homes than Accessory dwelling units in 51% of the modeled draws (give or take 1.1 percentage points of simulation noise, the Monte Carlo standard error; 2,000 draws).

| Input | The order flips when the input is | Then this adds more |
|---|---|---|
| Share of eligible lots where an ADU is already effectively legal | below about 14% | Accessory dwelling units |
| Share of a fee cut that reaches the decision to build | below about 47% | Accessory dwelling units |
| First-year permit response to the fee cut as a share of the full yearly response | below about 46% | Accessory dwelling units |
| Years for the permit response to the fee cut to reach its full yearly level | above about 2.32 years | Accessory dwelling units |
<!-- /generated: near_tie_pa -->

**Other states.** The same method runs where data is thinner, with wider ranges. Vermont, the thin-data test, sits beside Pennsylvania in the [Overview, section 3.4](MODEL_AND_ASSUMPTIONS.md#34-a-state-with-thin-data-vermont-next-to-pennsylvania); all ten states are in appendix G of the [Technical Appendix](TECHNICAL_APPENDIX.md). Where transit-oriented density adds no homes in a state, a mid-rise building does not pay for itself there.

**What the tool cannot tell you.** Finished homes (it counts permits). Effects after five years. Answers for a single lot. Who lives in the new homes or what they pay. Whether towns comply. Shortages of builders, materials or sewer capacity. Reform ranges are simulated, not checked against past reforms.

## 5. Use it

**Share and export** on every screen gives a brief, a hearing brief, a CSV table, slides and a share link, from the same dated run.
