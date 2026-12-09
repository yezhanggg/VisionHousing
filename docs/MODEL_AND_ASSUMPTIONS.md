# Model and Assumptions Overview

> **How the numbers here are made.** Every result and assumption value in this overview sits inside a block marked `<!-- generated: ... -->`, written by `scripts/gen_docs_tables.py` from the Assumption Ledger, the source registry and the engine runs saved for the static site (`web/public/data/`). `make docs` (part of `make verify`) fails if a block is out of date. Figures outside those blocks are set by the Challenge, are fixed definitions, or cite their source.

This is the submitted overview (limit: 25 pages, single-spaced). The full ledger tables, the baseline method in full, the transit rules, the validation work and the notes for other states are in the **[Technical Appendix](TECHNICAL_APPENDIX.md)** (sections A to G). The plain-language comparison of the reforms is in [`POLICY_SCENARIO_COMPARISON.md`](POLICY_SCENARIO_COMPARISON.md); every source is documented in [`DATA_PROVENANCE.md`](../DATA_PROVENANCE.md).

---

## 1. Purpose and scope

**Purpose.** VisionHousing tells a state housing analyst how many more homes a rule change would likely get permitted over five years, where, why, how sure we are, and what would change that answer.

Every screen, export and document gives five answers, in the same order. This overview follows them:

1. **The question**: which rule, which state, what is counted, and what current law already allows (this section; scenarios in section 4.5).
2. **The answer**: homes added, as a likely range and a middle, against the baseline (section 4.6).
3. **Where and why**: which counties gain, the step that stops most homes, and the inputs that move the answer (section 4.7; drivers in section 6).
4. **How sure**: the evidence grade, the back-tests, what is team judgement, and which input could flip the order of the reforms (section 4.8; limits in section 5).
5. **Use it**: the brief, table, slides and share link, all from the same dated run (section 4.9; users in section 7).

**Outcome measure.** This is the one definition every number in the tool uses:

> **Additional new housing units authorized by building permits in the five calendar years 2027–2031**, for one state, against a no-reform baseline.

The baseline is the same measure with no reform: all units permitted in 2027–2031. A reform's number is the difference from the baseline in the same simulated future. Each five-year total is also split into the five years (appendix E). For reforms that tear down homes (missing middle, transit-oriented density), the net change in the housing stock is shown beside the permits. Every run states its as-of date, its data and policy vintages, and the economic conditions it holds constant (method: [`docs/methods/outcome.md`](methods/outcome.md)).

Why permits:

