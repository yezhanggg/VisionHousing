# Model and Assumptions Overview

> **Where the numbers come from.** A script (`scripts/gen_docs_tables.py`) writes every result and assumption value in this overview from the Assumption Ledger, the source registry and the tool's saved runs. `make docs` fails if one is out of date. Other figures are set by the Challenge, are fixed definitions, or cite their source.

This overview says what the tool does and why, in plain words. The detail is in the [Technical Appendix](TECHNICAL_APPENDIX.md) (sections A to G): the full ledger tables, the baseline method in full, the transit rules, the validation work and the notes for other states. The plain comparison of the reforms is in [`POLICY_SCENARIO_COMPARISON.md`](POLICY_SCENARIO_COMPARISON.md). Every source is documented in [`DATA_PROVENANCE.md`](../DATA_PROVENANCE.md). More terms are defined in the [glossary](glossary.md).

**Words used often.**

- **Baseline**: what happens if no rule changes.
- **Reform** (or scenario): one rule change, such as allowing a small second home on a lot.
- **Permit**: the building permit a town issues before a home is built. The tool counts permitted homes.
- **Tract**: a census tract, a small area of a few thousand people. Counties are made of tracts.
- **Draw**: one simulated future. In each draw, every uncertain input takes a value from its range.
- **Likely range**: the span that holds eight in ten draws. Its low end is P10, its middle P50 and its high end P90.
- **Pro forma**: a simple budget for one building: what it costs to build and what it is worth when done. If it is worth more than it costs, it "pays for itself".
- **Take-up**: the share of lots where an owner actually builds, each year.

## 1. Purpose and scope

**Purpose.** VisionHousing tells a state housing analyst how many more homes a rule change would likely get permitted over five years, where, why, how sure we are, and what would change that answer.

Every screen, export and document gives five answers, in the same order. This overview follows them:

1. **The question**: which rule, which state, what is counted, and what current law already allows (this section; scenarios in section 4.5).
2. **The answer**: homes added against the baseline, as a likely range and a middle (section 4.6).
3. **Where and why**: which counties gain, which step stops most homes, and which inputs move the answer (section 4.7; drivers in section 6).
4. **How sure**: the evidence behind each input, the tests on past years, what is team judgement, and which input could change the order of the reforms (section 4.8; limits in section 5).
5. **Use it**: the brief, table, slides and share link, all from the same dated run (section 4.9; users in section 7).

**Outcome measure.** Every number in the tool uses this one definition:

> **Additional new housing units authorized by building permits in the five calendar years 2027–2031**, for one state, against a no-reform baseline.

- The baseline is the same count with no reform: all homes permitted in 2027–2031.
- A reform's number is the difference from the baseline, in the same simulated future.
- Each five-year total is also split by year (appendix E).
- Missing middle and transit-oriented density tear down some existing homes. For them, the net change in homes (new homes minus homes torn down) is shown beside the permits.
- Every run states its as-of date, the dates of its data and laws, and the economic conditions it holds fixed ([`docs/methods/outcome.md`](methods/outcome.md)).

Why count permits:

