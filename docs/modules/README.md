# Module notes

One plain-language note per part of the code. Each note says what the module does, the terms it uses, and how it is tested. The method notes in [`docs/methods/`](../methods/) explain each reform's numbers and evidence.

How the packages fit together, the rules every module keeps, and how to extend the tool: [the architecture map](../ARCHITECTURE.md).

## Data

| Note | Code | What it covers |
|---|---|---|
| [Data fetch](data_fetch.md) | `src/visionhousing/data/http.py`, `registry.py`, `manifest.py`, `sources.yaml` | The network layer, the source registry, the data manifest and the provenance rows |
| [Network manners](host_policy.md) | `src/visionhousing/data/host_policy.py`, `assumptions/host_policy.yaml` | At least one second between two requests to a host (more where its robots file asks), and the hosts whose robots file disallows the build's paths, which are never asked |
| [Building Permits Survey](bps.md) | `src/visionhousing/data/sources/bps.py` | Reads the county and state permit files into one tidy table of units by year and building type |
| [American Community Survey](acs.md) | `src/visionhousing/data/sources/acs.py`, `src/visionhousing/features/acs.py` | Reads the 5-year summary files and turns them into tract housing features |
| [Census blocks and density](blocks.md) | `src/visionhousing/data/sources/blocks.py`, `src/visionhousing/features/density.py` | Reads the block attribute table and measures tract density and a lot-size proxy |
| [Transit stops](transit.md) | `src/visionhousing/data/sources/transit.py`, `src/visionhousing/features/transit.py` | Reads public bus and rail timetables, picks the major stops and measures each tract's access to them |
| [Data report card](report_card.md) | `src/visionhousing/data/report_card.py` | Says for each model input whether a state's pack uses it, has it, assumes it or lacks it, with its tier and coverage |
| [Boundaries](boundaries.md) | `src/visionhousing/data/sources/boundaries.py` | Turns the county and tract boundary files into small GeoJSON for the map |
| [Prices, rates and costs](prices.md) | `src/visionhousing/data/sources/prices.py`, `costs.py` | House price index, mortgage rates and the county construction-pay index |
| [Place profile data](place.md) | `src/visionhousing/data/sources/jobs.py`, `incentives.py`, `safety.py`, `xlsb.py`, `place.py`; `src/visionhousing/features/jobs.py`, `incentives.py`, `safety.py`; `profile/sections/jobs.py`, `incentives.py`, `safety.py` | Jobs, tax-credit and incentive areas, and reported offenses for the place profile |
| [Safety and distress](safety.md) | `src/visionhousing/data/sources/phl_safety.py`, `safety.py`; `src/visionhousing/features/safety_local.py`, `safety.py`; `profile/sections/safety.py` | Keyless Philadelphia police, shooting, code-violation and 311 counts per tract and year, plus the FBI path when a key is set |
| [Local refinement data](local_data.md) | `src/visionhousing/data/local.py`; `src/visionhousing/data/sources/munstats.py`, `phl_opa.py`, `alle_assess.py`, `local_permits.py`, `phfa.py`, `opendata.py`; `src/visionhousing/features/zoning_status.py`, `parcels.py`, `owners.py`, `pipeline_local.py`; `profile/sections/zoning.py`, `plans.py`, `parcels.py`, `owners.py`, `pipeline_local.py` | Municipal zoning and plans (Pennsylvania), parcels and owners (Philadelphia, Allegheny), city permits and LIHTC awards for the place profile |
| [Massachusetts 3A capacity and estimated sewer](ma_capacity.md) | `src/visionhousing/data/sources/ma_capacity.py`; `src/visionhousing/features/ma_capacity.py`, `ma_capacity_build.py`; `assumptions/ma_intake.yaml`; `visionhousing ma-capacity` | Existing Section 3A modeled capacity split across tracts by area (parcels or district total, never both), and MassDEP estimated sewer service as its own evidence class |
| [Massachusetts intake](ma_intake.md) | `src/visionhousing/data/sources/ma_intake.py`; `src/visionhousing/features/ma_intake.py`; `assumptions/ma_intake.yaml` | MBTA Communities (Section 3A) districts and compliance status, and the state ADU survey, as Massachusetts pack tables |
| [Permit timing](permit_timing.md) | `src/visionhousing/data/sources/phl_permit_timing.py`, `src/visionhousing/features/permit_timing.py`, `visionhousing permit-timing` | Philadelphia zoning-to-building permit stage lag with Kaplan-Meier censoring, and new-home permit counts by month, for the approval-timing case |
| [California validation](validation_california.md) | `src/visionhousing/validation/`, `assumptions/validation_california.yaml`, `visionhousing validate-california` | California APR application, entitlement, permit and completion stages: attrition and elapsed time with Kaplan-Meier censoring, ADU permits per 1,000 lots, comparison records, transferred timing ranges and the ADU plausibility table |
| [Plausibility data](validation_plausibility.md) | `src/visionhousing/validation/plausibility.py`, `assumptions/plausibility.yaml`, `GET /api/v1/plausibility/{st}` | Each reform's rate per 1,000 eligible lots (and per 100,000 residents) per year from the run's records, beside observed rates with caveats, the observed band and a rule-written sentence |
| [State intake](intake.md) | `src/visionhousing/intake/`, `assumptions/intake.yaml`, `src/visionhousing/api/intake.py`, `visionhousing state-readiness`, `state-intake`, `reproduce` | Per-input intake manifest, the six value states, verified-exposure and transferred-take-up fractions, the five-step readiness check and "reproduce this number" metadata |
| [Donor-pool validation](validation_donor_pool.md) | `src/visionhousing/validation/donor_pool.py`, `assumptions/validation_donor_pool.yaml`, `visionhousing validate-donor-pool` | National BPS county panel; hold-out-state back-tests of the baseline's state range with errors from the state itself, Pennsylvania, all states, all counties or a matched donor pool; pre-stated adoption rule; separate baseline-performance and reform-evidence confidence signals |
| [Law, zoning and policy](law.md) | `src/visionhousing/law/`, `src/visionhousing/data/sources/legislation.py`, `assumptions/law/`; `profile/sections/zoning.py`, `plans.py`, `state_law.py` | State planning-code sections and bills, county zoning reach and plans, municipal ADU, lot and parking rules; the rule-based ordinance reader |
| [State rights in the no-reform case: law](law_state_rights.md) | `src/visionhousing/law/state_rights.py`, `assumptions/law/statutory_rights.yaml` | Which enacted state laws (North Carolina's 2026 ADU and parking laws) hold in the no-reform case, from when, and in which cities and counties |
| [Place-by-place state rights: law](law_place_rights.md) | `src/visionhousing/law/place_rights.py`, `assumptions/law/statutory_rights.yaml` | Where and in which window years Oregon's, Washington's and Maine's state rights reach, by place groups tested on the 2020 Census counts and by county-group and city-size dates |
| [Zoning districts: reviewed rules and lot weights](zone_rules.md) | `src/visionhousing/law/zone_rules.py`, `rule_weights.py`, `zone_build.py`; `src/visionhousing/data/sources/zoning_layers.py`; `assumptions/law/zone_rules.yaml`, `zone_weights.yaml`; `visionhousing zone-rules` | The Pennsylvania pilot: reviewed rules by district, overlay and date (`zone_rule`), blocks split among districts by area into lots per opportunity class (`rule_area_weights`), with unresolved, unmatched and sliver totals |
| [Retrospective reform panel](evidence_retro.md) | `src/visionhousing/evidence/retro.py`, `src/visionhousing/evidence/retro_audit.py`, `src/visionhousing/evidence/retro_current_pool.py`, `assumptions/evidence/retro_design.yaml`, `assumptions/evidence/retro_audit.yaml`, `assumptions/evidence/retro_current_pool.yaml`, `visionhousing evidence-retro` | Small-building permits before and after six city reforms, against cities that did not reform, with a design fixed before any estimate; treatment-date audit (which law and phase, the year convention, before and after); the audited design on today's comparison pool as a labelled update beside the original pool |
| [Validation cards](validation_cards.md) | `src/visionhousing/validation/cards.py`, `assumptions/validation_cards.yaml`, `visionhousing validate-cards`, `GET /api/v1/validation` (`cards`) | The study, origins, target, geography and release behind each published coverage count, with an interval score, signed error, error by size, a non-overlapping subset and a fold timeline |
| [Take-up fitted to real places](validation_takeup.md) | `src/visionhousing/validation/takeup_fit.py`, `assumptions/validation_takeup.yaml`, `visionhousing validate-takeup` | ADU take-up fitted to California's permit reports over a bounded feasible share (a new ledger entry for one named alternative, an upper reference); the six-city missing-middle record and its bridge, evidence only; rules fixed in advance |
| [Take-up card](takeup_card.md) | `src/visionhousing/api/takeup_card.py`, `assumptions/validation_takeup.yaml` (`words.card`), `GET /api/v1/validation` (`takeup_fit`) | The two judgement take-up rates beside what real places did: what was measured, what was bounded and the result, the reasons the benchmark stays the headline, and the rules fixed before the fit |
| [Nested rule selection](validation_nested_selection.md) | `src/visionhousing/validation/nested_selection.py`, `assumptions/validation_nested_selection.yaml`, `visionhousing validate-nested-selection` | Pre-registered test: the baseline rule re-chosen at each past start year from matured cases only, with permit-only place types, scored like the measured reliability; fold audit and parity check |
| [Cross-state comparison records](evidence_states.md) | `src/visionhousing/evidence/`, `assumptions/evidence/states/`, `visionhousing evidence-states`, `GET /api/v1/evidence/states` | Checked records of laws, court decisions and studies in other states and cities, and the state by policy type completeness matrix |
| [Legislative districts](districts.md) | `src/visionhousing/districts/`, `src/visionhousing/data/sources/sld.py`, `src/visionhousing/api/districts.py`, `visionhousing districts` | Tract- and county-to-district weights from 2020 blocks, per-draw district totals, split shares, district outlines and the districts endpoint |
| [Cost and affordability](affordability.md) | `src/visionhousing/data/sources/affordability.py`, `src/visionhousing/features/affordability.py`, `profile/sections/affordability.py`, `assumptions/affordability.yaml`, `visionhousing affordability` | HUD CHAS cost burden by income and tenure, income limits (AMI by household size) and affordable rents for the engine, assisted homes and expiring contracts, the county stock ledger |
| [Water and sewer readiness](infrastructure.md) | `src/visionhousing/data/sources/infrastructure.py`, `src/visionhousing/features/infrastructure.py`, `infrastructure_build.py`, `profile/sections/infrastructure.py`, `assumptions/infrastructure.yaml`, `visionhousing infrastructure` | Official sewer and water service areas per tract (verified, outside, constraint, unknown), Act 537 plan age, EPA sewersheds and CWNS needs as context, provider contacts |
| [Hazards and land](hazards.md) | `src/visionhousing/data/sources/hazards.py`, `geotiff.py`, `src/visionhousing/features/hazards.py`, `hazards_build.py`, `profile/sections/hazards.py`, `assumptions/hazards.yaml`, `visionhousing hazards` | FEMA flood-zone, Annual NLCD developed and impervious, and 3DEP slope shares per tract on a 30 m grid |
| [State data pack](pack.md) | `src/visionhousing/data/pack.py`, `visionhousing fetch` and `build` | Builds one small folder per state that the engine and the interface read |
| [Testland](testland.md) | `scripts/make_testland.py`, `tests/fixtures/testland/` | The synthetic test state the tests and the interface run on offline |
| [Demo state](demo_state.md) | `scripts/make_demo_fixture.py`, `tests/fixtures/demo_state/`, `tests/test_demo_state_reconcile.py` | A second tiny synthetic state with the hard cases of a decision demo; every account reconciles in every draw |

## Features

| Note | Code | What it covers |
|---|---|---|
| [Brackets](brackets.md) | `src/visionhousing/features/brackets.py` | Shares of homes or rents above a break-even, from published bracket counts |
| [ACS tract features](acs.md) | `src/visionhousing/features/acs.py` | Housing mix, values and rents by bedroom per tract (in the ACS note) |
| [Density features](blocks.md) | `src/visionhousing/features/density.py` | Housing density and lot size per home from blocks (in the blocks note) |
| [Transit walksheds](transit_walk.md) | `src/visionhousing/features/transit_walk.py`, `walkshed.py`; `src/visionhousing/data/sources/osm.py`, `transit_peaks.py`; `visionhousing transit-walk` | Peak frequent-bus rule (15 minutes in both weekday peaks) and network walksheds on OpenStreetMap at 1/4, 1/2 and 3/4 mile, per tract, next to straight-line circles |
| [Places like this one](typology.md) | `src/visionhousing/features/typology.py`, `profile/sections/typology.py` | Seeded k-means groups of similar counties and tracts, rule-made group names and nearest neighbours |

## Ledger

| Note | Code | What it covers |
|---|---|---|
| [Assumption Ledger](ledger.md) | `src/visionhousing/ledger/` | Loads and checks `assumptions/parameters.yaml` and `assumptions/scenarios.yaml`, applies overrides and draws values from ranges |
| [Evidence classes](evidence_class.md) | `src/visionhousing/ledger/evidence_class.py`, `assumptions/evidence_classes.yaml` | What each ledger entry and reform result rests on in a state (local evidence, official law, transferred data, judgement, not measured, set by the Challenge), and whether a headline range is back-tested or a simulation range |

## Pro forma

| Note | Code | What it covers |
|---|---|---|
| [Pro formas](proforma.md) | `src/visionhousing/proforma/` | Simple project budgets: the ADU break-even rent and the residual land value of small and mid-rise buildings |

## Scenarios

| Note | Code | What it covers |
|---|---|---|
| [ADU scenario](scenario_adu.md) | `src/visionhousing/scenarios/adu.py` | The ADU funnel from eligible lots to net added homes, with the Pennsylvania bills |
| [Missing-middle scenario](scenario_missing_middle.md) | `src/visionhousing/scenarios/missing_middle.py` | The 2 to 6 home funnel from eligible lots to net added homes |
| [Fee reform](scenario_fees.md) | `src/visionhousing/scenarios/fees.py` | The 50% fee cut and the shared cost-saving math |
| [Documented local fee schedules](fee_schedules.md) | `src/visionhousing/features/fee_schedules.py`, `assumptions/fee_schedules.yaml` | Prices five standard prototypes from Philadelphia's and Pittsburgh's own fee schedules; feeds the variant `fees_documented_local` |
| [Parking reform](scenario_parking.md) | `src/visionhousing/scenarios/parking.py` | Removing parking minimums: the cost saving and the site yield |
| [Transit-oriented density](scenario_tod.md) | `src/visionhousing/scenarios/tod.py` | More height near major stops: the funnel from land near transit to added homes, with the walkshed variants |
| [Extra scenarios](scenario_extra.md) | `src/visionhousing/scenarios/{tod_infrastructure,commercial_land,starter_lots,fee_affordability,extra_common}.py`, `src/visionhousing/engine/extra_adapters.py` | Transit zoning with funded infrastructure, housing on commercial land and adaptive reuse, starter-home lots, fee deferral or waiver with affordability terms |

## Engine

| Note | Code | What it covers |
|---|---|---|
| [Baseline](baseline.md) | `src/visionhousing/baseline/` | Likely permits with no reform, chosen and checked by backtest |
| [Engine](engine.md) | `src/visionhousing/engine/` | The single `run()` call: baseline, each reform, the package, Monte Carlo draws and roll-up, the paired readouts and costs, and the outcome contract (years, gross and net, as-of date) |
| [State rights in the no-reform case: engine](engine_state_rights.md) | `src/visionhousing/engine/state_rights.py` | Turns state rights into a per-tract ADU already-legal share and a county parking factor, so the benchmarks count only what goes beyond state law |
| [Place-by-place state rights: engine](engine_place_rights.md) | `src/visionhousing/engine/place_rights.py` | Turns Oregon's, Washington's and Maine's state rights into the ADU, missing-middle, parking and TOD benchmark inputs, so each benchmark counts only what goes beyond state law |
| [Uncertainty structure](correlated.md) | `src/visionhousing/engine/correlated.py`, `assumptions/uncertainty_structure.yaml`, `visionhousing uncertainty-structure` | Per-draw conservation (state = counties, five years = the years) and named sensitivities beside the benchmark: macro shock + regional residuals, and correlated high cost + tight credit + slow review |
| [Stress tests](stress_tests.md) | `tests/test_stress_conservation.py`, `test_stress_monotone.py`, `test_stress_extremes.py`, `test_stress_saved_outputs.py`, `scripts/stress_sweep.py` | Every mix of the five benchmark reforms adds up in every draw; one input moved alone moves its reform the documented way in every draw; zero cases, range ends and a state with no major stop; the saved export's headlines, fingerprints and stamps agree |
| [Result records](records.md) | `src/visionhousing/engine/records.py` | The format every result takes, with its formula, sources and assumption ids |
| [Comparisons](comparisons.md) | `src/visionhousing/engine/comparisons/`, `assumptions/comparisons.yaml`, `assumptions/data_tiers.yaml`, `visionhousing comparisons`, `visionhousing run --data-tier` | Package vs reforms alone (last-in effects, ordered allocation, mechanisms, waterfall), policy dials with target seeker and ADU adoption threshold, take-up × cost matrix, data ablation by tier, ranking stability |
| [Project choice and shared market](market.md) | `src/visionhousing/engine/market.py`, `assumptions/market.yaml` | The package option `market`: each shared lot used once for its best use (ADU, 2-6 unit building, conventional house, retain), and a soft cap on homes per county group and year; local gain, statewide net, net stock, stock losses, fee effects, substitution and shifted years kept apart |
| [Sensitivity](sensitivity.md) | `src/visionhousing/sensitivity/` | Which assumptions move each answer most, by tornado and by rank correlation, what would narrow the range (variance shares), and the likely range with one top input fixed (switch runs, `visionhousing switch-ranges`) |
| [Explanations](explain.md) | `src/visionhousing/explain/`, `assumptions/limits.yaml` | The one sentence and three numbers, verdict words, funnels, drivers, the waterfall, limits, "explain this number" and the slide spec, every number cited |
| [Evidence grades and number trace](grades.md) | `src/visionhousing/grades/`, `assumptions/grades.yaml`, `src/visionhousing/api/grades.py` | A to D grades for every headline number by a published rule, the step-by-step trace of a number with its check, and each reform's top three drivers at low / central / high |
| [Report writer](report.md) | `src/visionhousing/report/`, `visionhousing report` | The brief as Markdown and print-ready HTML, CSV tables and JSON, stamped with the three hashes |
| [Practical capacity screen](capacity.md) | `src/visionhousing/engine/capacity.py`, `assumptions/capacity.yaml` | The run option `capacity_screen` and the `*_capacity_screen` variants: each reform's homes x a per-tract multiplier for public sewer service, FEMA flood zone and steep slope (wildfire listed, not measured); change against not screened, the binding screen, county records and the coverage of every screen |
| [Place profiles](profile.md) | `src/visionhousing/profile/`, `visionhousing profile` | Plain, sourced facts about one county or tract (people, homes, permits, transit, data quality) for market research |
| [State context layer](context.md) | `src/visionhousing/context/`, `src/visionhousing/api/context.py`, `assumptions/context/`, `scripts/make_context_fixture.py`, `visionhousing context` | Background facts beside the estimate, never in it: the indicator registry, the sidecar `data/context/<ST>/`, records, the import wall, banned words, patterns, the Place panel's views (`context/panel.py`: the sun view, the sun geometry table, the top five moves) and the static-site files |
| [Migration context](context_migration.md) | `src/visionhousing/context/indicators/migration.py`, the `mig_` entries in `assumptions/context/indicators.yaml` | Census components of change (births, deaths, net domestic and international migration per 1,000) and IRS tax-filer moves between counties, with withheld cells kept visible; context, never in the estimate |
| [Jobs at large firms](context_employers.md) | `src/visionhousing/context/indicators/employers.py`, the `emp_` entries in `assumptions/context/indicators.yaml` | Census Business Dynamics Statistics for firms with 500 or more employees (jobs, share of county jobs, jobs created and destroyed by year and over five years, openings and closings) and County Business Patterns counts of establishments with 250, 500 and 1,000 or more employees and their change since 2018, with withheld cells kept visible; context, never in the estimate |
| [Home-purchase and home-improvement loans](context_hmda.md) | `src/visionhousing/context/indicators/hmda.py`, the `hmda_` entries in `assumptions/context/indicators.yaml` | HMDA public loan records counted by county and tract: shares of home-purchase loans for investment properties, second homes and borrowers who are not people (financed purchases only, a floor), home-improvement loans per 1,000 owner homes and their denial rate; context, never in the estimate |
| [County screen](context_screen.md) | `src/visionhousing/context/indicators/screen.py`, the `scr_` entries in `assumptions/context/indicators.yaml`, `assumptions/context/screen.yaml` | Home value to family income, rent to income, gross rent yield (a stand-in) with a Fair Market Rent cross-check, net migration, and a growth rank within the state built from three standardised parts (population, paid jobs, permits per 1,000 homes), always shown with its parts, its rank band and a weight-sensitivity report; reference lines where n/a never counts as yes; context, never in the estimate |
| [Sun geometry](sun.md) | `src/visionhousing/context/sun_geometry.py`, `assumptions/context/sun.yaml`, `visionhousing context-sun-geometry` | Sun height and shadow length on four days at the latitudes where a state's residents live, from NOAA's solar equations; shown as a table in the Place panel's Sun and shade tab ([views](sun.md#where-it-is-shown-views)); context, never in the estimate |
| [Sunny yards](sun.md#sunny-yards-sampled) | `src/visionhousing/context/sun_yard.py`, `sun_sources.py`, `indicators/sun.py`, `visionhousing context-sun-yard` | Share of single-family lots whose yard gets two hours of direct sun (six in June), measured in sampled 1 m tiles and modelled for tracts, counties and states, with ranges; shown in the Sun and shade tab and as the Place map's Sunny yard layer ([web](web.md#sunny-yard-jsuicontext-layerjs)); context, never in the estimate |
| [National county model](context_county_model.md) | `src/visionhousing/context/county_model/`, `assumptions/context/county_model.yaml`, `assumptions/context/county_model_prereg.yaml`, `visionhousing context county-model` | A second opinion on the baseline for every county: homes authorized per 1,000 residents over the baseline's own window from four models (Poisson with a ridge penalty, boosted shallow trees, the shipped rule, the national average), tested out of time and with Census divisions and named regions held out, likely ranges from out-of-fold errors, growth types (K-means), importance and partial dependence, and a pre-registered words rule; context, never in the estimate |

## Web

| Note | Code | What it covers |
|---|---|---|
| [Local server and JSON interface](api.md) | `src/visionhousing/api/`, `src/visionhousing/paths.py` | Serves the screens and the `/api/v1` endpoints; copies engine numbers and adds no arithmetic |
| [Ask assistant](ask.md) | `src/visionhousing/ask/`, `src/visionhousing/api/ask.py`, `assumptions/ask/` | The optional chat of the live app (off without a model key): the server-side model-and-tools loop, the model client, limits, the tools that copy the engine's records, the document search, the question set and the strict scorer; never in the estimate |
| [Assistant setting](assistant_setting.md) | `src/visionhousing/ask/switch.py`, `assumptions/static_site.yaml` (`assistant`), `web/vite.config.js` | One switch, on or off: off serves and builds the product with no model-backed part (no assistant address; the Ask box only says the assistant is not available) |
| [Browser interface](web.md) | `web/`, `src/visionhousing/export_static.py`, `src/visionhousing/compact_profiles.py`, `vercel.json` | The screens, the slides view, the Vite build, and the no-server static site |

## Method notes

| Note | What it covers |
|---|---|
| [ADU method](../methods/adu.md) | How added ADUs are estimated, the numbers used and their sources |
| [Missing-middle method](../methods/missing_middle.md) | How added 2 to 6 home buildings are estimated |
| [Outcome contract](../methods/outcome.md) | What every headline counts (permits authorized, 2027-2031), years, gross and net, as-of date and vintages, the bias-correction rule |
| [Fee method](../methods/fees.md) | Why a fee cut works through cost, and how much of the saving reaches builders |
| [Parking method](../methods/parking.md) | What developers still build, and how the saving and site yield are counted |
| [TOD method](../methods/tod.md) | Which stops count as major, how far people walk, and how added mid-rise homes are estimated |
| [Extra scenarios method](../methods/extra_scenarios.md) | The four scenarios beyond the benchmarks: formulas, in-service dates, conversions outside the permit measure, appraisal flag, fiscal and cash timing, limits |
| [Evidence library](../methods/evidence.md) | Real reforms and what was permitted before and after, used to set and check ranges |
| [Evidence register](../methods/evidence_register.md) | Facts read in their original source and checked twice, independently: claim, document, section, exact quote, address, date read and legal status, by instrument; what is not yet confirmed or could not be read ([CSV](../evidence/register.csv)) |
| [Take-up fitted to real places](../methods/takeup_fit.md) | Team-judgement take-up beside what real places did: California's ADU permits (an upper reference) and six cities that allowed 2 to 4 homes (evidence only) |
| [Context method](../methods/context.md) | How a background fact is made and read: formulas, gaps, withheld small counts, pooled years, labels, ranks, and descriptive patterns |
| [The Ask assistant](../methods/ask_assistant.md) | The optional chat: how it answers, how it was "trained" (tools, instructions, checked data, a question set and a strict scorer; no model weights), its rules, what is sent to the model provider, limits, and its score |
| [Score a bill](../methods/bill_score.md) | The live app's optional "Score a bill": an AI proposes which engine levers a bill's provisions match, a script checks every quote word for word against the bill, the reader confirms, the engine runs the scenario; official sites only; what it cannot tell |
| [AI draft of the brief](../methods/ai_brief.md) | The live app's optional AI draft of the hearing brief and story, shown beside the fixed-rule brief; a script removes any sentence with a number the engine did not write |

## Code without its own note yet

Every package has a note. Two smaller points:

- `src/visionhousing/engine/variants.py` and `readouts.py` are covered inside the [Engine](engine.md) note, `src/visionhousing/law/timeline.py` inside the [Law](law.md) note;
- `src/visionhousing/validate/` is an empty package.