- They are published every year for every county in the country, by one agency, with one definition (the Census Bureau's Building Permits Survey).
- They go back to 1990, so the baseline can be tested against history.
- They respond to policy faster than completions do, so a five-year window can see the effect.
- Limit: a permit is not a finished home. Some permitted units are never built, and some are finished after 2031.
- ADUs and the survey: many towns permit an accessory dwelling unit as an addition or conversion, not as a new home, and the Building Permits Survey counts only new housing units. So the ADU headline counts only detached ADUs, the ones the survey counts, the same universe as the baseline. Attached ADUs (counted only if the permit office classes them as a new structure) and ADUs made inside the house are shown beside it, never added to it: "counting attached ADUs too" and "all locally authorized ADUs" (one setting, `headline_scope.adu` in `assumptions/outcome.yaml`; method: [`docs/methods/adu.md`](methods/adu.md)).

**Geography.** The model computes by census tract and reports by county and by state. It gives no result for a single parcel or address.

**States.** Pennsylvania in depth. Vermont runs on the same code as the thin-data test (section 3.4). Massachusetts, Wyoming, Ohio, North Carolina and Michigan are set up with the same commands (section 3.5, appendix G). The method is built to run for every state, with wider ranges where data is thinner (section 3.3).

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

**Timing.** Reforms take effect on January 1, 2027. Take-up ramps up over the five years.

**What the tool is not.** It is not a forecast and not an official state document. It is decision support.

## 2. Core assumptions and their rationale

Every number the model needs but cannot read from data lives in one file, the **Assumption Ledger** (`assumptions/parameters.yaml`). No such number is written in code. Each entry has a central value, a low and a high value, a distribution shape, a kind, a source, a rationale, and a note on what evidence would change it ([`docs/modules/ledger.md`](modules/ledger.md)). The four kinds:

- **Benchmark**: set by the Challenge (for example, fees of $50,000 per unit, cut by half).
- **Sourced**: read from a cited publication, with its web address and access date.
- **Calibrated**: fitted by a validation job written down before its result was seen.
- **Judgement**: the team's documented choice, with a deliberately wide range and a note on what evidence would narrow it. Most entries are of this kind; the counts are in section 2.3.

<!-- generated: ledger_evidence_counts -->
*Generated from `assumptions/parameters.yaml`.* The Assumption Ledger holds 326 entries. By kind: judgement 300, sourced 16, benchmark 9, calibrated 1. By status: draft 302, sourced 24. 269 of the 300 judgement entries cite no source (an empty `source` list): their ranges rest on the team's reasoning, written in each entry's rationale.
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
| Major transit stop (benchmark preset) | A fixed-guideway (rail) station, or a bus stop with a set number of weekday departures (`parking.transit_bus_min_departures`) | Separates frequent service from ordinary bus stops with a published, countable test |
| Distance to a major stop | Straight-line circles: a set radius for rail and a smaller one for frequent bus (`parking.transit_rail_radius_miles`, `parking.transit_bus_radius_miles`). The user can choose a quarter, a half or three quarters of a mile | Common walking distances. The selector shows how much the answer depends on it |
| TOD variant: frequent bus and walking distance | Rail, or a bus that comes at least as often as a set gap in both weekday peaks (`tod.frequent_bus_max_headway_min`); a half-mile walk on the OpenStreetMap street network (a quarter and three quarters as sensitivities) | Peak frequency is what riders feel; a network walk does not cross rivers or highways (appendix C) |
| Parking still built after reform | A share of the formerly required spaces, lower in transit-rich tracts than elsewhere (`parking.share_still_built_transit_rich`, `parking.share_still_built_elsewhere`) | Lenders and buyers still ask for parking, most of all where transit is weak |
| Fee view | The Challenge's $50,000 per unit, plus a second labelled view with an assumed Pennsylvania fee level, a team judgement not a fee survey (`fees.pa_assumed_fee_per_unit_judgement`) | Keeps the benchmark comparable and adds a local reality check |
| Fees in the missing-middle and TOD pro formas | The Challenge's $50,000 per new unit (`fees.fee_total_per_unit`) is a cost line in both pro formas, so it helps decide whether a fourplex or a mid-rise pays for itself. The entry is fixed, so no sensitivity chart shows it | The benchmark sets one fee level for comparability. It also makes the fee cut raise missing middle in a package, and it is one reason ADUs rank far above missing middle |
| Fees on ADUs | The ADU pro forma prices its own permit and utility-connection fee lines (`adu.permit_fee`, `adu.utility_connection_fee`), not the $50,000 benchmark | The benchmark fee describes a new home on its own lot; an ADU pays a homeowner's permit and connection fees |
| Modelled ADU size | One ledger entry, `adu.unit_size_sqft`, used by every ADU run (the benchmark, HB 2186 and SB 1346). Its central value is the benchmark minimum of 600 sq ft, and every central-value calculation (for example the base of the sensitivity tornado) uses 600 sq ft. In the simulated futures that make the likely range, the size is drawn from the ledger range, which starts at 600 sq ft and lets some owners build larger (values in section 2.3) | The benchmark sets a floor, not a size. Using the same entry in every ADU run means differences between ADU scenarios come from which lots qualify, not from size |

### 2.3 Key assumptions (generated)

The entries below are the benchmark choices above and the inputs that move the results most (section 6). The other ledger entries, with their rationale and what would change them, are in appendix A.

<!-- generated: key_assumptions -->
| Id | Label | Central | Low | High | Unit | Kind | Rationale |
|---|---|---|---|---|---|---|---|
| `adu.unit_size_sqft` | Floor area of the modelled ADU | 600 | 600 | 900 | sq ft | judgement | The pro forma prices a unit at the benchmark minimum, with some owners building larger. The same size is used in every ADU scenario so that differences between scenarios come from eligibility, not size. |
| `adu.already_legal_share` | Share of eligible lots where an ADU is already effectively legal | 0.1 | 0.05 | 0.25 | share | judgement | The default for any state without its own value. Pennsylvania replaces it from its town-rule index (assumptions/calibration/adu_legal_share.yaml); Vermont, whose state law already requires towns to allow ADUs, replaces it from assumptions/calibration/already_legal_vt.yaml. Lots where ADUs are already allowed by right add nothing under the reform. In states without an ADU preemption law, 25 of 196 cities of 100,000 or more (13%) had permissive ADU rules in April 2026, and smaller places tend to be more restrictive, so 10% is the central value. The range runs from 5% to 25%, because a state with a strong preemption law has most lots already legal and needs its own value. |
| `adu.takeup_feasible_annual` | Share of feasible lots that add an ADU each year | 0.01 | 0.003 | 0.025 | share per year | judgement | The main behavioural parameter. About 1% a year of lots where an ADU fits and pays is consistent with the order of magnitude seen after reform: Seattle's permits rose to about 3.5 times the pre-reform rate (about 910 a year in 2022-2024), Massachusetts approved 1,224 ADUs in its first by-right year and 2,084 in eighteen months, and permissive cities outside California issued 26 permits per 100,000 residents in 2025. None of these is measured per feasible lot, so the range is not narrowed until the planned ADU take-up fit sets it. |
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
| `supply.elasticity_medium_run` | Medium-run supply response to a change in profit per unit | 1 | 0.3 | 2 | ratio | judgement | Percent change in permitted units for a 1% change in the value-to-cost margin. Published metropolitan housing-supply elasticities for older northeastern metros mostly sit between about 0.5 and 2; 1.0 is a neutral central value until the cross-check job is run. |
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

*Ledger fingerprint `165a6231ebbe`.*
<!-- /generated: ledger_summary -->

**How the judgement ranges were set.** Each judgement range is set wide on purpose: wide enough to include the values in the published evidence the team found (`assumptions/evidence.yaml`, [`docs/methods/evidence.md`](methods/evidence.md)), and wider still where there is little evidence. Take-up rates are checked against places that passed similar reforms and published permit counts, and against observed ADU rates in California (appendix F.2). The share of a cost saving that reaches the decision to build is set from the literature on who keeps a fee or cost saving. These ranges are then swung one at a time in the sensitivity analysis, so a reader can see which ones matter (section 6).

## 3. Data sources and data cleaning steps

All data is public. Almost all of it is downloaded by script from the publisher (`make data STATE=PA`). Four kinds of input are not: four Massachusetts files that www.mass.gov serves only to a person's browser (saved by hand and read from the saved copy), two state population estimate files (North Carolina OSBM and Washington OFM, saved by hand and checked against the SHA-256 in `state_estimates.EXPECTED_SHA256` before they are read; only named variants read them), the ordinance, statute and bill readings (read by a person and cited in `assumptions/law/`), and the ADU fit table (measured once outside the product; `make data` does not rebuild it). Each is named in [`DATA_PROVENANCE.md`](../DATA_PROVENANCE.md). Nothing is stored in the repository. Each source is listed once in `src/visionhousing/data/sources.yaml`. Each download is recorded in `data/manifest.json` with a SHA-256 checksum, so a later run can show it used the same files.

### 3.1 Sources

The full table, one row per source with its publisher, version, access date, licence, cleaning steps and known limits, is generated in [`DATA_PROVENANCE.md`](../DATA_PROVENANCE.md) from the same registry the download script reads. The core sources are:

| What it gives the model | Source (publisher) |
|---|---|
| Permits by county, year and building size (the outcome and the baseline) | Building Permits Survey (U.S. Census Bureau) |
| Homes, home values, rents, incomes by tract | American Community Survey 5-year estimates (U.S. Census Bureau) |
| Tract and county outlines; housing density and a lot-size proxy | Cartographic boundary files and TIGER/Line blocks (U.S. Census Bureau) |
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
| Safe download | Retries a busy server, stops on a bad request, never keeps a half-finished file, removes any key from logs | `docs/modules/data_fetch.md` |
| Permits | Parse county annual files by header name. Keep reported and imputed flags. Tidy to county by year by building size | `docs/modules/bps.md` |
| Survey tables | Check variable labels against the vintage. Keep margins of error. Handle missing-value codes | `docs/modules/acs.md` |
| Bracket shares | Turn published value and rent bracket counts into the share above a break-even, spreading units evenly inside a bracket | `docs/modules/brackets.md` |
| Blocks | Read only the attribute table of the block file. Compute housing density and a lot-size proxy per tract | `docs/modules/blocks.md` |
| Transit stops | Keep stops that meet the major-stop test. Measure distance from block centres; network walksheds for the TOD variants | `docs/modules/transit.md`, `docs/modules/transit_walk.md` |

### 3.3 Data tiers

Every number shows the tier of data behind it.

| Tier | What it means |
|---|---|
| 0 | National public data only (permits, the census survey, blocks, transit stops). Available for every state |
| 1 | Adds state-level sources: the state's own already-legal table (state law or a town-rule index), state construction pay |
| 2 | Adds local sources: verified ordinance readings, lot measurements, network walksheds, county construction pay |

The inputs and their tiers are listed in `assumptions/data_tiers.yaml`. A hide-the-data test runs Pennsylvania with the upper tiers hidden and reports how far the answer moves (appendix G.1). Construction pay is listed as a tier input, but no estimate reads it today (section 5), so hiding it moves nothing.

### 3.4 A state with thin data: Vermont next to Pennsylvania

The method must also run where data are sparse. We ran it, unchanged, for **Vermont** (`make data STATE=VT`, then `make export-static STATE=VT`). Both states are on the static site.

Vermont is small and has much less of Pennsylvania's local data: town zoning rules read for a few towns and used only in named variants, no county parcel files, no pending bills read. It is thin even in some national files (the Bureau of Labor Statistics withholds its statewide construction pay). One state statute is read: Vermont law already makes one ADU with a single-family home, and duplexes wherever year-round homes are allowed, a permitted use (24 V.S.A. § 4412(1)(D) and (1)(E); duplexes since July 1, 2026, an allowed use before that). Where an input was missing, the code falls back to a documented default instead of failing; each fallback, and the inputs available, used and missing in each state, are listed in appendix G.2.

<!-- generated: law_readings -->
*Generated from `assumptions/law/municipal_rules.yaml` and `assumptions/law/local_readings.yaml`.* Local zoning rules read and verified from each place's own published text (each reading cites a short quote and where it sits in the text): Pennsylvania: 174 municipalities (112 of them through county ordinances), plus 3 drafts that count for nothing; Vermont: 11 towns and cities (3 more could not be read: Brattleboro (town), St. Albans (city), Williston (town)); Wyoming: Laramie (city); Teton County (unincorporated) only in its former text (superseded). The Vermont readings enter only named variants (`vt_missing_middle_town_bylaws`, `vt_parking_town_bylaws`, `adu_readings_by_municipality`), never a benchmark headline. The Wyoming readings enter only named variants (`wy_parking_local`), never a benchmark headline.
<!-- /generated: law_readings -->

**How much wider the likely ranges are.** Width is the P10-to-P90 span divided by the middle value, so states of different size can be compared:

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
- *Most of the width comes from the assumptions* (take-up, costs, rents), which are equally uncertain in both states. A state's own *measurements* of lot fit and town rules narrow ranges more than more national data does.
- *A zero can be a finding.* Transit-oriented density adds no homes in Vermont. There are major stops (frequent buses in the Burlington area), but in the model a mid-rise building does not pay for itself at Vermont rents. The funnel on the Reform screen shows which step stops it.
- *The model sees a state's own law only once someone has read it.* With Vermont's statute read in, the Vermont ADU and missing-middle ranges count only what a new law would add where practice lags the statute, or where the reform allows more than the statute. How many towns comply has not been measured.
- *The baseline range in Vermont is widened for its small back-test*, which rests on far fewer county cases than Pennsylvania's.

**Other states.** Massachusetts (ADUs already allowed by state law) and Wyoming (no rail and a partial bus-schedule footprint; whether transit-oriented density is measured there is read from the saved run below) are set up with the same commands and no state-only code. Their notes and saved headline results are in appendix G.3 and G.4.

<!-- generated: tod_status_wy -->
*Generated from `web/public/data/WY/runs/tod.json` (seed 0, 2,000 draws).* In Wyoming, transit-oriented density is **measured** statewide (partial footprint: 307 of 349 bus stops (87.9%) from 5 of 7 agencies have measured service; 50% is needed to show a statewide range). 24 stops qualify as major transit stops; the reform adds no homes in its likely range (0 to 0).
<!-- /generated: tod_status_wy -->

### 3.5 Every state at a glance

Ten states run on the same code with the same commands. Pennsylvania has the most local data. Vermont, Massachusetts and Wyoming came next (section 3.4; appendix G.2 to G.4). Ohio, North Carolina and Michigan followed, on national data (appendix G.5 to G.7). Oregon, Washington and Maine also run on national data, with their state laws read in.

<!-- generated: states_at_a_glance -->
*Generated from `web/public/data/states.json`, each state's `report-card.json` and `alternatives.json`, `assumptions/law/` and `assumptions/calibration/`. An input is listed as thin when it is missing, less than half filled, or its card says it was not read. "National default ranges" means the ADU and missing-middle runs use the ledger's national ranges for the already-legal shares (`adu.already_legal_share`, `missing_middle.sf_only_zoned_share`).*

| State | Inputs used / available / assumed / missing | Inputs thin or not in this build | State law in the model | Local zoning rules read | Network walksheds |
|---|---|---|---|---|---|
| Massachusetts | 9 / 9 / 5 / 0 | Construction wage index per county; Massachusetts Section 3A compliance status; Massachusetts ADU survey | state law read into the already-legal share | none read | built |
| Maine | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | enacted state laws read and applied: ADU, missing middle and parking (in the no-reform baseline from their start dates) | 5 places, not yet used | not built: this state's pack has no walkshed table yet |
| Michigan | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | searched, no state reform law found (checked 2026-11-29): national default ranges | none read | not built: this state's pack has no walkshed table yet |
| North Carolina | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | enacted state laws read and applied: ADU and parking (in the no-reform baseline from their start dates) | 4 places, not yet used | not built: this state's pack has no walkshed table yet |
| Ohio | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | searched, no state reform law found (checked 2026-11-29): national default ranges | 7 places, not yet used | not built: this state's pack has no walkshed table yet |
| Oregon | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | enacted state laws read and applied: ADU, missing middle, parking and transit-oriented density (in the no-reform baseline from their start dates) | none read | not built: this state's pack has no walkshed table yet |
| Pennsylvania | 9 / 9 / 5 / 0 | Town-by-town zoning rules | state bills and statutes read | 174 places | built |
| Vermont | 9 / 6 / 5 / 0 | Construction wage index per county | state law read into the already-legal share | 11 places | built |
| Washington | 9 / 4 / 6 / 1 | Share of homes in FEMA high-risk flood zones | enacted state laws read and applied: ADU, missing middle, parking and transit-oriented density (in the no-reform baseline from their start dates) | none read | not built: this state's pack has no walkshed table yet |
| Wyoming | 9 / 6 / 5 / 0 | - | searched, no state reform law found (checked 2026-11-24): national default ranges | 1 place | built |
<!-- /generated: states_at_a_glance -->

<!-- generated: state_input_matrix -->
*Generated from `web/public/data/states.json` (`thin`), each state's saved `runs/tod.json` (`status_views.tod`) and `alternatives.json`, `assumptions/law/` (application blocks, state law files, local readings), `assumptions/calibration/` (already-legal tables, `baseline_reliability.yaml`) and the ledger kind of `adu.already_legal_share` and `missing_middle.sf_only_zoned_share`. Words: local evidence (read or measured for this state), official law (a statute applied by the engine), judgement (the ledger's national range), not measured, none in force (state law was read and no benchmark reform law is in force). Bus schedules count as measured only when the run shows a statewide transit-oriented density range.*