- One agency publishes them every year, for every county, with one definition (the Census Bureau's Building Permits Survey).
- They go back to 1990, so the baseline can be tested against the past.
- They react to policy faster than finished homes do, so a five-year window can see the effect.
- Limit: a permit is not a finished home. Some permitted homes are never built. Some are finished after 2031.
- ADUs (accessory dwelling units: small second homes on a lot) need care. Many towns permit an ADU as an addition or a conversion, not as a new home, and the survey counts only new homes. So the ADU headline counts only detached ADUs, which the survey counts. That keeps it the same kind of count as the baseline. Two wider counts are shown beside it, never added to it: "counting attached ADUs too" (counted only if the permit office files them as a new building) and "all locally authorized ADUs" (this adds ADUs made inside the house). One setting controls this: `headline_scope.adu` in `assumptions/outcome.yaml` ([`docs/methods/adu.md`](methods/adu.md)).

**Geography.** The model works by census tract and reports by county and by state. It gives no result for a single lot or address.

**States.** Pennsylvania in depth. Vermont runs on the same code as the test of a state with thin data (section 3.4). Massachusetts, Wyoming, Ohio, North Carolina, Michigan, Oregon, Washington and Maine are set up with the same commands (section 3.5, appendix G). The method is built to run for every state. Where data is thinner, the ranges are wider (section 3.3).

**Scenarios in scope.**

| Scenario | Status |
|---|---|
| Baseline (current rules and economics) | Built |
| 1 · Accessory dwelling units (ADUs) | Built, with named variants |
| 2 · Missing middle (2 to 6 units) | Built, with named variants |
| 3 · Transit-oriented density | Built, with named variants |
| 4 · Parking reduction | Built, with named variants |
| 5 · Development fee reduction | Built, with named variants |
| Pennsylvania HB 2186 (ADU bill) | Built (Pennsylvania only); did not pass (session ended 30 Nov 2026), kept as a what-if |
| Pennsylvania SB 1346 variant (ADU bill) | Built (Pennsylvania only); did not pass (session ended 30 Nov 2026), kept as a what-if |

Scenario definitions live in `assumptions/scenarios.yaml`; named variants in `assumptions/variants.yaml`.

**Timing.** Reforms take effect on January 1, 2027. Take-up grows over the five years.

**What the tool is not.** It is not a forecast and not an official state document. It is decision support: it helps people compare choices.

## 2. Core assumptions and their rationale

The model needs some numbers it cannot read from data, such as how many owners will build. Each such number lives in one file, the **Assumption Ledger** (`assumptions/parameters.yaml`). None is written in code. Each entry has a central value, a low value and a high value; the shape of its range; its kind, source and reason; and a note on what evidence would change it ([`docs/modules/ledger.md`](modules/ledger.md)). There are four kinds:

- **Benchmark**: set by the Challenge (for example, fees of $50,000 per unit, cut by half).
- **Sourced**: read from a cited publication, with its web address and the date it was read.
- **Calibrated**: fitted to data by a test whose rules were written down before its result was seen.
- **Judgement**: the team's own documented choice. Its range is wide on purpose, with a note on what evidence would narrow it. Most entries are of this kind; the counts are below.

<!-- generated: ledger_evidence_counts -->
*Generated from `assumptions/parameters.yaml`.* The Assumption Ledger holds 326 entries. By kind: judgement 300, sourced 16, benchmark 9, calibrated 1. By status: draft 302, sourced 24. 267 of the 300 judgement entries cite no source (an empty `source` list): their ranges rest on the team's reasoning, written in each entry's rationale.
<!-- /generated: ledger_evidence_counts -->

### 2.1 Benchmark assumptions set by the Challenge

| Reform | Assumption |
|---|---|
| ADUs | One ADU on parcels with an existing single-family building. Detached and semi-detached ADUs of at least 600 sq ft allowed. No additional parking |
| Missing middle | 2 to 6 units on parcels now restricted to single-family use. Up to three storeys. Setbacks and lot coverage non-binding |
| Transit-oriented density | More height or floor area near major transit stops. Parking reduced |
| Parking reduction | Residential parking minimums reduced or removed |
| Fee reduction | Fees total $50,000 per unit and are cut by 50% |

### 2.2 Choices the team made

| Choice | What the model does | Why |
|---|---|---|
| Major transit stop (benchmark preset) | A rail station, or a bus stop with at least a set number of weekday departures (`parking.transit_bus_min_departures`) | A simple, countable test that separates frequent service from ordinary bus stops |
| Distance to a major stop | A straight-line circle around each stop: a set distance for rail, a smaller one for frequent bus (`parking.transit_rail_radius_miles`, `parking.transit_bus_radius_miles`). The user can pick a quarter, a half or three quarters of a mile | Common walking distances. The choice shows how much the answer depends on distance |
| TOD variant: frequent bus and walking distance | Rail, or a bus that comes at least every set number of minutes in both weekday rush hours (`tod.frequent_bus_max_headway_min`). Distance is a half-mile walk along real streets (OpenStreetMap); a quarter and three quarters of a mile are shown as tests | Rush-hour frequency is what riders feel. A walk along streets does not cross rivers or highways (appendix C) |
| Parking still built after reform | A share of the spaces once required, lower near good transit than elsewhere (`parking.share_still_built_transit_rich`, `parking.share_still_built_elsewhere`) | Lenders and buyers still want parking, most of all where transit is weak |
| Fee view | The Challenge's $50,000 per unit. A second, labelled view uses an assumed Pennsylvania fee level, which is team judgement, not a fee survey (`fees.pa_assumed_fee_per_unit_judgement`) | Keeps the benchmark comparable and adds a local reality check |
| Fees in the missing-middle and TOD pro formas | The Challenge's $50,000 per new unit (`fees.fee_total_per_unit`) is a cost in both building budgets, so it helps decide whether a fourplex or a mid-rise pays for itself. The value is fixed, so no sensitivity chart shows it | The benchmark sets one fee level so results compare. It also lets the fee cut help missing middle when reforms are combined, and it is one reason ADUs rank far above missing middle |
| Fees on ADUs | The ADU budget uses its own permit fee and utility hook-up fee (`adu.permit_fee`, `adu.utility_connection_fee`), not the $50,000 benchmark | The benchmark fee is for a new home on its own lot. An ADU owner pays a homeowner's permit and hook-up fees |
| Modelled ADU size | One ledger entry, `adu.unit_size_sqft`, used by every ADU run (the benchmark, HB 2186 and SB 1346). Its central value is the benchmark minimum, 600 sq ft, so every central-value calculation (for example the starting point of the sensitivity chart) uses 600 sq ft. In the simulated futures the size is drawn from the ledger range, which starts at 600 sq ft and lets some owners build larger (values in section 2.3) | The benchmark sets a minimum, not a size. One entry in every ADU run means ADU scenarios differ in which lots qualify, not in size |

### 2.3 Key assumptions (generated)

The table lists the benchmark choices above and the inputs that move the results most (section 6). The other ledger entries, with their reasons and what would change them, are in appendix A.

<!-- generated: key_assumptions -->
| Id | Label | Central | Low | High | Unit | Kind | Rationale |
|---|---|---|---|---|---|---|---|
| `adu.unit_size_sqft` | Floor area of the modelled ADU | 600 | 600 | 900 | sq ft | judgement | The pro forma prices a unit at the benchmark minimum, with some owners building larger. The same size is used in every ADU scenario so that differences between scenarios come from eligibility, not size. |
| `adu.already_legal_share` | Share of eligible lots where an ADU is already effectively legal | 0.1 | 0.05 | 0.25 | share | judgement | The default for any state without its own value. Pennsylvania replaces it from its town-rule index (assumptions/calibration/adu_legal_share.yaml); Vermont, whose state law already requires towns to allow ADUs, replaces it from assumptions/calibration/already_legal_vt.yaml. Lots where ADUs are already allowed by right add nothing under the reform. In states without an ADU preemption law, 25 of 196 cities of 100,000 or more (13%) had permissive ADU rules in April 2026, and smaller places tend to be more restrictive, so 10% is the central value. The range runs from 5% to 25%, because a state with a strong preemption law has most lots already legal and needs its own value. |
| `adu.takeup_feasible_annual` | Share of feasible lots that add an ADU each year | 0.01 | 0.003 | 0.025 | share per year | judgement | The main behavioural parameter. About 1% a year of lots where an ADU fits and pays is consistent with the order of magnitude seen after reform: Seattle's permits rose to about 3.5 times the pre-reform rate (about 910 a year in 2022-2024), Massachusetts approved 1,224 ADUs in its first by-right year and 2,084 in eighteen months, and permissive cities outside California issued 26 permits per 100,000 residents in 2025. None of these is measured per feasible lot, so the range is not narrowed. The California fit (adu.takeup_feasible_annual_ca_fit, assumptions/calibration/takeup_fit.yaml) is shown beside the headline as an upper reference and does not set this range: California pairs strong state law with very high rents, and the feasible share it divides by is bounded, not measured. |
| `adu.nonfinancial_share` | Share of fitting lots where an owner builds for family use regardless of rent | 0.05 | 0.01 | 0.15 | share | judgement | Some ADUs house relatives or the owners themselves, so they are built even where rent would not cover cost. This is added to the financially feasible share. |
| `adu.hard_cost_per_sqft` | Construction cost of a new detached ADU per square foot | 250 | 175 | 375 | $/sq ft | judgement | Team judgement. No free public survey of ADU costs in Pennsylvania was found, and no cost survey is attached to this entry. The central value is the team's reading of reported California owner costs, not a figure read here from a source; the range is wide and skewed up for small-unit cost premiums and 2026 prices. |
| `missing_middle.sf_only_zoned_share` | Share of detached single-family homes on lots zoned for one home only (counted by homes, not land) | 0.75 | 0.5 | 0.9 | share | judgement | Team judgement, bounded; not measured. The share counts homes, not land: of the detached single-family homes standing today, the share on lots whose zoning district allows only one home by right. No state has a count by homes. Land and district figures are context only (see the citation); land shares likely run above home shares, because single-family-only districts have larger lots. Most single-family homes are taken to sit in zones that allow nothing else, while older boroughs and cities often allow two units already. |
| `missing_middle.redevelopment_hazard_annual` | Share of feasible lots redeveloped each year | 0.003 | 0.0005 | 0.01 | share per year | judgement | Redevelopment needs a sale and a builder, so it is rare: well under 1% of feasible lots a year. Early results of gentle-density reforms were mostly small: Minneapolis permitted 317 homes in 2-4 unit buildings in 2020-2025 after its 2040 plan (evidence library entry ev.missing_middle.minneapolis_2040), while Portland's first year under its infill rules was larger (271 middle-housing units; ev.missing_middle.portland_rip_2021). Neither is counted per feasible lot, so the rate is team judgement. |
| `missing_middle.cap_rate` | Capitalisation rate used to value the finished building | 0.06 | 0.05 | 0.075 | share per year | judgement | Net operating income divided by value for small rental buildings; moves with interest rates. |
| `parking.transit_bus_min_departures` | Weekday departures that make a bus stop a major transit stop | 64 | 64 | 64 | departures per weekday | judgement | The benchmark rule: a major transit stop is a fixed-guideway station, or a bus stop with at least 64 weekday departures (about every 15 minutes over 16 hours). Design choice: a rule of the method, not a measured value, so no source is attached. |
| `parking.transit_rail_radius_miles` | Distance around a rail station counted as near transit | 0.5 | 0.5 | 0.5 | miles | judgement | The benchmark rule: half a mile, straight line, for fixed-guideway stations. Design choice: a rule of the method, not a measured value, so no source is attached. |
| `parking.transit_bus_radius_miles` | Distance around a frequent bus stop counted as near transit | 0.25 | 0.25 | 0.25 | miles | judgement | The benchmark rule: a quarter mile, straight line, for frequent bus stops. Design choice: a rule of the method, not a measured value, so no source is attached. |
| `tod.upzoned_far` | Floor area ratio allowed near major stops after the reform | 2.5 | 2.5 | 2.5 | floor area / lot area | judgement | The reform's definition, not an uncertain number. FAR 2.5 with 850 sq ft apartments and 82% net floor area is about 105 homes per acre, inside California SB 79's 80-120 per acre floors. Change it to study a stronger or weaker upzoning; 0 (or anything at or below today's allowed FAR) adds nothing. |
| `multifamily.cap_rate` | Capitalisation rate used to value a finished mid-rise building | 0.055 | 0.045 | 0.07 | share per year | judgement | Larger, newer apartment buildings trade at somewhat lower cap rates than small ones. |
| `parking.share_still_built_transit_rich` | Share of formerly required spaces still built, transit-rich tracts | 0.6 | 0.45 | 0.75 | share | judgement | After minimums are removed, projects near frequent transit still build most of the spaces once required, because lenders and buyers still want parking. In Seattle's reformed areas (2012 to 2017) developments built about 40% fewer spaces than the old rules required, so about 60% were still built (evidence library entry ev.parking.seattle_2012). That is one large, transit-rich city; the range around it is team judgement. |
| `parking.share_still_built_elsewhere` | Share of formerly required spaces still built, other tracts | 0.925 | 0.85 | 1 | share | judgement | Away from transit, most projects keep building close to the old minimum, so the saving is small. The 85-100% range is team judgement. It leans on Buffalo, which removed minimums citywide in 2017: fewer than half (47%) of 36 major developments built fewer spaces than the old minimum, and single-use projects in total built more (evidence library entry ev.parking.buffalo_2017, read in the abstract only). |
| `supply.elasticity_medium_run` | Medium-run supply response to a change in profit per unit | 1 | 0.3 | 2 | ratio | judgement | Percent change in permitted units for a 1% change in the value-to-cost margin. Published metropolitan housing-supply elasticities for older northeastern metros mostly sit between about 0.5 and 2 (the two studies cited); 1.0 is a neutral central value. A cross-check against a long-difference estimate from permits and prices was planned and not run before submission, so the value stays team judgement. |
| `supply.saving_passthrough_k` | Share of a cost saving that reaches the decision to build | 0.5 | 0.2 | 0.9 | share | judgement | Part of any cut in fees or parking cost is captured by landowners as higher land prices rather than turning into more homes. Half is a neutral start (team judgement); the range is wide because the evidence on who bears fees is mixed (evidence library entry ev.fees.florida_incidence, a secondary summary). |
| `fees.passthrough_k` | Share of a fee cut that reaches the decision to build | 0.5 | 0.05 | 1 | share | judgement | Who gains from a fee cut is the most uncertain step of the fee reform. If landowners raise land prices by the full saving, almost nothing reaches the build decision (near 0); if land prices do not move, all of it does (1). Studies of fee incidence point both ways: lot prices fell by about the size of the fee in Dade County, Florida, by about a tenth of it across 43 Texas cities, and a 61-county panel found the effect only in some cases (evidence library entry ev.fees.florida_incidence, as summarised by Burge, 2012). So the range is team judgement, kept wider than the general pass-through share, and this parameter leads the fee tornado. |
<!-- /generated: key_assumptions -->

**The whole ledger, by kind and status:**

<!-- generated: ledger_summary -->
| Count by | Value | Entries |
|---|---|---|
| kind | benchmark | 9 |
| kind | calibrated | 1 |
| kind | judgement | 300 |
| kind | sourced | 16 |
| status | draft | 302 |
| status | sourced | 24 |
| all | entries | 326 |

*Ledger fingerprint `0e6d017ee3a1`.*
<!-- /generated: ledger_summary -->

**How the judgement ranges were set.**

- Each judgement range is wide on purpose. It is wide enough to hold the values in the published evidence the team found (`assumptions/evidence.yaml`, [`docs/methods/evidence.md`](methods/evidence.md)), and wider still where evidence is thin.
- Take-up rates are checked against places that passed similar reforms and published permit counts, and against ADU rates seen in California (appendix F.2).
- The share of a cost saving that reaches the decision to build is set from studies of who keeps a fee or cost saving: the builder or the landowner.
- Each range is then moved one at a time in the sensitivity tests, so a reader can see which ones matter (section 6).

## 3. Data sources and data cleaning steps

All data is public, and none of it is stored in the repository. Almost all of it is downloaded by script from the publisher (`make data STATE=PA`). Each source is listed once in `src/visionhousing/data/sources.yaml`. Each download is logged in `data/manifest.json` with a SHA-256 checksum (a fingerprint of the file), so a later run can show it used the same files.

Four kinds of input are not downloaded by script. Each is named in [`DATA_PROVENANCE.md`](../DATA_PROVENANCE.md):

- **Four Massachusetts files.** www.mass.gov serves them only to a person's browser, so they are saved by hand and read from the saved copy.
- **North Carolina's certified population estimates.** OSBM's site refuses scripted downloads, so the file is saved by hand. Its SHA-256 is checked against `state_estimates.EXPECTED_SHA256` before it is read. Washington's OFM file is downloaded by script and checked the same way. Both give city sizes for the state laws in the benchmark, because the statutes name these counts.
- **Readings of ordinances, statutes and bills.** A person reads them and cites them in `assumptions/law/`.
- **The ADU fit table.** It was measured once, outside the product; `make data` does not rebuild it.

### 3.1 Sources

The full table is generated in [`DATA_PROVENANCE.md`](../DATA_PROVENANCE.md) from the same registry the download script reads. It gives one row per source: publisher, version, date read, licence, cleaning steps and known limits. The core sources are:

| What it gives the model | Source (publisher) |
|---|---|
| Permits by county, year and building size (the outcome and the baseline) | Building Permits Survey (U.S. Census Bureau) |
| Homes, home values, rents, incomes by tract | American Community Survey 5-year estimates (U.S. Census Bureau) |
| Tract and county outlines; housing density and a lot-size stand-in | Cartographic boundary files and TIGER/Line blocks (U.S. Census Bureau) |
| Price trends | House Price Index, county and tract (Federal Housing Finance Agency) |
| Mortgage rate | Primary Mortgage Market Survey (Freddie Mac) |
| Rent benchmarks | Fair Market Rents (U.S. Department of Housing and Urban Development) |
| Construction pay by county (built into the pack and shown; no pro forma reads it yet, see section 5) | Quarterly Census of Employment and Wages, construction (U.S. Bureau of Labor Statistics) |
| Transit stops and schedules | National Transit Map (U.S. DOT, Bureau of Transportation Statistics); schedule feeds listed in the Mobility Database catalog (MobilityData) |
| Street network for walking distance | OpenStreetMap (ODbL; attribution and share-alike apply, see `DATA_PROVENANCE.md`) |
| State and local rules | Pennsylvania bills and the Municipalities Planning Code; municipal zoning ordinances, read and cited; Vermont and Massachusetts statutes |

### 3.2 Cleaning steps

| Step | What it does | Where it is explained |
|---|---|---|
| Safe download | Retries a busy server. Stops on a bad request. Never keeps a half-finished file. Removes any key from logs | `docs/modules/data_fetch.md` |
| Permits | Reads the county yearly files by column name. Keeps the flags that mark reported and estimated counts. Arranges the data by county, year and building size | `docs/modules/bps.md` |
| Survey tables | Checks each variable's label against the survey year. Keeps the margins of error. Handles the codes for missing values | `docs/modules/acs.md` |
| Bracket shares | The census publishes home values and rents in brackets (for example, $200,000 to $250,000). This step turns them into the share of homes above a break-even price, spreading homes evenly inside each bracket | `docs/modules/brackets.md` |
| Blocks | Reads only the table part of the census block file. Works out housing density and a stand-in for lot size in each tract | `docs/modules/blocks.md` |
| Transit stops | Keeps the stops that pass the major-stop test. Measures distance from the centre of each block. Builds walking areas along streets for the TOD variants | `docs/modules/transit.md`, `docs/modules/transit_walk.md` |

### 3.3 Data tiers

Every number shows the tier of data behind it. A higher tier means more local data.

| Tier | What it means |
|---|---|
| 0 | National public data only (permits, the census survey, blocks, transit stops). Available for every state |
| 1 | Adds state-level sources: the state's own already-legal table (state law or a town-rule index), state construction pay |
| 2 | Adds local sources: verified ordinance readings, lot measurements, network walksheds, county construction pay |

The inputs and their tiers are listed in `assumptions/data_tiers.yaml`. A hide-the-data test runs Pennsylvania with the upper tiers hidden and reports how far the answer moves (appendix G.1). Construction pay is listed as a tier input, but no estimate reads it today (section 5). So hiding it moves nothing.

### 3.4 A state with thin data: Vermont next to Pennsylvania

The method must also run where data is sparse. We ran it, unchanged, for **Vermont** (`make data STATE=VT`, then `make export-static STATE=VT`). Both states are on the static site.

Vermont is small and has far less local data than Pennsylvania:

- Town zoning rules were read for a few towns only, and they are used only in named variants.
- No county parcel (lot) files, and no pending bills read.
- Some national files are thin too: the Bureau of Labor Statistics withholds Vermont's statewide construction pay.
- One state law is read. Vermont law already makes one ADU with a single-family home a permitted use, and duplexes wherever year-round homes are allowed (24 V.S.A. § 4412(1)(D) and (1)(E); duplexes since July 1, 2026, an allowed use before that).
- Where an input is missing, the code falls back to a documented default instead of failing. Appendix G.2 lists each fallback, and the inputs available, used and missing in each state.

<!-- generated: law_readings -->
*Generated from `assumptions/law/municipal_rules.yaml` and `assumptions/law/local_readings.yaml`.* Local zoning rules read and verified from each place's own published text (each reading cites a short quote and where it sits in the text): Pennsylvania: 174 municipalities (112 of them through county ordinances), plus 3 drafts that count for nothing; Vermont: 11 towns and cities (3 more could not be read: Brattleboro (town), St. Albans (city), Williston (town)); Wyoming: Laramie (city); Teton County (unincorporated) only in its former text (superseded); parking minimums only: Ohio: Medina (city), Cleveland Heights (city), Shaker Heights (city), Youngstown (city), North Canton (city), Berea (city), Piqua (city); Maine: Kennebunk (town), Freeport (town), Dover-Foxcroft (town), Cranberry Isles (town), Lewiston (city); North Carolina: Jacksonville (city), Brunswick County (unincorporated), New Hanover County (unincorporated), Pender County (unincorporated). The Vermont readings enter only named variants (`vt_missing_middle_town_bylaws`, `vt_parking_town_bylaws`, `adu_readings_by_municipality`), never a benchmark headline. The Wyoming readings enter only named variants (`wy_parking_local`), never a benchmark headline. The Ohio readings enter only named variants (`oh_parking_local`), never a benchmark headline. The Maine readings enter only named variants (`me_parking_local`), never a benchmark headline. The North Carolina readings enter only named variants (`nc_parking_local`), never a benchmark headline.
<!-- /generated: law_readings -->

**How much wider the likely ranges are.** Width is the span from P10 to P90 divided by the middle value. Dividing by the middle lets states of different size be compared:

<!-- generated: sparse_state_comparison -->
*Generated from the default runs saved in `web/public/data/{PA,VT}/runs/` (seed 0, default draws). Width = (P90 - P10) / P50. Added units for a reform; permitted units for the baseline. The percent of baseline is the run's own per-draw record (`pct_change`, the middle of 100 x added / baseline in each draw), not one middle divided by another.*

| Run | PA likely range (units, 2027-2031) | PA width | VT likely range (units, 2027-2031) | VT width | VT width / PA width |
|---|---|---|---|---|---|
| Baseline (no change) | 55,900 to 154,000, middle 126,000 | 0.77 | 5,480 to 17,700, middle 12,300 | 0.99 | 1.28x |
| Accessory dwelling units | 1,970 to 9,030, middle 4,570 (4.18% of baseline) | 1.54 | 41 to 222, middle 103 (0.912% of baseline) | 1.76 | 1.14x |
| Missing middle | 119 to 1,890, middle 560 (0.525% of baseline) | 3.15 | 1 to 17, middle 4 (0.039% of baseline) | 3.60 | 1.14x |
| Transit-oriented density | 2 to 1,300, middle 314 (0.299% of baseline) | 4.14 | 0 to 0, middle 0 (0% of baseline) | - | - |
| Parking requirement reduction | 486 to 2,040, middle 1,080 (0.986% of baseline) | 1.44 | 30 to 143, middle 71 (0.638% of baseline) | 1.60 | 1.10x |
| Development fee reduction | 1,870 to 9,310, middle 4,640 (4.37% of baseline) | 1.60 | 174 to 917, middle 441 (4.07% of baseline) | 1.68 | 1.05x |
| All five together | 7,600 to 19,500, middle 12,700 (11.8% of baseline) | 0.94 | 340 to 1,200, middle 663 (6.13% of baseline) | 1.30 | 1.39x |
<!-- /generated: sparse_state_comparison -->

**What this means for a policymaker.**

- *The method travels.* Every reform ran on national files alone, and county results add up to the state total, as in Pennsylvania.
- *Most of the width comes from the assumptions* (take-up, costs, rents). They are just as uncertain in both states. A state's own *measurements* of lot fit and town rules narrow ranges more than extra national data does.
- *A zero can be a finding.* Where the table shows transit-oriented density adding no homes in Vermont, it is not for lack of major stops (there are frequent buses around Burlington). It is because, in the model, a new mid-rise building does not pay for itself at Vermont rents. The funnel on the Reform screen shows which step stops it.
- *The model sees a state's own law only once someone has read it.* Vermont's statute is read in. So the Vermont ADU and missing-middle ranges count only what a new law would add: where practice lags the statute, or where the reform allows more than the statute. How many towns follow the statute has not been measured.
- *Vermont's baseline range is widened for its small back-test* (the test of the baseline rule on past years). It rests on far fewer county cases than Pennsylvania's.

**Other states.** Massachusetts (state law already allows ADUs) and Wyoming (no rail, and bus schedules for only part of the state) use the same commands and no state-only code. The block below says whether transit-oriented density is measured in Wyoming. Their notes and saved results are in appendix G.3 and G.4.

<!-- generated: tod_status_wy -->
*Generated from `web/public/data/WY/runs/tod.json` (seed 0, 2,000 draws).* In Wyoming, transit-oriented density is **measured** statewide (partial footprint: 307 of 349 bus stops (87.9%) from 5 of 7 agencies have measured service; 50% is needed to show a statewide range). 24 stops qualify as major transit stops; the reform adds no homes in its likely range (0 to 0).
<!-- /generated: tod_status_wy -->

### 3.5 Every state at a glance

Ten states run on the same code with the same commands. Pennsylvania has the most local data. Vermont, Massachusetts and Wyoming came next (section 3.4; appendix G.2 to G.4). Ohio, North Carolina and Michigan followed, on national data (appendix G.5 to G.7). Oregon, Washington and Maine also run on national data, with their state laws read in (appendix G.8 to G.10). A second table, marking each input in each state as local evidence, official law or judgement, opens appendix G.

<!-- generated: states_at_a_glance -->
*Generated from `web/public/data/states.json`, each state's `report-card.json` and `alternatives.json`, `assumptions/law/` and `assumptions/calibration/`. The four counts sort the inputs on the state's data report card: used (in the state's data and read by the model), available (in the state's data but not read by the benchmark runs), assumed (not in the state's data, so a ledger range stands in) and missing (not in the state's data, with no ledger range standing in). An input is listed as thin when it is missing, less than half filled, or its card says it was not read. "National default ranges" means the ADU and missing-middle runs use the ledger's national ranges for the already-legal shares (`adu.already_legal_share`, `missing_middle.sf_only_zoned_share`).*

| State | Inputs used / available / assumed / missing | Inputs thin or not in this build | State law in the model | Local zoning rules read | Network walksheds |
|---|---|---|---|---|---|
| Massachusetts | 9 / 9 / 5 / 0 | Construction wage index per county; Massachusetts Section 3A compliance status; Massachusetts ADU survey | state law read into the already-legal share | none read | built |
| Maine | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | enacted state laws read and applied: ADU, missing middle and parking (in the no-reform baseline from their start dates) | 5 places, 1 used in named variant `me_parking_local` | not built: the mapped streets near this state's major stops failed the walk check (a walk along them reaches less than 50% of the land in the straight-line circle) |
| Michigan | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | searched, no state reform law found (checked 2026-11-29): national default ranges | none read | built |
| North Carolina | 9 / 5 / 6 / 0 | - | enacted state laws read and applied: ADU and parking (in the no-reform baseline from their start dates) | 4 places, 2 used in named variant `nc_parking_local` | built |
| Ohio | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | searched, no state reform law found (checked 2026-11-29): national default ranges | 7 places, 6 used in named variant `oh_parking_local` | built |
| Oregon | 9 / 5 / 6 / 0 | Share of homes in FEMA high-risk flood zones; Developed land and impervious surface; Share of land on steep slopes | enacted state laws read and applied: ADU, missing middle, parking and transit-oriented density (in the no-reform baseline from their start dates) | none read | built |
| Pennsylvania | 9 / 9 / 5 / 0 | Town-by-town zoning rules | state bills and statutes read | 174 places | built |
| Vermont | 9 / 6 / 5 / 0 | Construction wage index per county | state law read into the already-legal share | 11 places, used in named variants `vt_missing_middle_town_bylaws`, `vt_parking_town_bylaws` and `adu_readings_by_municipality` | built |
| Washington | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | enacted state laws read and applied: ADU, missing middle, parking and transit-oriented density (in the no-reform baseline from their start dates) | none read | built |
| Wyoming | 9 / 6 / 5 / 0 | - | searched, no state reform law found (checked 2026-11-24): national default ranges | 1 place, used in named variant `wy_parking_local` | built |
<!-- /generated: states_at_a_glance -->

What a reader should know about the last six states (Ohio, North Carolina, Michigan, Oregon, Washington and Maine). The full notes open appendix G.

- **Ohio and Michigan use national defaults.** Neither has a state law on any of the five reforms, and no local zoning rule enters a headline. So their ADU and missing-middle runs use national ranges for how many lots already allow the reform. Their results say what the reforms could add under national assumptions, not what each state's own rules allow today.
- **North Carolina, Oregon, Washington and Maine have state law in the model.** Each already has laws that do part of what some benchmarks ask. The laws were read from the official texts and are applied, from their start dates, in both the baseline and the reform. So the benchmarks count only what goes beyond them. One gap: the baseline follows past permits, so the homes these new laws bring by themselves are counted nowhere (appendix G.6).
- **Some data was not read.** Two federal sites block scripts in their robots files (the rules a site sets for automated readers): construction pay (Bureau of Labor Statistics) and flood maps (FEMA). For these six states, construction pay is "not in this build". Flood shares come from a state agency's own copy of the flood map only where one passed the checks. No benchmark estimate reads either.
- **Walking distance.** Street walking areas exist where the table's last column says "built". Without them the benchmark transit reform still runs on straight-line distance; only the walk-distance variants are missing.
- **Smaller saved pages.** On the static site their results are by county only. The full local app has tract pages.
- **Baseline.** Each state's baseline rule is picked by the same contest on past years as every other state. Their reliability counts are in the table in section 4.2, whatever they show.

### 3.6 Background facts (context), never in the estimate

- Beside the estimate, the tool shows background facts: migration, jobs at large employers, home purchases financed by investors, a county screen, and a sun-and-shade pilot for backyard homes (Pennsylvania and Massachusetts).
- They never feed the estimate. No model module imports them (a test checks this), every value says `feeds_model: false`, and they sit outside every run fingerprint.
- **Patterns** compare two of these facts across a state's counties, from pairs chosen in advance. Each is "a prompt for a question, not a finding".
- `make context STATE=PA` builds them. Method: [`docs/methods/context.md`](methods/context.md).
- A **national county model**, tested on past years, sits beside the baseline as a second opinion. It never changes an estimate (section 4.8; [`docs/methods/county_model.md`](methods/county_model.md)).

## 4. Methodological approach

All model logic lives in the Python engine (`src/visionhousing/engine/`, [`docs/modules/engine.md`](modules/engine.md)). The screens only show what the engine returns.

### 4.1 Logic flow

1. Download the sources and build the state's data pack.
2. Project the baseline: permits by county and building size, with no reform.
3. For each reform, work out the homes added in each tract. A reform works through channel A (it makes a new kind of home legal), channel B (it lowers the cost of homes already legal), or both.
4. When several reforms are on together, remove the lots counted twice.
5. Repeat steps 2 to 4 many times. Each time, draw every uncertain input from its ledger range. These repeats are Monte Carlo draws. They use a fixed seed, so a run repeats exactly.
6. Report the low end (P10), the middle (P50) and the high end (P90) of the draws, by county and for the state.

### 4.2 Baseline

The baseline carries each county's recent permits forward with a simple rule. The full method is in appendix B.

- **The contest.** Seven simple rules compete: averages over different numbers of years, a median, a damped trend, two rules that borrow from similar counties or from the state, and the average of all of them. Each is tested on past five-year periods (a back-test).
- **The choosing rule was written first.** It was written in `assumptions/backtest.yaml` before any score was computed. A rule qualifies if its P10–P90 range caught the real total in a set share of past cases (`contest.coverage_band`). Among those, the rule with the smallest typical miss wins, unless a simpler rule is within a set margin (`baseline.selection_tolerance`). If no rule qualifies, the rule whose share is closest to 80% wins.
- **What happened.** **In every state no rule qualifies, so each state's rule is that fallback pick ("closest coverage"), not the smallest-miss pick.** Appendix B shows the baseline each rule would give in every state, and why each state's rule won.
- **Two changes after scores were seen.** The share of past totals caught was redefined twice: first to use earlier start years only, then (27 November 2026) to score the range each rule actually ships. The second change moved Pennsylvania and Vermont to the three-year mean. The earlier picks stay as a named alternative (`baseline_prior_pick`). Both the contest block and the range-scoring block are fingerprinted in `assumptions/preregistration.yaml`, recorded after their first scores, and the file says so.
- **The range.** It comes from how far the chosen rule missed in the past, using only years already known at each past start date. Tested that way, the ranges catch the real total less often than the 80% a P10–P90 range aims for. A fix written in advance (`oot_calibration`) widened them but did not reach the 75–85% band. So it was not adopted, and the shortfall is stated as a limit (appendix B).

**The contest for Pennsylvania** (the chosen rule is marked). "Typical miss" is how far a rule's middle usually missed; the last column is how often its range held the real total:

<!-- generated: baseline_contest_pa -->
*Generated from `web/public/data/PA/validation.json`. Typical miss = median of |log(actual / projected)| over past county five-year totals; caught = share of past totals inside the P10-P90 range (built leaving the county out). The chosen rule here: `last_3_mean`.*

| Rule | Past cases | Typical miss | Range caught the real total |
|---|---|---|---|
| `last_5_mean` | 1,395 | 0.333 | 59% |
| `last_3_mean` (chosen) | 1,394 | 0.306 | 62% |
| `median_5` | 1,394 | 0.320 | 60% |
| `damped_trend` | 1,395 | 0.378 | 54% |
| `shrink_to_group` | 1,395 | 0.365 | 56% |
| `top_down_share` | 1,395 | 0.342 | 58% |
| `average` | 1,395 | 0.322 | 59% |
<!-- /generated: baseline_contest_pa -->

**How often the baseline range caught the real total.**

- Tested "out of time" (using only what was known at each past date), the county ranges caught the real total well short of the 80% a P10–P90 range aims for (table below). The state range did better in most states (not in North Carolina), but over only a handful of start years per state. So the tool does not call the baseline range "likely".
- Every baseline range states its record: "In past years, ranges like this caught the real five-year total in N of M cases (out of time)". Its short label is "range (caught N% of past totals)".
- The counts follow a rule written down before they were made (`baseline_reliability` in `assumptions/backtest.yaml`). The state range is rebuilt at each past start year from the state's earlier totals only, with its widening. County ranges come from other counties' earlier errors in the same size group. Both are shown in the baseline's formula and in the validation view.
- Reform ranges keep the name "likely range". They are simulation ranges that rest on the baseline and the assumptions, with no past totals to check them against.
- A second fix written in advance (`national_state_calibration`) built the state range from every state's earlier errors, in two forms. One form fell below the 75–85% band and the other above it (above the band means wider than an 80% range should be; the levels were not re-tuned afterwards). So neither was adopted, and the state range is unchanged. The second form's ends are not built as a true 80% range, so its result above the band does not show that pooling states would fail (appendix B).

<!-- generated: baseline_reliability -->
*Generated from `assumptions/calibration/baseline_reliability.yaml` (block `baseline_reliability`, fingerprint `3493089eccfb`). Each cell: past cases whose real five-year total fell inside a range built the way the tool builds it, using only errors known at the time (out of time). State range: the state's own earlier totals, with the small-sample and growth-aware widening; county ranges: other counties' earlier errors in the same size class, by size class at the case's start year.*

| State | Rule | State range caught | County ranges caught | Small counties | Medium counties | Large counties |
|---|---|---|---|---|---|---|
| PA | `last_3_mean` | 8 of 8 (100%) | 614 of 996 (62%) | 223 of 336 (66%) | 190 of 330 (58%) | 201 of 330 (61%) |
| VT | `last_3_mean` | 8 of 8 (100%) | 133 of 210 (63%) | 48 of 75 (64%) | 43 of 75 (57%) | 42 of 60 (70%) |
| MA | `last_3_mean` | 7 of 8 (88%) | 133 of 210 (63%) | 42 of 75 (56%) | 47 of 75 (63%) | 44 of 60 (73%) |
| WY | `last_3_mean` | 8 of 8 (100%) | 250 of 340 (74%) | 80 of 115 (70%) | 93 of 120 (78%) | 77 of 105 (73%) |
| ME | `last_3_mean` | 8 of 8 (100%) | 159 of 240 (66%) | 57 of 90 (63%) | 51 of 75 (68%) | 51 of 75 (68%) |
| MI | `top_down_share` | 7 of 8 (88%) | 741 of 1,245 (60%) | 233 of 420 (55%) | 263 of 420 (63%) | 245 of 405 (60%) |
| NC | `top_down_share` | 1 of 8 (12%) | 757 of 1,500 (50%) | 302 of 510 (59%) | 259 of 495 (52%) | 196 of 495 (40%) |
| OH | `last_3_mean` | 8 of 8 (100%) | 820 of 1,288 (64%) | 316 of 418 (76%) | 246 of 435 (57%) | 258 of 435 (59%) |
| OR | `last_3_mean` | 6 of 8 (75%) | 261 of 457 (57%) | 68 of 97 (70%) | 102 of 180 (57%) | 91 of 180 (51%) |
| WA | `last_3_mean` | 6 of 8 (75%) | 348 of 585 (59%) | 120 of 195 (62%) | 116 of 195 (59%) | 112 of 195 (57%) |

**North Carolina.** Why this range missed so often: the real five-year total came in above the range in 7 of 8 past windows. The baseline carries recent years forward with no trend, and building here kept climbing year after year through the 2010s. County ranges did better after the crash years: they caught 566 of 800 past county totals (71%) for start years 2012 to 2019, against 191 of 700 (27%) for start years 2005 to 2011, when building collapsed and then bottomed out.

*National state-total calibration (block `national_state_calibration`, fingerprint `9c74cf2d2053`), out of time over every state: `pooled` caught 282 of 408 state totals (69.1%, mean width 1.09; PA 8 of 8, VT 6 of 8, MA 6 of 8, WY 8 of 8; under_band); `shock` caught 358 of 408 state totals (87.8%, mean width 1.61; PA 8 of 8, VT 8 of 8, MA 7 of 8, WY 8 of 8; over_band). **Decision: keep_current**.*
<!-- /generated: baseline_reliability -->

**Data, the 2026 gap and checks.** The baseline reads the Building Permits Survey's estimated units in 1-, 2-, 3-4 and 5+ unit buildings, from the final 2025 yearly files. Only data released by the as-of date count. The last full year is 2025 and the projection starts in 2027. So 2026 has no full-year count: the rule's yearly level is carried flat through it and adds nothing to the total. A 2026 estimate from the monthly files (a "nowcast") is shown beside it as a check; no estimate uses it. If the carried level is outside the nowcast's range, the baseline card shows a warning and a named alternative at the nowcast's pace, never in place of the headline. Appendix B holds the check of each state's middle against its own yearly totals, the Pennsylvania window test and the nowcast table.

### 4.3 Channel A: new permission

For reforms that make a new kind of home legal (ADUs, missing middle, transit-oriented density), the tool multiplies a chain of shares in each tract:

```
added units (tract) = E   eligible sites
                    x f   share that physically fit
                    x p   share that are financially feasible
                    x h   yearly take-up among feasible sites
                    x ramp over years 1 to 5
                    x n   net new units per project
                    x (1 - x)  share not taken from the baseline
```

In plain words: start with the lots the reform opens up. Keep those where the building fits, then those where it pays. Take the share whose owners build each year, as take-up grows. Count the homes per project, and leave out homes the baseline would have counted anyway.

- `p` is a share, not a yes or no. The tract's published home-value and rent brackets are compared with the pro forma's break-even (the price or rent at which a project covers its cost).
- `h` is the main behaviour input and the main source of doubt. Its range is set from places that passed a similar reform and published permit counts, and checked against ADU rates seen in California (appendix F.2).
- Where a project replaces a home (missing middle, transit-oriented density), the headline counts every new unit as a permit, minus the permits the baseline would have issued on that site anyway. Net added homes also subtract the homes torn down. Both are reported.
- The ramp splits the total across the five years: year value = total × ramp(t) / Σ ramp. In words: each year gets its share of the ramp, so the years always add up to the total.

**Which law counts, and from when.** `E` starts from the lots where the reform changes the rule in force ([`docs/modules/law.md`](modules/law.md)). Four rules keep this honest:

1. **Start date.** A law counts from the day it takes effect, never the day it was passed or published. If no start date is stated, a reading counts only from the day a person saw it posted as the law. For example, Pittsburgh's Ordinance 31 of 2026 was passed on October 27 and took effect on October 29, 2026.
2. **Silence is not a ban.** An ordinance that does not list ADUs is not read as banning them, unless its own clause says unlisted uses are barred. Without such a clause, the answer is "unknown", and those lots use the statewide range.
3. **Current law on both sides.** A change already passed, with a later start date, applies from that date in the baseline and the reform alike. Vermont's 24 V.S.A. § 4412(1)(D) is one: from January 1, 2028 the four-unit right on lots with town water and sewer does not apply in districts that require more than four units. A pending bill never enters the baseline. Holding today's rules fixed is shown only as a separate, named comparison: "freeze today's rules".
4. **Only what is new.** A reform counts only the buildings it newly allows. Where a district already allows four units, a six-unit rule adds only the five- and six-unit options, not the whole site. Today this applies where a state minimum has been read (Vermont's four-unit right, and a town bylaw named in a Vermont variant). The missing-middle benchmark does not read town unit counts in any state, so every tract uses the judgement share (sections 4.5 and 5).

### 4.4 Channel B: lower cost

For reforms that cut the cost of homes that are already legal (parking, fees):

```
added units (county) = baseline x adoption factor x elasticity x (cost saved / value per unit) x k
```

In plain words: take the homes the baseline already expects. Multiply by how much cheaper each home becomes, how strongly builders respond, and the share of the saving that reaches them.

- The **adoption factor** is the start delay and the ramp over the five years ([`docs/methods/fees.md`](methods/fees.md)).
- The **elasticity** is how strongly builders respond: the percent change in homes permitted for a 1% change in profit per home.
- **`k`** is the share of the saving that reaches the decision to build. The rest goes to landowners as higher land prices.
- A cross-check works out the same effect through the pro forma. Both are reported side by side.

### 4.5 The question: scenario definitions

| Reform | Eligible sites | Fit | Feasible | Take-up and net units | Channel |
|---|---|---|---|---|---|
| ADUs | Single-family detached homes, plus attached homes at a lower fit, minus places where ADUs are already allowed | Lots with room for the modelled ADU | Homeowner pro forma, plus a share who build for family use whatever the rent | Judgement range set from places with published ADU permits; not yet calibrated. One unit each | A |
| Missing middle | Lots with an existing single-family detached house in single-family-only zones (vacant lots, attached homes and conversions are not counted) | Lot at least one minimum size, the same for every building size | Value of 2 to 6 new units against the tract's home values | Yearly share of feasible lots rebuilt. Net of the home removed | A |
| Transit-oriented density | Land and homes near a major stop | Share of land that can be built on | Mid-rise pro forma at the higher floor area with less parking | Capped by how many apartments the region usually fills | A and B |
| Parking reduction | Baseline apartment and attached-home building | Not used | Cost saved per space not built | Builders' response to the saving | B |
| Fee reduction | All baseline building | Not used | Half of the $50,000 fee saved per unit | Builders' response. Who keeps the saving is the key input | B |

- **Missing middle.** "Restricted to single-family use" is a judgement share (`missing_middle.sf_only_zoned_share`, section 2.3) in every tract of every state. The benchmark does not use town readings for it, so a town read as already allowing two homes changes nothing there. Named variants do use them (Vermont).
- **ADUs.** In counties whose town rules are read, lots count by their legal status.
- **Pennsylvania bills.** Both did not pass (the session ended 30 Nov 2026). They are kept as what-ifs, compared with the ADU reform, never added to it. **HB 2186**: one ADU by right on detached, attached and 2 to 4 unit lots, statewide. **SB 1346 variant**: single-family detached lots only; excludes Philadelphia and Pittsburgh (outside the Municipalities Planning Code); utility connection fee set to zero.

The five benchmark presets stay exactly as the Handbook defines them. Beside them sit **refinements** (better measurement of the same reform, for example ADU lots counted by legal status where town rules are read) and **named variants**. Each variant answers one question on the same draws: for example tight or easy homeowner loans for ADUs, the most profitable building size for missing middle, "no response" for parking, a fee deferral instead of a cut, and walking distance along streets for TOD. Details: appendix C.2; methods: [ADU](methods/adu.md), [missing middle](methods/missing_middle.md), [parking](methods/parking.md), [fees](methods/fees.md), [TOD](methods/tod.md).

### 4.6 The answer: headline results

**Pennsylvania, default run** (Vermont: section 3.4; year by year: appendix E). Each reform's range is its likely range; the middle is P50:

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

*Pennsylvania HB 2186: one ADU by right on any residential lot: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,600 (1,980-9,090) counted by the permit survey; up to 6,410 if attached ADUs are reported as new units; 8,120 counting every locally authorized ADU.*

*Pennsylvania SB 1346: ADUs on single-family detached lots outside Philadelphia and Pittsburgh: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,490 (1,950-8,890) counted by the permit survey; up to 6,070 if attached ADUs are reported as new units; 7,600 counting every locally authorized ADU.*

*What changed since the first results: [the restatement](restatement_2026-12.md) lists each old and new value with its cause.*
<!-- /generated: headline_table_pa -->

**Reforms together: packages and overlap.**

- A lot is used once. ADUs and missing middle compete for the same lots.
- A single-family lot near a major stop counts under the denser reform, TOD. This rule is applied tract by tract and tested: in each tract, the missing-middle units inside the transit area leave the package and join the overlap step (`engine.packages.TOD_WINS_OVER_MIDDLE`). One rule is still missing: an ADU on land the TOD reform rebuilds. So in "All five together" such a lot can count both an ADU and a TOD site. The size of that double count has not been measured.
- Parking and fee savings flow into the ADU and missing-middle pro formas, read from the partner reform in each draw (with its own variant and ranges). A missing-middle builder gets the fee cut times the fee reform's pass-through share; an ADU owner gets the whole cut. A fee deferral, or a parking variant that keeps every space, adds nothing (appendix D.1). The fee cut does not flow into the TOD pro forma, so the package leaves out any fee-cut gain on TOD sites. That gap has not been measured.
- Each part's middle (P50) is the middle of its own draws, so the parts' middles need not add up to the middle of the combined total. The combined range comes from the summed draws. Where the saved run has them, the package table adds each step's average over the draws; the averages add up, the middles need not.
- The result is shown as: sum of parts, minus overlap, plus interaction, equals combined (appendix D.1).

### 4.7 Where and why

- **Where.** The engine works out every reform by census tract and adds tracts up to counties and the state in each draw. So county results add up to the state total. The Map and Place screens show homes added by county. The year-by-year split is in appendix E. District results are split from tracts (appendix F.3).
- **Why.** Each reform has a funnel. It follows lots from eligible, to having room, to paying for themselves, to built, to counted. The step that stops the most homes is named on the Reform screen as the binding constraint. The inputs that move each answer most are in section 6.
- **ADUs or fees first.** In Pennsylvania these two reforms add similar numbers of homes. Whether one clearly leads, and which inputs would flip the order, comes from the saved ranking test: Compare shows the share of draws in which each adds more, and the [Policy Scenario Comparison](POLICY_SCENARIO_COMPARISON.md) prints it with each flip value.

### 4.8 How sure

**Uncertainty.**

- Every input has a low, central and high value and a shape.
- The baseline and the reform effect are drawn together. In each draw, a reform's added homes are "with the reform" minus "without it", in the same simulated future. The fee cut and the parking reform scale the baseline's own draws, so part of the doubt about future building cancels out in the difference. ADUs, missing middle and TOD take no baseline draw. The tool compares each range with its own middle before it calls an effect less uncertain than the baseline.
- Results are shown as P10, P50 and P90. In words: "likely between ... and ...". The same range is also given as a frequency: "in eight of ten simulated futures, between X and Y homes". A reform's likely range is a simulation range. It has not been checked against the results of past reforms.
- The fee cut is the only benchmark reform with a direct public cost. It applies to every permitted home, not only the extra ones. The tool reports the fee revenue given up and the cost per added home (appendix D.2).

**Tests against data, in brief.** The engine never fits anything while it runs. Each test (a "validation job") writes a small reviewed file that the engine reads or shows beside the results. Where a test's rule was written down before its result was seen, the file says so. Built so far:

- the baseline rule contest, its error by kind of place, and small-state baseline ranges;
- the ADU physical-fit table (Pennsylvania lots; borrowed and widened elsewhere);
- approval time and drop-out from California's Annual Progress Reports, and Philadelphia permit timing;
- permits before and after in cities that legalised 2–4 unit homes;
- checked records of other states' laws and studies;
- the hide-the-data test, and take-up fitted to real places (below).

None of these is a causal estimate of a Pennsylvania reform. They set bounds on the assumptions and show where the model's ranges are plausible. Every coverage count has a validation card that names its study, years and area; the cards, and the audit of when each past reform took effect, are described in appendix F.1. Details: appendix F. Results can also be read by state House and Senate district (appendix F.3).

**Take-up: judgement beside the record.**

- ADU take-up is team judgement.
- A study fitted it to California's ADU permits, 2022 to 2025. The share of feasible lots it divides by is bounded, not measured. So the result is an upper reference: one named alternative, tagged "upper reference, fitted to California". It is never the headline and never the widest swing.
- Six cities that allowed 2 to 4 homes on single-family lots saw no measurable rise in those permits in five years. That record is evidence only: there is no fair way to turn it into a rate per feasible lot.
- In the record's own units the missing-middle benchmark sits inside the six cities' range. But that range also holds zero, so the record cannot tell the benchmark apart from zero.
- The rules were fixed in advance ([`docs/methods/takeup_fit.md`](methods/takeup_fit.md)).

<!-- generated: county_model_overview -->
**National county model (a check beside the baseline, never part of the estimate):** Tested on earlier years, both fitted models (a Poisson model and a boosted tree model) are less accurate than the shipped rule: their typical miss was 61% and 64%, against 47% for the shipped rule, over 29,120 past five-year windows of 2,912 counties. Every model's likely ranges fall under the 75% to 85% band, the shipped rule included, out of time and with a Census division held out: out of time they caught 74% (Poisson model), 63% (boosted tree model), 74% (shipped rule) and 74% (national average) of past county windows, and the overlapping windows (target years 2012 to 2025) hold only about 2 independent five-year periods, all in the recovery after the late-2000s housing crash. With a named region held out whole, the Poisson model's ranges caught 83% of windows in the Midwest, 64% of windows in the Sun Belt and 82% of windows in the Rust Belt; in all three its middle missed by more than the shipped rule's, and the Sun Belt has the lowest coverage for every model, the shipped rule included (62%). Beside the shipped baseline, the two ranges overlap in all 8 states compared, and the county model's middle is inside the shipped range in Massachusetts, Maine, Michigan, Ohio, Vermont, Washington and Wyoming; in Pennsylvania its middle (164,000) sits above the shipped range (55,900 to 154,000), and as the county model is the less accurate of the two on past years, this is not a correction of the estimate; North Carolina is not set beside it (not compared: 1 of the state's 100 counties is left out of the county model); Oregon is not set beside it (not compared: 7 of the state's 36 counties are left out of the county model).
<!-- /generated: county_model_overview -->

### 4.9 Use it

Every screen has **Share and export**: a brief, a hearing brief, a CSV table, slides and a share link. Each reads the same run record as the screens, so the numbers match. Each carries the run id, the frozen date, the sources and the limits. Section 7 says who should use which, and for what.

## 5. Limitations and known edge cases

- **Permits are not homes.** Some permitted homes are never built. Homes are finished some time after the permit.
- **Five years only.** Effects after 2031 are not modelled.
- **The 2026 gap.** The last full year of permit data is 2025. So the baseline carries its 2025 rule level through 2026. A monthly 2026 estimate is shown as a check only. A part-year count is never treated as a full year.
- **No answer for a single lot.** Results are for tracts, counties and the state.
- **Take-up is uncertain.** Few places publish clean before-and-after counts, so the range is wide on purpose. The California fit is an upper reference, not a measurement for any state in the tool (section 4.8).
- **Compliance and approval time.** The model assumes towns apply the state rule. It cannot model resistance. Approval delay is illustrative only: no Pennsylvania source publishes application dates, so the timing ranges come from Philadelphia's zoning-to-building step and from California, and are labelled as borrowed.
- **ADUs and permit counts.** Some ADUs are permitted as additions or conversions and never appear in the Building Permits Survey. The headline leaves them out and shows them beside it (section 1). Which attached ADUs the survey counts depends on each permit office. So the attached-ADU line is an upper bound, not a measured count.
- **Borrowed measurements.** Ranges measured in Pennsylvania (ADU lot fit) are borrowed, and widened, by other states. Timing ranges are borrowed from California. Each is labelled where it is used.
- **Philadelphia.** The baseline's own back-test is far off in Philadelphia, partly because of a surge of permits before a tax-abatement change. So its range is widened from its own errors. Treat Philadelphia's numbers as the least certain county result.
- **Districts.** District results are split from tracts and counties by 2020 home counts. Districts flagged as split rest on that split more than on their own data.
- **Water, sewer and flood zones.** The tool shows where public sewer service and flood zones are recorded, as background. It does not limit any estimate by them.
- **Who benefits.** The model cannot say who lives in the new homes or what they pay.
- **Workers and materials.** Limits on construction capacity are not modelled.
- **Transit areas.** Some homes added near transit may move from elsewhere in the region rather than add to the state total. In Massachusetts, on land that the state-required multi-family districts (Section 3A) already zone, the TOD reform counts only the capacity above what the district allows (the parcels' modelled capacity). Which part of that land lies inside the walk distance is worked out from areas, not outlines. Towns not yet in the compliance atlas are not resolved by tract.
- **Transit schedules are read once.** A bus stop's frequency comes from its agency's schedule as read in December 2026. A schedule that had already ended on the day it was read counts no major stop. Many agencies post the next schedule at the same address, so a later download reads newer schedules and its counts can differ. Where a state's statewide transit-oriented density result rests on schedules that end by the first projected year, they are named here. In Massachusetts, the MBTA's and five regional schedules end between 2026-12-12 and 2027-01-01. In Maine, Biddeford-Saco-Old Orchard Beach's ends on 2026-12-31 and Western Maine Transportation Services' on 2027-01-01; Western Maine's address is a dated file, not one that is replaced. The shipped numbers use the copies read in December 2026. A download after those dates, before the agencies post new schedules, gives the state fewer major stops and too few measured bus stops for a statewide transit-oriented density result, which then reads *not measured*; in Maine, fewer tracts also count as transit-rich for the parking reform (source limits: [DATA_PROVENANCE.md](../DATA_PROVENANCE.md), row "Transit agency schedule feeds").
- **Few, overlapping tests.** Past coverage counts rest on start years one year apart, whose five-year windows overlap, all in one housing cycle. The rule being scored was chosen on the full record. The rule contest uses today's county place types, not those known at each start year. Each count's validation card says so and shows the smaller count without overlap.
- **Past reforms are evidence, not effects for Pennsylvania.** Two reform dates could not be re-read on an official page by script (Raleigh, Arlington County); a browser read of both official pages confirmed them on 2026-12-05. Spokane's is known to the month only. The panel measures city-wide rates, not the lots a rule actually changed.
- **Rules written down but not yet in the calculation.** Each is stated where the rule is described, and listed here so it is not missed.
  1. *ADUs on land TOD rebuilds*: no rule yet stops a lot near a major stop from counting an ADU and a TOD site in one package (section 4.6). Transit over missing middle is applied.
  2. *Fee cut and TOD*: the package's fee cut does not reach the TOD pro forma (section 4.6). Adding it would be a named variant, not a change to a benchmark.
  3. *Town readings for missing middle*: the benchmark does not use them; every tract uses the judgement share `missing_middle.sf_only_zoned_share` (section 4.5). Named variants do (Vermont).
  4. *The three-storey limit*: the missing-middle building types are fixed three-storey buildings. Changing the ledger entries `missing_middle.max_storeys` or `missing_middle.units_per_project` does not change the missing-middle estimate. One minimum lot size (`missing_middle.min_lot_sqft`) serves every building size from two to six units, so larger buildings may be counted on lots too small for them.
  5. *Local building costs*: the ADU, missing-middle and TOD functions accept a cost factor per tract (`cost_factor`), but no pack carries that column. So the factor is 1 everywhere and every tract uses statewide building costs. The pack's county table holds construction pay only, one part of project cost; hiding pay in the hide-the-data test changes nothing.
- **Missing middle replaces existing houses only.** Its eligible lots are those with an existing single-family detached house. Vacant single-family land, attached homes and conversions of an existing house are not counted, and every project buys and tears down a house.
- **What the validation studies do and do not test.** The small-state (donor-pool) studies score the `last_3_mean` rule. Each of the first four states ships `last_3_mean`, so for them the studies test the shipped rule. They score state totals only; the baseline's own reliability counts (section 4.2) remain the ones for the shipped county and state ranges. The national "shock" form of the state-total test does not build a true 80% range, so its "above the band" result does not show that pooling states fails. The California timing ranges are taken over all applications, with never-issued ones still waiting, and each end is the lowest or highest value across places taken one by one. So the approval-timing setting partly treats drop-out as delay.
- **Evidence named in words only.** Some judgement entries in the Assumption Ledger cite a study or a city's figure in their reason without a source id attached (for example `adu.hard_cost_per_sqft` and `adu.loan_share`). Treat those values as team judgement until a source is attached.
- **Known refinements not made before submission.** These were reviewed and put off. Each sits inside the stated ranges or a named option, not a benchmark headline: how the ADU lever cards mix two take-up methods; the financing variants; the benchmark's no-parking and 600 sq ft terms in the already-legal test; the ADU hazard factor after 2031; rent that does not scale with unit size (ADU, TOD); the mid-rise floor area; the public cost base; the major-stop rule on a real pack; the two judgement sets for parking still built; the tornado basis, ranking-stability set, parking dial and variance shares; the project-choice and sewer-screen options (the sewer screen rests mostly on one assumed value); permit value per unit beside the judged building costs; Massachusetts parcels, Vermont water service areas and more Pennsylvania ordinances.
- **Survey error.** Survey estimates have margins of error. Small tracts are noisy.
- **Edge cases.** Tracts with no homes give "no data", not zero. Open top brackets give a lower bound. Counties with estimated (imputed) permit counts are flagged. Where too few bus schedules are published, transit-oriented density is labelled *not measured*: no statewide number is shown, and it is left out of the ranking. "No data" and "not modelled" are shown in grey and never count as a result.

## 6. Sensitivity notes

Sensitivity means how much the answer moves when an input moves. The results come from the engine (`docs/modules/sensitivity.md`; methods in appendix F.4).

- **Tornado** (named for the chart's shape). Each input is moved from its low to its high value, with the others held at their central values. Inputs are ranked by how much the state total moves.
- **Joint check.** A rank correlation across all draws (how closely the result rises and falls with each input) confirms the order when inputs move together.
- **What would narrow the range.** For each input, the share of the spread in the result that would go away if that input were known exactly, worked out from the run's own draws. The tool turns the top inputs into a short research list: "Knowing X would shrink the range by about Y%".
- **Policy dials.** Each reform is run at a few strengths on the same seed. The benchmark strength gives exactly the headline. Readouts: "each step adds about X homes", the strength where gains level off, and "which strength reaches N homes".
- **Ranking stability.** The top inputs for each reform are set to their low and high ends. The tool reports whether the order of the reforms changes, and which reforms have overlapping likely ranges.
- **Choices the user can change.** Housing-cycle strength, transit distance, fee view, and each assumption's low, central or high value.

**Top three inputs per reform, Pennsylvania:**

<!-- generated: top_drivers_pa -->
*Generated from the tornado saved with each reform's run in `web/public/data/PA/runs/`. Each input is moved alone from its low to its high value (Assumption Ledger) while the others stay central; the figures are the five-year homes the reform adds at each end.*

| Reform | Input | Added homes at its low value | At its high value |
|---|---|---|---|
| Accessory dwelling units | Share of feasible lots that add an ADU each year | 1,500 at 0.3% a year | 12,500 at 2.5% a year |
| Accessory dwelling units | Construction cost of a new detached ADU per square foot | 9,700 at $175/sq ft | 2,630 at $375/sq ft |
| Accessory dwelling units | Share of fitting lots where an owner builds for family use regardless of rent | 3,460 at 1% | 8,910 at 15% |
| Missing middle | Share of feasible lots redeveloped each year | 97 at 0.05% a year | 1,950 at 1% a year |
| Missing middle | Capitalisation rate used to value the finished building | 1,480 at 5% a year | 139 at 7.5% a year |
| Missing middle | Rent premium of a new 2-6 unit building's homes over the census two-bedroom median | 200 at ×1.05 | 1,480 at ×1.5 |
| Transit-oriented density | Capitalisation rate used to value a finished mid-rise building | 1,250 at 4.5% a year | under 1 at 7% a year |
| Transit-oriented density | Construction cost per square foot, mid-rise apartment building | 1,170 at $230/sq ft | 3 at $400/sq ft |
| Transit-oriented density | Floor area per mid-rise apartment | 1,230 at 700 sq ft | 145 at 1,000 sq ft |
| Parking requirement reduction | Extra units a small site can hold when parking is not required | 693 at 0% | 1,890 at 15% |
| Parking requirement reduction | Medium-run supply response to a change in profit per unit | 608 at ×0.3 | 1,790 at ×2 |
| Parking requirement reduction | Share of a cost saving that reaches the decision to build | 677 at 20% | 1,650 at 90% |
| Development fee reduction | Share of a fee cut that reaches the decision to build | 545 at 5% | 10,900 at 100% |
| Development fee reduction | Medium-run supply response to a change in profit per unit | 1,640 at ×0.3 | 10,900 at ×2 |
| Development fee reduction | Baseline housing cycle (permits at the low or high end of their likely range) | 2,410 at 0.442 | 6,620 at 1.22 |
<!-- /generated: top_drivers_pa -->

**What changes when an input changes, in short:**

- **ADUs:** take-up and building cost matter most.
- **Missing middle:** how many owners rebuild each year, then whether the new building is worth more than it costs: the capitalisation rate (the yearly return investors ask of a finished building; a higher rate means a lower value) and the rent it can charge.
- **Transit-oriented density:** whether a mid-rise is worth more than it costs: the capitalisation rate, the cost per square foot and the size of each apartment.
- **Parking:** how many extra homes fit on a site with no parking, how strongly builders respond to a saving, and how much of it reaches them.
- **Fees:** how much of the cut reaches builders rather than raising land prices, and how strongly they respond.

The table above gives the size of each swing.

## 7. Intended users and appropriate use cases

| User | Appropriate use | Not appropriate |
|---|---|---|
| State legislator or staffer | Compare reforms by likely range and read the caveats | Quoting the middle value as a promise |
| State housing agency analyst | Change assumptions, see which matter, download a full run | Budget or revenue forecasting |
| County or municipal planner | See the county range and the data tier behind it | Decisions about a single parcel or site |
| Economist or reviewer | Check the evidence, back-tests and how often ranges held | Treating the model as proof of cause and effect |
| Advocate or journalist | See which reform does the most, and why | Claims about rents, prices or who moves in |

**Good use:** comparing reforms with each other and with the baseline; finding which assumptions matter and what evidence would narrow them; checking how a proposed bill differs from the benchmark reform; seeing which counties carry most of a reform's effect, and how sure the tool is there.

**Poor use:** predicting an exact number of homes; any decision about a single property; reading a county with flagged data (estimated permits, borrowed measurements) as precisely as a state total; using the results after 2031, or under economic conditions very different from those the run holds fixed.

**Using it in another state.** Run `make data STATE=XX` and `make export-static STATE=XX`. For every input, the tool shows whether the state's own data was used or a fallback, and it widens ranges where it falls back. Read the state's report card before quoting a number.
