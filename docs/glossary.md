# Glossary

Plain definitions of the terms used in the tool and the documents.

| Term | Meaning |
|---|---|
| **ADU** | Accessory dwelling unit. A small second home on the same lot as a house. It can be a separate building (detached), built onto the house (attached), or made inside it (a conversion). The headline counts detached ADUs, the kind the permit survey counts. The benchmark reform allows one ADU of at least 600 sq ft per single-family lot. |
| **Missing middle** | Buildings with 2 to 6 homes, such as duplexes, triplexes and small apartment buildings. Common before the mid-1900s, now often not allowed on single-family lots. |
| **FAR** | Floor area ratio. Total floor area of a building divided by the area of its lot. A FAR of 2 on a 5,000 sq ft lot allows 10,000 sq ft of floor space. |
| **Pro forma** | A simple budget for a building project: what it costs to build and what it earns. If earnings cover costs and a normal return, the project "pencils out". |
| **Break-even** | The rent or home value at which a project just pays for itself. |
| **Baseline** | What happens under today's rules and economics, with no reform. Each reform is measured against it. |
| **P10, P50, P90** | Points in the range of results over the model's draws. P50 is the middle value. One draw in ten is below P10 and one in ten is above P90. This describes the model's draws, not a promise about the real world. How often past baseline ranges caught the real total is shown with each baseline (it was lower than eight in ten for county ranges). |
| **Likely range** | The span from P10 to P90 of a reform's added homes. The tool reports ranges, not single numbers. The baseline's range is not called likely, because past ranges like it caught the real total less often than eight in ten. |
| **Middle value (P50)** | The middle of the draws. Read it with its range, never alone. |
| **Rounding** | Every number the tool shows is rounded to three significant figures (4,573 shows as 4,570), the same way on every screen, slide, brief and document table. The full value is kept and shown under "explain this number". Formulas, the baseline card's diagnostics and data totals (permits counted, past cases) print exact values, so they can be checked by hand. The restatement's Published and Restated cells also print the engine's own figures (two decimals for small counts), so each cell can be matched to its saved run record to the last printed place; its effects use the three-figure rule. Shares of draws are whole percents with their Monte Carlo standard error. |
| **Too close to call at the middle** | Said for any two ranked reforms whose likely ranges overlap and where neither adds more in a clear majority of the draws (one adds more in 40% to 60% of them). The share is given beside it. |
| **Tier** | How rich the data behind a number is. Tier 0 uses national public data only. Tier 1 adds statewide layers such as building footprints. Tier 2 adds local parcel or zoning data. |
| **Take-up** | The share of lots where a reform's new option is feasible that actually get built on each year. The most uncertain input. |
| **Fitted to real places** | A take-up range fitted to what real places did (California's ADU permits), through a bridge whose feasible share is bounded, not measured. Its Alternatives row is tagged **upper reference, fitted to California**; every other row is tagged **team judgement**. A fitted row is never the headline and never the widest swing. |
| **Upper reference** | A value that sits at the high end of what is plausible for most states, shown so a reader can see how far the answer could go. Not an expectation. |
| **Thin data** | The tag on a state whose range was not checked in the hold-out reliability study (Ohio, North Carolina and Michigan in this edition). Its baseline rule is still picked by the same back-tested rule contest as every other state's. Separately, the documents say which states run on national default ranges for the reform inputs (Ohio and Michigan). |
| **State right in the baseline** | An enacted state law that already does part of what a reform asks, with a start date in the five years. It holds with or without the reform, so it is in the no-reform baseline, and the reform counts only what goes beyond it (North Carolina's 2026 ADU and parking laws). |
| **Feasible share** | The share of a tract's homes or lots where a project pays off, from the pro forma. A tract can be 38% feasible. It is a share, not a yes or no. |
| **Permits** | Building permits. Official approval to build. The tool's outcome is housing units authorized by building permits, as counted by the Census Bureau's Building Permits Survey. |
| **Census tract** | A small statistical area, usually with 1,200 to 8,000 people. The model computes by tract. |
| **Major transit stop** | A rail or other fixed-guideway station, or a bus stop with at least 64 weekday departures. |
| **Assumption ledger** | The single file (`assumptions/parameters.yaml`) that holds every number the model needs but cannot read from data, with its range and source. |
| **Monte Carlo** | Running the model many times, each time drawing inputs from their ranges, to get a range of results. |
| **Tornado chart** | A chart that ranks inputs by how much the result moves when each one goes from low to high. |
| **Back-test** | Running a rule or the model on past years, using only what was known at the time, and checking its range against what was actually permitted. |
| **Data pack** | The set of cleaned tables for one state that the engine reads, built by `make data`. |
| **Draw** | One run of the model with one plausible value of every uncertain input. A run has 2,000 draws by default. |
| **Seed** | The number that starts the random draws. The same seed gives the same numbers. |
| **Paired draws** | The baseline, every reform and every variant use the same input values draw by draw, so a difference is taken inside each draw. A share such as "in X% of the modeled draws" comes from those paired differences. |
| **Monte Carlo standard error** | How much a share or a middle value could move with a different seed. It shrinks as the number of draws grows. |
| **Run id and fingerprint** | A run's label: state, run key, the first characters of the code, data and assumption fingerprints (hashes), seed and draws. The same id gives the same numbers. |
| **Benchmark** | One of the five reforms exactly as the Challenge defines it. Benchmarks never change. |
| **Named variant** | An alternative reading of a benchmark, with a name, run on the same seed and draws and shown beside it, never in its place. |
| **Package** | Several reforms run together. **Overlap** removes lots counted by two reforms; **interaction** adds savings from one reform that help another. |
| **Permit survey scope** | What the Census Bureau's Building Permits Survey counts: new housing units. The baseline and every headline use this scope. |
| **Work type** | How a permit classes the work: a new building, an addition or a conversion. Some ADUs are additions or conversions, which the permit survey may not count. |
| **As-of date** | The date the law and data are read on. A law counts only if it is in force on that date. |
| **Not measured** | A value the tool could not measure. It shows no number, is never counted as zero, and is left out of rankings and shares. |
| **Funnel** | The steps from eligible lots to homes counted: eligible, with room, feasible, built, net added, counted in the headline. |
| **Binding constraint** | The funnel step that stops most of the homes. |
| **Nowcast** | An estimate of the current year from the months published so far. Shown beside the baseline; no estimate uses it. |
| **Pass-through** | The share of a cost saving that reaches the decision to build, rather than raising land prices. |
| **Elasticity** | How much building responds to a change in cost or value, in percent per percent. |
| **Capitalisation rate** | The yearly net rent of a building divided by its value. Investors use it to price rental buildings. |
| **Walkshed** | The area within a walking distance of a stop along streets, not in a straight line. |
| **Pareto set** | The choices where no other choice is better on every measure at once. |
| **Relative width** | A range's width as a multiple of its middle value: (P90 - P10) / P50. |
| **Context** | Background facts about a place (migration, jobs, buyers, a county screen, sun and shade). Shown beside the estimate; never used in it. |
| **Pattern** | A pre-declared comparison of county pairs in the context facts. A prompt for a question, not a finding. |