| State | Already-legal share (ADU) | Single-family-only share (missing middle) | Bus schedules measured | Local zoning rules read | State law applied | Baseline hold-out study | Walksheds |
|---|---|---|---|---|---|---|---|
| Massachusetts | official law | judgement | local evidence | not measured | official law | local evidence | local evidence |
| Maine | judgement | judgement | local evidence | local evidence | official law: ADU, missing middle and parking | local evidence | not measured |
| Michigan | judgement | judgement | local evidence | not measured | none in force | local evidence | not measured |
| North Carolina | judgement | judgement | local evidence | local evidence | official law: ADU and parking | local evidence | not measured |
| Ohio | judgement | judgement | local evidence | local evidence | none in force | local evidence | not measured |
| Oregon | judgement | judgement | local evidence | not measured | official law: ADU, missing middle, parking and transit-oriented density | local evidence | not measured |
| Pennsylvania | local evidence | judgement | local evidence | local evidence | none in force | local evidence | local evidence |
| Vermont | official law | judgement | local evidence | local evidence | official law | local evidence | local evidence |
| Washington | judgement | judgement | local evidence | not measured | official law: ADU, missing middle, parking and transit-oriented density | local evidence | not measured |
| Wyoming | judgement | judgement | local evidence | local evidence | none in force | local evidence | local evidence |
<!-- /generated: state_input_matrix -->

What a reader should know about the last six states (Ohio, North Carolina, Michigan, Oregon, Washington and Maine):

- **Ohio and Michigan run on national defaults.** No state law on any of the five reforms was found in either state, and no local zoning rule is used (Ohio: 7 parking rules were read 2026-12-06, not yet used; most city codes there are published on commercial code sites, which this project does not read). So their ADU and missing-middle runs use the ledger's national ranges for how many lots already allow the reform. Their results say what the five reforms could add under national assumptions, not what each state's own rules allow today. Ohio's official online code refuses scripts, so some Ohio statutes were read only as printed in enacted bills, and some not at all.
- **North Carolina has new state law in its baseline.** Two 2026 session laws already do part of what two benchmarks ask. From January 2027, cities of 50,000 people or more outside the coastal area must allow an ADU with each single-family home (Session Law 2026-59), and no zoning rule may require parking spaces outside the coastal area (Session Law 2026-39). These laws hold with or without a reform, so they are part of the no-reform rules. The ADU and parking benchmarks count only what goes beyond them (appendix G.6). Four limits: the homes these laws bring by themselves are in neither the baseline number (it follows past permits) nor the benchmarks; the parking result rests on the tool's own, untested reading that the law bars every parking minimum; city size uses the 2020 Census, so cities that passed 50,000 since then (and areas outside city limits that cities zone) are not counted as covered, which makes the ADU result lean a little high there; and one statewide already-legal share is used inside and outside the covered cities.
- **Oregon, Washington and Maine have state law in the model.** Each already has state laws that do part of what several benchmarks ask. They were read from the official texts and are applied place by place in the no-reform rules and the reform alike (`assumptions/law/states/`, `assumptions/law/statutory_rights.yaml`), so the benchmarks count only what goes beyond them. No local zoning rule was read and no walkshed table is built. Since 2026-12-09 Maine's bus schedules are read from the operators' own feeds, so transit-oriented density is measured there too; where the measured part adds no homes in its likely range the tables say "0 (measured)", which is a measured zero, not a gap ([methods/tod.md](methods/tod.md) lists those states).
- **Data the build did not read.** Two federal hosts disallow scripts in their robots files: the Bureau of Labor Statistics data host (construction pay) and FEMA's flood-map service. The first four states were built under a recorded exception, which is not extended. For the last six, construction pay and flood-zone shares are "not in this build". No estimate reads either.
- **Walking distance.** The table's last column says whether the street-network walksheds were built. Without them the benchmark transit reform still runs (it uses straight-line distance); only the walk-distance variants are missing, and the transit screens and the alternatives list say so.
- **Smaller static pages.** Their saved results are in county form: the static site has no tract pages for them (the full local app does). Ohio, North Carolina and Michigan each have their own size budget, as do Oregon, Washington and Maine, so no other state loses anything to make room; whether each fits is measured when it is exported ([`docs/modules/web.md`](modules/web.md)). Ohio, North Carolina and Michigan have their context layer (the context files' budget was raised for seven states), except the sunny-yard share; Oregon, Washington and Maine have none in this build.
- **Baseline.** Each state's rule is picked by the same back-tested rule contest every state uses, with the same widening rules; it need not be the three-year mean the first four states ship. They now have the hold-out reliability study too: a dated amendment (2026-12-07, logged before any of them was scored) added them to the study with its method unchanged, so none of them carries the "thin data" tag any more. Their counts are in the table in section 4.2, kept whatever they show: North Carolina's state range missed most of its past windows, each time below the real total. Which of their inputs are local, borrowed or assumed is in the table above. Their baseline card is written by the same command as the other states' (Ohio, Oregon, Washington and Maine ship the three-year mean; North Carolina and Michigan the top-down share). The national county model's check stands beside each baseline instead (section 4.8).

### 3.6 Background facts (context), never in the estimate

- The tool also shows background facts beside the estimate: migration, jobs at large employers, investor-financed home purchases, a county screen, and a sun-and-shade pilot for backyard homes (Pennsylvania and Massachusetts).
- They never feed the estimate. No model module imports them (a test checks this), every value says `feeds_model: false`, and they sit outside every run fingerprint.
- **Patterns** compare two of these measures across a state's counties, from pairs declared in advance. Each is "a prompt for a question, not a finding".
- `make context STATE=PA` builds them. Method: [`docs/methods/context.md`](methods/context.md).
- A **national county model**, tested on past years, sits beside the baseline as a second opinion and never changes an estimate (section 4.8; [`docs/methods/county_model.md`](methods/county_model.md)).

## 4. Methodological approach

All model logic lives in the Python engine (`src/visionhousing/engine/`, [`docs/modules/engine.md`](modules/engine.md)). The interface only shows what the engine returns.

### 4.1 Logic flow

1. Fetch the sources and build the state data pack.
2. Project the baseline by county and building size.
3. For each reform, compute the added units by tract through channel A (new permission), channel B (lower cost), or both.
4. Remove overlap when several reforms are on.
5. Repeat steps 2 to 4 many times with inputs drawn from their ledger ranges (Monte Carlo draws, seeded so each run repeats exactly).
6. Report P10, P50 and P90 by county and state.

### 4.2 Baseline

The baseline carries each county's recent permits forward with a simple rule.

- **The contest.** Seven simple rules (averages over different windows, a median, a damped trend, two rules that borrow strength from similar counties or from the state, and their average) are back-tested on past five-year periods.
- **The choosing rule, written first.** It was written in `assumptions/backtest.yaml` before any score was computed. Among rules whose P10–P90 range caught the real total in a set share of past cases (`contest.coverage_band`), the one with the lowest typical miss wins, unless a simpler rule is within a set tolerance (`baseline.selection_tolerance`). If no rule is inside that band, the rule whose coverage is closest to 80% wins.
- **What happened.** **In every state no rule's coverage is inside the band, so each state's rule is that fallback pick ("closest coverage"), not the lowest-error pick the first branch describes** (table below).
- **Two changes after scores were seen.** The coverage the rule reads was redefined twice: first to use earlier start years only, then (27 November 2026) to score the range each rule actually ships. The second change moved Pennsylvania and Vermont to the three-year mean; the earlier picks stay as a named alternative (`baseline_prior_pick`). Both the contest block and the range-scoring block are fingerprinted in `assumptions/preregistration.yaml`, recorded after their first scores, and the file says so.
- **The range.** It comes from how far the winning rule missed in the past, using only years already observed at each past start date. Tested that way, the ranges catch the real total less often than the 80% a P10–P90 range aims for. A calibration fixed in advance (`oot_calibration`) widened them but did not reach the 75–85% band, so it was not adopted and the shortfall is stated as a limit (appendix B).
- The full method, including surge years, stress settings and error by kind of place, is in appendix B.

**The contest for Pennsylvania** (the chosen rule is marked):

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

**The state baseline under each of the seven rules.** How much the choice of rule matters: the five-year baseline each rule would give, built the way the engine builds it.

<!-- generated: baseline_rule_table -->
*Generated from `assumptions/calibration/baseline_rule_table.yaml` (command `visionhousing baseline-card --rule-table`). Each cell: the state baseline's middle value (P10-P90) over 2027-2031 under that rule, built as the engine builds it (the rule's own pools and bias-correction decision, the same widening; typical cycle), and the share of past county totals its range caught, on the range each rule ships. Only the shipped rule enters an estimate; the others are shown beside it and never subtracted from a reform.*

| Rule | PA | MA | WY | VT | OH | NC | MI | OR | WA | ME |
|---|---|---|---|---|---|---|---|---|---|---|
| `last_5_mean` | 151,882 (71,363-192,239); caught 58.6% | 76,712 (34,554-132,910); caught 61.4% | 11,765 (5,643-20,354); caught 61.8% | 12,126 (5,061-17,350); caught 60.0% | 153,630 (58,381-236,457); caught 60.5% | 469,175 (200,601-647,650); caught 47.3% | 108,462 (28,873-192,557); caught 55.3% | 88,240 (35,980-152,375); caught 49.5% | 215,759 (110,387-342,475); caught 55.9% | 32,253 (11,141-46,079); caught 62.5% |
| `last_3_mean` | 126,398 (55,887-153,628); caught 61.6% **(shipped)** | 66,715 (29,911-114,793); caught 63.3% **(shipped)** | 10,090 (4,860-17,764); caught 73.5% **(shipped)** | 12,340 (5,481-17,656); caught 63.3% **(shipped)** | 153,948 (62,170-205,874); caught 63.7% **(shipped)** | 466,972 (223,859-626,807); caught 48.7% | 108,485 (30,355-200,693); caught 56.4% | 77,835 (28,959-139,313); caught 57.1% **(shipped)** | 182,980 (89,823-288,786); caught 59.5% **(shipped)** | 31,438 (10,613-44,546); caught 66.2% **(shipped)** |
| `median_5` | 125,335 (55,056-151,219); caught 59.6% | 70,800 (31,620-127,971); caught 58.1% | 11,025 (5,262-20,481); caught 67.1% | 11,520 (4,790-16,475); caught 56.7% | 142,380 (46,898-199,043); caught 62.0% | 461,210 (184,032-645,461); caught 44.3% | 103,355 (24,724-214,190); caught 53.7% | 83,210 (34,872-176,685); caught 44.2% | 198,540 (96,813-319,847); caught 49.6% | 30,645 (10,671-45,017); caught 58.3% |
| `damped_trend` | 146,044 (62,900-211,801); caught 53.9% | 71,310 (32,605-139,175); caught 48.6% | 11,847 (5,427-17,375); caught 59.4% | 12,743 (5,059-19,108); caught 52.9% | 163,480 (67,761-392,956); caught 50.5% | 493,642 (243,176-934,427); caught 38.9% | 108,981 (31,985-704,395); caught 41.0% | 81,519 (33,836-192,463); caught 44.4% | 200,110 (100,340-375,341); caught 52.1% | 34,363 (10,246-51,793); caught 51.7% |
| `shrink_to_group` | 154,564 (72,623-195,633); caught 55.8% | 76,753 (34,573-132,982); caught 60.0% | 12,536 (6,016-21,688); caught 53.9% | 12,243 (5,110-17,517); caught 59.0% (prior pick) | 157,245 (59,755-242,021); caught 61.8% | 473,922 (202,631-654,202); caught 49.9% | 109,615 (29,180-194,604); caught 58.2% | 89,000 (36,290-153,677); caught 52.4% | 215,708 (110,361-342,394); caught 55.7% | 32,325 (11,166-46,182); caught 61.7% |
| `top_down_share` | 151,882 (71,363-192,239); caught 57.9% (prior pick) | 76,712 (34,554-132,910); caught 57.6% | 11,765 (5,648-20,354); caught 63.5% | 12,126 (5,061-17,350); caught 61.9% | 153,630 (58,381-236,457); caught 63.2% (prior pick) | 469,175 (200,601-647,650); caught 50.5% **(shipped)** | 108,462 (28,873-192,557); caught 59.5% **(shipped)** | 88,232 (35,976-152,341); caught 54.9% | 215,759 (110,387-342,475); caught 56.9% | 32,253 (11,141-46,079); caught 61.7% |
| `average` | 142,684 (62,362-170,323); caught 58.9% | 73,167 (33,261-131,078); caught 59.5% | 11,505 (5,448-19,127); caught 63.5% | 12,183 (4,858-17,408); caught 58.6% | 154,052 (56,104-228,037); caught 62.7% | 472,349 (209,371-675,149); caught 47.2% | 107,893 (30,737-236,889); caught 55.6% | 84,673 (33,569-152,576); caught 51.3% | 204,809 (102,119-317,255); caught 53.5% | 32,213 (10,964-45,800); caught 63.7% |

**Why each state's rule won.** PA: `last_3_mean`, closest-coverage fallback (no rule inside 75-85%); MA: `last_3_mean`, closest-coverage fallback (no rule inside 75-85%); WY: `last_3_mean`, closest-coverage fallback (no rule inside 75-85%); VT: `last_3_mean`, closest-coverage fallback (no rule inside 75-85%); OH: `last_3_mean`, closest-coverage fallback (no rule inside 75-85%); NC: `top_down_share`, closest-coverage fallback (no rule inside 75-85%); MI: `top_down_share`, closest-coverage fallback (no rule inside 75-85%); OR: `last_3_mean`, closest-coverage fallback (no rule inside 75-85%); WA: `last_3_mean`, closest-coverage fallback (no rule inside 75-85%); ME: `last_3_mean`, closest-coverage fallback (no rule inside 75-85%).
<!-- /generated: baseline_rule_table -->

**How often the baseline range caught the real total.**

- Out of time, the county ranges caught the real total well short of the 80% a P10–P90 range aims for (table below). The state range was caught more often, but at only a handful of start years per state. So the tool does not call the baseline range "likely".
- Every baseline range states its measured reliability: "In past years, ranges like this caught the real five-year total in N of M cases (out of time)". Its short label is "range (caught N% of past totals)".
- The counts come from a rule written down before they were made (`baseline_reliability` in `assumptions/backtest.yaml`). The state range is rebuilt at each past start year from the state's earlier totals only, with its widening. County ranges come from other counties' earlier errors in the same size class. They are shown for the state and for each county size group, in the baseline's formula and in the validation view.
- The reform ranges keep the name "likely range": they are simulation ranges, conditional on the baseline and the assumptions, with no past totals to check them against.
- A second calibration fixed in advance (`national_state_calibration`) built the state range from every state's earlier state-total errors, in two forms (one pool; a statewide shock plus each state's own part). One form fell below the 75–85% band and the other above it (above the band counts as wider than an 80% range should be, and the levels were not re-tuned afterwards). So neither was adopted and the state range is unchanged (appendix B).
- The shock form's ends multiply the shock's P10 by the residual's P10 (and the two P90s), which does not give an 80% range. So its result above the band does not show that a correctly built national pool would fail.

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

**What the baseline is built from, and the 2026 gap.**

- **Data.** The baseline reads the Building Permits Survey's estimated units in 1-, 2-, 3-4 and 5+ unit buildings from the final 2025 annual files. Only data released by the model's as-of date count.
- **The gap year.** The last full year is 2025 and the projected years are 2027-2031, so 2026 has no full-year count. The rule's yearly level is carried flat through it and adds nothing to the total.
- **Reconciliation.** The table checks each listed state's middle value against the state's own yearly totals. Pennsylvania, Vermont, Massachusetts and Wyoming ship the three-year mean, so each of their rows reads "matched" when the two agree. The rule contest picks each state's rule, so a later state may ship another rule. Michigan's row does not match: its county files sum a little below its state file, and the baseline middle is built from the county files, so the row shows both values.
- **Pennsylvania window sensitivity.** Pennsylvania's 2021 total is far above the later years, so a four-year window (2022-2025) is shown as a disclosed sensitivity. It was named when the shipped rule read 2021-2025. The shipped rule now reads 2023-2025, so the window no longer removes the 2021 spike and only adds 2022 (its difference is in the line below). It was named after the spike was seen, so it is not a pre-registered test and not a replacement baseline, and it is never subtracted from any reform.
- **Nowcast.** A nowcast of 2026 from the monthly year-to-date files posted by the cutoff is shown beside the carried level; no estimate uses it.
- **Written rule:** when the carried yearly level is outside the nowcast's low-high range, the baseline card shows a warning and the five-year baseline at the nowcast's pace, as a named alternative beside the headline, never in its place (`docs/modules/baseline.md`, "Baseline card"). The last column of the nowcast table says where that rule fires today.

<!-- generated: baseline_reconciliation -->
*Generated from `assumptions/calibration/baseline_reconciliation.yaml` (command `visionhousing baseline-card`, settings `assumptions/baseline_card.yaml`). Units: Estimated units in 1-, 2-, 3-4 and 5+ unit buildings (Building Permits Survey) (columns `est_1_units`, `est_2_units`, `est_3-4_units`, `est_5+_units`). Data release: 2025 annual files (final), posted 2026-05-14 (Last-Modified date of the state annual file). Information cutoff: 2026-12-02. Projected years: 2027-2031; gap year: 2026 (no full-year count; the rule's yearly level is carried through it).*

| State | 2021 | 2022 | 2023 | 2024 | 2025 | Shipped rule | Level years | State check |
|---|---|---|---|---|---|---|---|---|
| PA | 47,894 | 28,149 | 25,320 | 24,810 | 25,709 | `last_3_mean` | 2023-2025 | **126,398** = state component = 5 x mean of 2023-2025 state units = 5 x (25,320 + 24,810 + 25,709) / 3 = 126,398 units (rule last_3_mean, state series only; county shares do not change the sum) |
| MA | 19,853 | 16,830 | 13,214 | 14,338 | 12,477 | `last_3_mean` | 2023-2025 | **66,715** = state component = 5 x mean of 2023-2025 state units = 5 x (13,214 + 14,338 + 12,477) / 3 = 66,715 units (rule last_3_mean, state series only; county shares do not change the sum) |
| WY | 2,706 | 3,005 | 1,681 | 2,135 | 2,238 | `last_3_mean` | 2023-2025 | **10,090** = state component = 5 x mean of 2023-2025 state units = 5 x (1,681 + 2,135 + 2,238) / 3 = 10,090 units (rule last_3_mean, state series only; county shares do not change the sum) |
| VT | 2,319 | 2,403 | 2,456 | 2,654 | 2,294 | `last_3_mean` | 2023-2025 | **12,340** = state component = 5 x mean of 2023-2025 state units = 5 x (2,456 + 2,654 + 2,294) / 3 = 12,340 units (rule last_3_mean, state series only; county shares do not change the sum) |
| OH | 30,418 | 30,843 | 27,318 | 31,411 | 33,640 | `last_3_mean` | 2023-2025 | **153,948** = state component = 5 x mean of 2023-2025 state units = 5 x (27,318 + 31,411 + 33,640) / 3 = 153,948 units (rule last_3_mean, state series only; county shares do not change the sum) |
| NC | 94,874 | 94,118 | 98,853 | 95,163 | 86,167 | `top_down_share` | 2021-2025 | **469,175** = state component = 5 x mean of 2021-2025 state units = 5 x (94,874 + 94,118 + 98,853 + 95,163 + 86,167) / 5 = 469,175 units (rule top_down_share, state series only; county shares do not change the sum) |
| MI | 21,732 | 21,780 | 20,592 | 21,750 | 23,075 | `top_down_share` | 2021-2025 | **108,929** = state component = 5 x mean of 2021-2025 state units = 5 x (21,732 + 21,780 + 20,592 + 21,750 + 23,075) / 5 = 108,929 units (rule top_down_share, state series only; county shares do not change the sum); baseline middle in the saved run: **108,462**, does NOT match (467 homes below the state check) |
| OR | 21,916 | 20,321 | 17,697 | 14,621 | 14,839 | `last_3_mean` | 2023-2025 | **78,595** = state component = 5 x mean of 2023-2025 state units = 5 x (17,697 + 14,621 + 14,839) / 3 = 78,595 units (rule last_3_mean, state series only; county shares do not change the sum); baseline middle in the saved run: **77,835**, does NOT match (760 homes below the state check) |
| WA | 56,941 | 49,030 | 37,097 | 37,778 | 34,913 | `last_3_mean` | 2023-2025 | **182,980** = state component = 5 x mean of 2023-2025 state units = 5 x (37,097 + 37,778 + 34,913) / 3 = 182,980 units (rule last_3_mean, state series only; county shares do not change the sum) |
| ME | 6,530 | 7,094 | 6,183 | 6,034 | 6,979 | `last_3_mean` | 2023-2025 | **31,993** = state component = 5 x mean of 2023-2025 state units = 5 x (6,183 + 6,034 + 6,979) / 3 = 31,993 units (rule last_3_mean, state series only; county shares do not change the sum); baseline middle in the saved run: **31,438**, does NOT match (555 homes below the state check) |

**Window sensitivity `baseline_pa_window_2022_2025`** (PA, record only): 5 x (28,149 + 25,320 + 24,810 + 25,709) / 4 = 5 x 25,997 = 129,985 units; difference from the shipped state component 126,398 = 3,587 units (2.8%). Disclosed historical-window sensitivity. Named after the spike was seen, so not pre-registered. Not a replacement baseline; never subtracted from any reform or package result.

**2026 bridge, nowcast `baseline_bridge_nowcast_2026`** (diagnostic only; no estimate uses it). Latest monthly file released by the cutoff: `st2610y.txt` (posted 2026-11-25); the next file, `st2611y.txt`, had not been posted by the cutoff. Nowcast = year-to-date units / s, s = the same months' share of the full year in 2021-2025 (low, middle and high use the highest, median and lowest s). A year-to-date count is never a full year.

| State | Units Jan-Oct 2026 | Nowcast low-high | Nowcast middle | Carried yearly level | Check (written rule) |
|---|---|---|---|---|---|
| PA | 21,217 | 25,225-32,954 | 25,885 | 25,280 | inside the range: no warning |
| MA | 12,838 | 14,232-18,049 | 15,506 | 13,343 | **warning: 2026 running above the carried level**; at the nowcast level `baseline_at_nowcast_level_2026`: 77,530 (71,160-90,245), +16.2% against the shipped |
| WY | 1,545 | 1,634-1,995 | 1,907 | 2,018 | **warning: 2026 running below the carried level**; at the nowcast level `baseline_at_nowcast_level_2026`: 9,535 (8,170-9,975), -5.5% against the shipped |
| VT | 1,329 | 1,365-1,754 | 1,693 | 2,468 | **warning: 2026 running below the carried level**; at the nowcast level `baseline_at_nowcast_level_2026`: 8,465 (6,825-8,770), -31.4% against the shipped |
| OH | 26,441 | 30,891-32,347 | 31,245 | 30,790 | **warning: 2026 running above the carried level**; at the nowcast level `baseline_at_nowcast_level_2026`: 156,225 (154,455-161,735), +1.5% against the shipped |
| NC | 77,471 | 88,950-95,153 | 92,463 | 93,835 | inside the range: no warning |
| MI | 18,667 | 21,067-22,718 | 21,593 | 21,786 | inside the range: no warning |
| OR | 11,807 | 13,811-14,551 | 14,285 | 15,719 | **warning: 2026 running below the carried level**; at the nowcast level `baseline_at_nowcast_level_2026`: 71,425 (69,055-72,755), -9.1% against the shipped |
| WA | 31,367 | 35,924-38,844 | 37,115 | 36,596 | inside the range: no warning |
| ME | 6,053 | 6,761-7,307 | 7,090 | 6,399 | **warning: 2026 running above the carried level**; at the nowcast level `baseline_at_nowcast_level_2026`: 35,450 (33,805-36,535), +10.8% against the shipped |

*Check `baseline_nowcast_check_2026`: when the carried yearly level is outside the nowcast low-high range, the baseline card shows a warning and the five-year baseline at the nowcast's pace (the horizon times the nowcast middle; ends at its low and high). That sensitivity is a named alternative on the card: never the headline and never subtracted from a reform.*
<!-- /generated: baseline_reconciliation -->

### 4.3 Channel A: new permission

For reforms that make a new housing form legal:

```
added units (tract) = E   eligible sites
                    x f   share that physically fit
                    x p   share that are financially feasible
                    x h   yearly take-up among feasible sites
                    x ramp over years 1 to 5
                    x n   net new units per project
                    x (1 - x)  share not taken from the baseline
```

- `p` is a share, not a yes or no. The tract's published value and rent brackets are compared with the pro forma's break-even (the price or rent at which a project covers its cost).
- `h` is the main behavioural input and the main source of uncertainty. Its ledger range is set from places that passed a similar reform and published permit counts, and checked against observed ADU rates in California (appendix F.2).
- Where a project replaces a home (missing middle, transit-oriented density), the headline counts every new unit as a permit, minus the permits the baseline would have issued on the same site anyway. Net added homes also subtract the homes torn down. Both are reported.
- The ramp splits the five years: year value = total × ramp(t) / Σ ramp, so the years add up to the total in every draw.

**Which law counts, and from when.** `E` starts from the lots where the reform changes the rule in force (docs/modules/law.md). Four rules keep that honest.

1. **Effective date.** A law counts from its effective date, never its adoption or publication date. With no effective date stated, a reading counts only from the day a person saw it posted as the law. Pittsburgh's Ordinance 31 of 2026, for example, was passed on October 27 and took effect on October 29, 2026.
2. **Silence is not a ban.** An ordinance that does not list ADUs is not read as prohibiting them unless its own clause says unlisted uses are barred. With no such clause read, the answer is unknown and those lots take the statewide range.
3. **Current law in both arms.** A change already enacted with a later effective date applies from that date in the baseline and the reform alike. Vermont's 24 V.S.A. § 4412(1)(D) is one: from January 1, 2028 the four-unit right on lots with municipal water and sewer does not apply in districts that require more than four units. A pending bill never enters the baseline. Holding today's rules fixed is shown only as a separately named comparison, "freeze today's rules".
4. **Only what is new.** A reform counts only the designs it newly allows: where a district already allows four units, a six-unit rule adds the five- and six-unit options, not the whole site. Today this rule is applied where a state floor has been read (Vermont's four-unit right, and a town bylaw named in a Vermont variant). The missing-middle benchmark does not read municipal unit counts in any state, so there every tract uses the judgement share below (section 5).

### 4.4 Channel B: lower cost

For reforms that cut the cost of housing that is already legal:

```
added units (county) = baseline x adoption factor x elasticity x (cost saved / value per unit) x k
```

The adoption factor is the start delay and ramp over the five years ([`docs/methods/fees.md`](methods/fees.md)).

The elasticity is the supply response to a change in profit per unit. `k` is the share of the saving that reaches the building decision rather than raising land prices. A cross-check computes the same effect through the pro forma; both are reported side by side.

### 4.5 The question: scenario definitions

| Reform | Eligible sites | Fit | Feasible | Take-up and net units | Channel |
|---|---|---|---|---|---|
| ADUs | Single-family detached homes, plus attached homes at a lower fit, minus places where ADUs are already allowed | Lots with room for the modelled ADU | Homeowner pro forma, plus a non-financial share (family use) | Judgement range set from places with published ADU permits; not yet calibrated. One unit each | A |
| Missing middle | Lots with an existing single-family detached house in single-family-only zones (vacant lots, attached homes and conversions are not counted) | Lot at least one minimum size, the same for every building size | Value of 2 to 6 new units vs. the tract's home values | Yearly redevelopment rate among feasible lots. Net of the home removed | A |
| Transit-oriented density | Land and homes near a major stop | Developable share | Mid-rise pro forma at the higher floor area with less parking | Bounded by regional multifamily absorption | A and B |
| Parking reduction | Baseline multifamily and attached production | Not used | Cost saved per space not built | Supply response to the saving | B |
| Fee reduction | All baseline production | Not used | Half of the $50,000 fee saved per unit | Supply response. Who keeps the saving is the key input | B |

For missing middle, "restricted to single-family use" is a judgement share (`missing_middle.sf_only_zoned_share`, section 2.3) in every tract of every state; the benchmark does not use municipal readings for it, so a town read as already allowing two homes changes nothing there. Named variants do (Vermont). For ADUs, in counties whose municipal rules are read, lots count by their legal status.

Pennsylvania bills (both did not pass; the session ended 30 Nov 2026; kept as what-ifs, compared with the ADU reform, never added to it):

- **HB 2186.** One ADU by right on detached, attached and 2 to 4 unit lots, statewide.
- **SB 1346 variant.** Single-family detached lots only. Excludes Philadelphia and Pittsburgh (outside the Municipalities Planning Code). Utility connection fee set to zero.

The five benchmark presets stay exactly as the Handbook defines them. Beside them sit **refinements** (better measurement of the same reform, for example ADU lots counted by legal status where town rules are read) and **named variants** that each answer one question on the same draws (for example tight or easy homeowner financing for ADUs, the most profitable building size for missing middle, "no response" for parking, fee deferral instead of a cut, and network walking distances for TOD). Details: appendix C.2; methods: [ADU](methods/adu.md), [missing middle](methods/missing_middle.md), [parking](methods/parking.md), [fees](methods/fees.md), [TOD](methods/tod.md).

### 4.6 The answer: headline results

**Pennsylvania, default run** (Vermont: section 3.4; year-by-year split: appendix E). Each reform's range is its likely range; the middle is P50:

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

**Reforms together: packages and overlap.**

- A lot is used once. ADUs and missing middle compete for the same lots.
- A single-family lot near a major stop counts under the denser reform, TOD. This rule is applied tract by tract and tested: in each tract the missing-middle units inside the transit area leave the package and join the overlap step (`engine.packages.TOD_WINS_OVER_MIDDLE`). What is still missing is a rule for an ADU on land the TOD reform redevelops, so in "All five together" such a lot can still count an ADU and a TOD site. The size of that double count has not been measured.
- Parking and fee savings enter the ADU and missing-middle pro formas, read from the partner reform in each draw (its own variant and ranges): a missing-middle builder gets the fee cut times the fee reform's pass-through share, an ADU owner the whole cut; a fee deferral or a parking variant that keeps every space adds nothing (appendix D.1). The fee cut does not enter the TOD pro forma, so the package leaves out any fee-cut gain on TOD sites; that gap has not been measured.
- Each part's middle (P50) is the middle of its own draws, so the parts' middles need not add up to the middle of the combined total. The combined range is read from the summed draws. The waterfall table adds each step's mean over the draws beside its range when the saved run carries it; the means add up, the middles need not.
- The result is shown as: sum of parts, minus overlap, plus interaction, equals combined (appendix D.1).

### 4.7 Where and why

- **Where.** The engine computes every reform by census tract and adds tracts up to counties and the state in each draw, so county results sum to the state total. The Map and the Place screen show homes added by county; the year-by-year split is in appendix E. District results are split from tracts (appendix F.3).
- **Why.** Each reform's funnel follows its lots from eligible, to with room, to feasible, to built, to counted. The step that stops most homes is named on the Reform screen as the binding constraint. The inputs that move each answer most are in section 6.
- **ADUs or fees first.** In Pennsylvania the two are too close to call at the middle: their likely ranges overlap and neither adds more in a clear majority of paired draws. No single input decides the order: moved one at a time, four inputs flip it inside their ranges (the share of lots where ADUs are already legal, the share of the fee cut that reaches builders, the first-year response to the fee cut, and the years to its full response), and more inputs flip it when pinned at one end of their range. Compare names the share of draws; the [Policy Scenario Comparison](POLICY_SCENARIO_COMPARISON.md) prints it, each flip value and the inputs that flip it at one end.

### 4.8 How sure

**Uncertainty.**

- Every input has a low, central and high value and a shape.
- Baseline and reform effect are drawn together. In each draw a reform's added homes are "with the reform" minus "without it" in the same simulated future. For the fee cut and the parking reform, which scale the baseline's own draws, part of the uncertainty about the future level of building cancels in the difference; ADUs, missing middle and TOD take no baseline draw. The tool compares each range with its own middle before calling an effect less uncertain than the baseline.
- Results are shown as P10, P50 and P90, in words: "likely between ... and ...". The same range is also written as a frequency: "in eight of ten simulated futures, between X and Y homes". A reform's likely range is a simulation range: it has not been checked against the results of past reforms.
- The fee cut is the only benchmark reform with a direct public cost, and it applies to every permitted home, not only the extra ones. The tool reports the revenue given up and the cost per added home (appendix D.2).

**Calibration and validation, in brief.**

The engine never trains anything at run time. Each validation job writes a small reviewed file that the engine reads or shows beside the results; where a job's rule was written down before its result was seen, the file says so. Built: the baseline rule contest and its error by kind of place; small-state baseline ranges; the ADU physical-fit table (Pennsylvania lots, borrowed and widened elsewhere); approval timing and drop-out from California's Annual Progress Reports; Philadelphia permit timing; before-and-after permits in cities that legalised 2–4 unit homes; checked records of other states' laws and studies; the hide-the-data test; and take-up fitted to real places (below). None of these is a causal estimate of a Pennsylvania reform. They bound the assumptions and show where the model's ranges are plausible. Details: appendix F. Results can also be read by state House and Senate district (appendix F.3).

**Which exercise a count refers to.** Coverage counts quoted on different screens come from different studies, start years and geographies. Each has a validation card naming its study, start years, target (five-year total of units authorized), geography and data release, with an interval score that penalises both misses and width, the signed error, error by size, the count on start years five years apart (overlapping windows share four of five years, so 8 overlapping windows are about 2 independent checks) and a timeline of each fold (`docs/modules/validation_cards.md`; the validation screen's data carry the cards). Two things make these counts somewhat favourable and are disclosed on every card: each rule was chosen on the full record, which includes the years it is scored on, and the rule contest describes counties with today's place types.

**Take-up: judgement beside the record.** ADU take-up is team judgement. A study fitted it to California's ADU permits, 2022 to 2025, over a feasible share that is bounded, not measured. The result is an upper reference: one named alternative, tagged "upper reference, fitted to California", never the headline and never the widest swing. Six cities that allowed 2 to 4 homes on single-family lots saw no measurable rise in those permits in five years; that record is evidence only, because no fair bridge turns it into a rate per feasible lot. In the record's own units the missing-middle benchmark sits inside the six cities' interval, but that interval also holds zero, so the record cannot tell the benchmark from zero. Rules were fixed in advance ([`docs/methods/takeup_fit.md`](methods/takeup_fit.md)).

**Past reforms: which law, which year.** The before-and-after panel was audited for its treatment dates (`docs/modules/evidence_retro.md`, "Treatment-date audit"). Saint Paul is now scored from the ordinance that allowed 2 to 4 homes per lot, and up to 6 with bonuses (effective 2023-11-26, scored from 2024), not its earlier small-homes phase; Portland stays scored from 2022 under the published convention (a rule starting after June 30 counts from the next year). Every case's interval still includes zero under every date convention tried: no change in 2-4 unit permits could be told apart from ordinary cities.

<!-- generated: county_model_overview -->
**National county model (a check beside the baseline, never part of the estimate):** Tested on earlier years, both fitted models (a Poisson model and a boosted tree model) are less accurate than the shipped rule: their typical miss was 61% and 64%, against 47% for the shipped rule, over 29,120 past five-year windows of 2,912 counties. Every model's likely ranges fall under the 75% to 85% band, the shipped rule included, out of time and with a Census division held out: out of time they caught 74% (Poisson model), 63% (boosted tree model), 74% (shipped rule) and 74% (national average) of past county windows, and the overlapping windows (target years 2012 to 2025) hold only about 2 independent five-year periods, all in the recovery after the late-2000s housing crash. With a named region held out whole, the Poisson model's ranges caught 83% of windows in the Midwest, 64% of windows in the Sun Belt and 82% of windows in the Rust Belt; in all three its middle missed by more than the shipped rule's, and the Sun Belt has the lowest coverage for every model, the shipped rule included (62%). Beside the shipped baseline, the two ranges overlap in all 6 states with saved runs, and the county model's middle is inside the shipped range in Massachusetts, Michigan, Ohio, Vermont and Wyoming; in Pennsylvania its middle (164,000) sits above the shipped range (55,900 to 154,000), and as the county model is the less accurate of the two on past years, this is not a correction of the estimate; North Carolina is not set beside it (not compared: 1 of the state's 100 counties is left out of the county model).
<!-- /generated: county_model_overview -->

### 4.9 Use it

Every screen has **Share and export**: a brief, a hearing brief, a CSV table, slides and a share link. Each reads the same run record as the screens, so the numbers match, and each carries the run id, the frozen date, the sources and the limits. Section 7 says who should use which, and for what.

## 5. Limitations and known edge cases

- **Permits are not homes.** Some permitted units are never built. Completion lags permits.
- **Five years only.** Effects after 2031 are not modelled.
- **The 2026 gap.** The last full year of permit data is 2025. 2026 has no full-year count by the as-of date, so the baseline carries its 2025 rule level through 2026; a monthly nowcast is shown as a check only. A year-to-date count is never treated as a full year.
- **No parcel answers.** Results are for tracts, counties and the state.
- **Take-up is uncertain.** Few places publish clean before-and-after counts. The range is wide on purpose. The California fit is an upper reference, not a measurement for any state in the tool (section 4.8).
- **Compliance and approval time.** The model assumes local governments apply the state rule. It cannot model resistance. Approval delay is illustrative only: no Pennsylvania source publishes application dates, so the timing ranges come from Philadelphia's zoning-to-building stage and from California, and are labelled as borrowed.
- **ADUs and permit statistics.** Some ADUs are permitted as additions or conversions and never appear in the Building Permits Survey; the headline leaves them out and shows them beside it (section 1). Which attached ADUs the survey counts depends on each permit office, so the attached-ADU line is an upper bound, not a measured count.
- **Borrowed calibrations.** Ranges measured in Pennsylvania (ADU lot fit) are borrowed, widened, by other states; timing ranges are borrowed from California. Each is labelled where it is used.
- **Philadelphia.** The baseline's own back-test is far off in Philadelphia, partly because of a surge of permits before a tax-abatement change, so its range is widened from its own errors. Treat Philadelphia's numbers as the least certain county result.
- **Districts.** District results are split from tracts and counties by 2020 home counts. Districts flagged as split rest on that split more than on their own data.
- **Water, sewer and hazards.** The tool screens where public sewer service and flood zones are recorded, as context. It does not limit any estimate by them.
- **Who benefits.** The model cannot say who lives in the new units or what they pay.
- **Labour and materials.** Construction capacity limits are not modelled.
- **Transit areas.** Some added units near transit may move from elsewhere in the region rather than add to the state total. In Massachusetts the TOD reform counts, on land that state-required multi-family (Section 3A) districts already zone, only the capacity above what the district allows (the parcels' modeled capacity); which part of that land lies inside the walk distance is worked out from areas, not outlines, and towns not yet in the compliance atlas are not resolved by tract.
- **Validation counts are few and overlapping.** Past coverage counts rest on start years one year apart whose five-year windows overlap, all in one housing cycle; the rule being scored was chosen on the full record, and the rule contest uses today's county place types rather than those known at each start year. Each count's validation card says so and shows the smaller non-overlapping count.
- **Past reforms are evidence, not effects for Pennsylvania.** Two reform dates could not be re-read on an official page by script (Raleigh, Arlington County); a browser read of both official pages confirmed them on 2026-12-05. Spokane's is known to the month only. The panel measures city-wide rates, not the lots a rule actually changed.
- **Rules written down but not yet in the calculation.** Each is stated where the rule is described, and listed here so it is not missed.
  1. *ADUs on land TOD redevelops*: no rule yet stops a lot near a major stop from counting an ADU and a TOD site in one package (section 4.6). Transit over missing middle is applied.
  2. *Fee cut and TOD*: the package's fee cut does not reach the TOD pro forma (section 4.6). Adding it would be a named variant, not a change to a benchmark.
  3. *Municipal readings for missing middle*: the benchmark does not use them; every tract uses the judgement share `missing_middle.sf_only_zoned_share` (section 4.5). Named variants do (Vermont).
  4. *The three-storey limit*: the missing-middle prototypes are fixed three-storey buildings. Changing the ledger entries `missing_middle.max_storeys` or `missing_middle.units_per_project` does not change the missing-middle estimate. One minimum lot size (`missing_middle.min_lot_sqft`) serves every building size from two to six units, so larger buildings may be counted on lots too small for them.
  5. *Regional construction cost*: the ADU, missing-middle and TOD functions accept a cost factor per tract (`cost_factor`), but no pack carries that column, so the factor is 1 everywhere and every tract uses statewide hard costs. The pack's county table holds construction pay only, one part of project cost; the hide-the-data test's pay masks change nothing.
- **Missing middle replaces existing houses only.** Its eligible lots are those with an existing single-family detached house. Vacant single-family land, attached homes and conversions of an existing house are not counted, and every project buys and demolishes a house.
- **Validation studies: what they do and do not test.** The small-state (donor-pool) studies score the `last_3_mean` rule. Since the contest scores the range each rule ships, each of the first four states ships `last_3_mean`, so for them the studies test the shipped rule; they score state totals only, and the baseline's own reliability counts (section 4.2) remain the ones for the shipped county and state ranges. The national "shock" form of the state-total calibration multiplies the shock's P10 by the residual's P10 (and the two P90s), which is not an 80% range; its "above the band" result therefore does not show that national pooling fails. The California timing ranges are taken over all applications, with never-issued ones still waiting, and each end is the lowest or highest value across places taken separately, so the approval-timing lever partly treats drop-out as delay.
- **Evidence named in words only.** Some judgement entries in the Assumption Ledger cite a study or a city's figure in their rationale without a source id attached (for example `adu.hard_cost_per_sqft` and `adu.loan_share`). Treat those values as team judgement until a source is attached.
- **Known refinements not made before submission.** Reviewed and deferred, each inside the stated ranges or a named option rather than a benchmark headline: how the ADU lever cards mix two take-up methods; the financing variants; the benchmark's no-parking and 600 sq ft terms in the already-legal test; the ADU hazard factor after 2031; rent that does not scale with unit size (ADU, TOD); the mid-rise floor area; the public cost base; the major-stop rule on a real pack; the two judgement sets for parking still built; the tornado basis, ranking-stability set, parking dial and variance shares; the project-choice and sewer-screen options (the sewer screen rests mostly on one assumed value); permit value per unit beside the judged hard costs; Massachusetts parcels, Vermont water service areas and more Pennsylvania ordinances.
- **Survey error.** Survey estimates have margins of error. Small tracts are noisy.
- **Edge cases.** Tracts with no homes give "no data", not zero. Open top brackets give a lower bound. Counties with imputed permit counts are flagged. Where too few bus schedules are published, transit-oriented density is labelled *not measured*: no statewide number is shown, and it is left out of the ranking. "No data" and "not modelled" are shown in grey and never count as a result.

## 6. Sensitivity notes

Sensitivity results come from the engine (`docs/modules/sensitivity.md`; methods in appendix F.4).

- **Tornado.** Each input is swung from its low to its high value with the others held central. Inputs are ranked by how much the state total moves.
- **Joint check.** Rank correlation between sampled inputs and the result confirms the order when inputs move together.
- **What would narrow the range.** For each input, the share of the spread in the result that would go away if that input were known exactly, computed from the run's own draws. The tool turns the top inputs into a short research agenda: "Knowing X would shrink the range by about Y%".
- **Policy dials.** Each reform at a few levels on the same seed; the benchmark level is the headline exactly. Readouts: "each step adds about X homes", the level where returns fall off, and "which level reaches N homes".
- **Ranking stability.** The top inputs per reform are pinned at their ends; the tool reports whether the order of the reforms changes and which reforms have overlapping likely ranges.
- **Choices the user can change.** Cycle strength, transit distance, fee view, and each assumption's low, central or high value.

**Top three inputs per reform, Pennsylvania:**

<!-- generated: top_drivers_pa -->
*Generated from the tornado saved with each reform's run in `web/public/data/PA/runs/`. Each input is moved alone from its low to its high value (Assumption Ledger) while the others stay central; the figures are the five-year homes the reform adds at each end.*

| Reform | Input | Added homes at its low value | At its high value |
|---|---|---|---|
| Accessory dwelling units | Share of feasible lots that add an ADU each year (`adu.takeup_feasible_annual`) | 1,500 at 0.003 | 12,500 at 0.025 |
| Accessory dwelling units | Construction cost of a new detached ADU per square foot (`adu.hard_cost_per_sqft`) | 9,700 at 175 | 2,630 at 375 |
| Accessory dwelling units | Share of fitting lots where an owner builds for family use regardless of rent (`adu.nonfinancial_share`) | 3,460 at 0.01 | 8,910 at 0.15 |
| Missing middle | Share of feasible lots redeveloped each year (`missing_middle.redevelopment_hazard_annual`) | 97 at 0.0005 | 1,950 at 0.01 |
| Missing middle | Capitalisation rate used to value the finished building (`missing_middle.cap_rate`) | 1,480 at 0.05 | 139 at 0.075 |
| Missing middle | Rent premium of a new 2-6 unit building's homes over the census two-bedroom median (`missing_middle.new_unit_rent_premium`) | 200 at 1.05 | 1,480 at 1.5 |
| Transit-oriented density | Capitalisation rate used to value a finished mid-rise building (`multifamily.cap_rate`) | 1,250 at 0.045 | 0.732 at 0.07 |
| Transit-oriented density | Construction cost per square foot, mid-rise apartment building (`multifamily.hard_cost_per_sqft`) | 1,170 at 230 | 3 at 400 |
| Transit-oriented density | Floor area per mid-rise apartment (`multifamily.unit_size_sqft`) | 1,230 at 700 | 145 at 1,000 |
| Parking requirement reduction | Extra units a small site can hold when parking is not required (`parking.site_yield_gain`) | 693 at 0 | 1,890 at 0.15 |
| Parking requirement reduction | Medium-run supply response to a change in profit per unit (`supply.elasticity_medium_run`) | 608 at 0.3 | 1,790 at 2 |
| Parking requirement reduction | Share of a cost saving that reaches the decision to build (`supply.saving_passthrough_k`) | 677 at 0.2 | 1,650 at 0.9 |
| Development fee reduction | Share of a fee cut that reaches the decision to build (`fees.passthrough_k`) | 545 at 0.05 | 10,900 at 1 |
| Development fee reduction | Medium-run supply response to a change in profit per unit (`supply.elasticity_medium_run`) | 1,640 at 0.3 | 10,900 at 2 |
| Development fee reduction | Baseline housing cycle (permits at the low or high end of their likely range) (`engine.baseline_cycle_position`) | 2,410 at 0.442 | 6,620 at 1.22 |
<!-- /generated: top_drivers_pa -->

What changes when an input changes, in short: for ADUs, take-up and construction cost dominate; for missing middle and transit-oriented density, whether a new building is worth more than it costs (cost per square foot, and the capitalisation rate: the yearly yield investors ask of a finished building); for parking and fees, how strongly builders respond to a saving and how much of the saving reaches them rather than raising land prices. The table above gives the size of each swing.

## 7. Intended users and appropriate use cases

| User | Appropriate use | Not appropriate |
|---|---|---|
| State legislator or staffer | Compare reforms by likely range and read the caveats | Quoting the middle value as a promise |
| State housing agency analyst | Change assumptions, see which matter, download a full run | Budget or revenue forecasting |
| County or municipal planner | See the county range and the data tier behind it | Parcel or site decisions |
| Economist or reviewer | Check the evidence, back-tests and interval coverage | Treating the model as causal proof |
| Advocate or journalist | See which reform does the most, and why | Claims about rents, prices or who moves in |

**Good use:** comparing reforms against each other and against the baseline; finding which assumptions matter and what evidence would narrow them; checking how a proposed bill differs from the benchmark reform; seeing which counties carry most of a reform's effect, and how sure the tool is there.

**Poor use:** predicting an exact number of homes; any decision about a single property; reading a county with flagged data (imputed permits, borrowed calibrations) as precisely as a state total; applying the results after 2031 or under economic conditions very different from those the run holds constant.

**Using it in another state.** Run `make data STATE=XX` and `make export-static STATE=XX`. The tool shows, for every input, whether the state's own data was used or a fallback, and widens ranges where it falls back. Read the state's report card before quoting a number.
