# Architecture

A map of the code for developers and coding agents: where things live, how data moves, which rules never bend, and how to extend the tool.

VisionHousing estimates how state housing reforms change **housing units authorized by building permits in 2027-2031**, compared with a no-change baseline. Every result is a likely range from Monte Carlo draws, and every number carries its formula, sources and assumption ids. The Python engine lives in `src/visionhousing/`. The assumptions live in `assumptions/`. Each state's data is fetched by script and built into a small *state pack*. A FastAPI JSON interface serves the engine's numbers. The browser interface (`web/`) reads them live, or from saved JSON files on a static host.

Terms used below:

- **State pack**: one folder per state, `data/packs/<ST>/`, with gzipped CSV tables, map shapes, a data dictionary and a manifest of checksums. Under 12 MB.
- **Assumption Ledger**: `assumptions/parameters.yaml`, every number the model needs but cannot read from data, each with a range, a source or rationale, and an id such as `adu.loan_share`.
- **Draw**: one run of the model with one plausible value of every uncertain input. A run has 2,000 draws by default (seed 0).
- **P10 / P50 / P90**: the 10th, 50th and 90th percentiles of the draws (P10 to P90 is the range; P50 is the middle value).
- **Record**: the form every number takes (see [records.md](modules/records.md)).
- **Testland** (`TL`) and the **demo state** (`DM`): small synthetic states committed under `tests/fixtures/`, so tests and the interface run offline.

## Folders

| Folder | What it holds | Start with |
|---|---|---|
| `src/visionhousing/` | The Python package: data fetch and pack build, features, ledger, reforms, baseline, engine, explanations, API, static export | The package map below |
| `assumptions/` | The ledger (`parameters.yaml`), the reforms (`scenarios.yaml`) and their named variants (`variants.yaml`), settings files (rules and words, no estimates), `calibration/` (tables written by validation commands), `evidence/` (reform studies and cross-state records), `law/` (laws and zoning readings) | [ledger.md](modules/ledger.md) |
| `data/` | Not in git. `raw/` (downloads), `cache/` (disk caches), `packs/<ST>/` (built packs), `manifest.json` (every download with its checksum) | [pack.md](modules/pack.md), [data_fetch.md](modules/data_fetch.md) |
| `tests/` | The pytest suite, offline. `fixtures/` (Testland, demo state, small samples), `e2e/` (browser checks with Playwright). Tests marked `realdata` read live files, built state packs or saved local copies and are excluded from `make test`. Browser checks marked `perf_budget` (timing and layout-shift limits) are left out of CI: run them before each release, on a laptop, under the heavy lock (`make test-browser` runs them) | [testland.md](modules/testland.md) |
| `web/` | The browser interface (Preact, htm, signals, MapLibre GL; built with Vite). `js/screens/`, `js/ui/`, `js/lib/api.js` (live or static data), `css/`. `public/data/` holds the saved static-site data and is in git | [web.md](modules/web.md) |
| `docs/` | User guide, model overview, technical appendix, reform comparison, `methods/` (one note per reform method), `modules/` (one note per module), glossary | [modules/README.md](modules/README.md) |
| `scripts/` | Repository tools: Testland and demo-state generators, generated document tables, licence audit, secret scan, SBOM, clean-clone check, slide-deck builder, the restatement run and its old -> new table (`restatement.py`, causes in `assumptions/restatement_causes.yaml`) | |
| `deck/`, `sbom/`, `.github/` | The slide deck built from saved results; the software bill of materials; CI, CodeQL and Dependabot settings | |

Top-level files: `Makefile` (every command), `pyproject.toml` and `uv.lock` (Python dependencies), `DATA_PROVENANCE.md` and `DISCLOSURES.md` (tables generated from the source registry and lockfiles), `vercel.json` (static host settings), `LICENSE` (Apache-2.0).

## Data flow

Code paths such as `engine/core.py` or `data/pack.py` are inside `src/visionhousing/`; `data/raw/` and `data/packs/` are the repository's data folder.

```
 Publishers (Census Bureau, HUD, FHFA, state and city portals, transit feeds)
   |  visionhousing fetch --state ST
   |  data/http.py (standard library, retries, checksums), data/registry.py + data/sources.yaml,
   |  data/sources/<source>.py (one reader per source; tidy tables by header name)
   v
 data/raw/ + data/manifest.json                     cached downloads, never in git
   |  visionhousing build --state ST
   |  features/*.py (pure functions: tract and county measures), data/pack.py,
   |  then the add-on steps (data/pack.py RETROFITS: districts, affordability, water and sewer,
   |  hazards, transit walksheds, Massachusetts 3A, tract crosswalks, law versions, zoning districts)
   v
 data/packs/ST/                                     tables, boundaries/, data_dictionary.json,
   |                                                pack_manifest.json (tests/fixtures/testland for TL)
   |  engine/context.py load_context(ST)
   |  + assumptions/ (ledger, scenarios, variants, calibration tables, law hooks)
   v
 StateContext (read-only; carries the data and calibration fingerprints)
   |  engine/core.py run(state, reforms, overrides, seed)
   |    baseline/        backtested projection of permits with no reform
   |    engine/registry.py + adapters.py -> scenarios/<reform>.py (+ proforma/)
   |    ledger/sampling.py: one seeded random stream per ledger id (paired draws)
   |    per draw: tracts -> counties -> state, years -> five-year total, the package
   |    engine/outcome.py: the outcome contract (window, years, gross and net, as-of date)
   v
 Result: records (engine/records.py) + draws + three hashes (code, data, assumptions)
   |
   +--> explain/, sensitivity/, grades/, districts/, engine/comparisons/   read a finished Result
   +--> report/                       brief as Markdown, HTML, CSV, JSON
   +--> api/ (FastAPI, /api/v1)       copies engine numbers; adds no arithmetic
   |       +--> web/ live mode        make app (http://localhost:8000), make dev
   +--> export_static.py              calls the app in memory, saves each reply
           +--> web/public/data/ST/*.json --> web/ static build (make web-static; static host)
                   +--> scripts/gen_docs_tables.py: result tables in the documents

 Place profiles (profile/) read the pack directly (no engine run) and reach the same API and export.
```

## Package map

Package paths are inside `src/visionhousing/`. Each row links to the module note that explains the code in plain words. The full list, with file names, is in [modules/README.md](modules/README.md).

| Package | Role | Notes |
|---|---|---|
| `data/` | Source registry, network layer and its manners (pause per host, hosts never asked), manifest, pack build, report card, local refinement data | [data_fetch](modules/data_fetch.md), [host_policy](modules/host_policy.md), [pack](modules/pack.md), [report_card](modules/report_card.md), [local_data](modules/local_data.md) |
| `data/sources/` | One reader per published source | [bps](modules/bps.md), [acs](modules/acs.md), [blocks](modules/blocks.md), [boundaries](modules/boundaries.md), [transit](modules/transit.md), [prices](modules/prices.md), [place](modules/place.md), [safety](modules/safety.md), [permit_timing](modules/permit_timing.md), [ma_intake](modules/ma_intake.md), [ma_capacity](modules/ma_capacity.md) |
| `features/` | Pure functions from tidy tables to tract and county measures | [brackets](modules/brackets.md), [transit_walk](modules/transit_walk.md), [typology](modules/typology.md), [fee_schedules](modules/fee_schedules.md), [affordability](modules/affordability.md), [infrastructure](modules/infrastructure.md), [hazards](modules/hazards.md) |
| `law/` | State law, county and municipal zoning rules, the in-force test, state rights in the no-reform case, the zoning-district pilot | [law](modules/law.md), [law_state_rights](modules/law_state_rights.md), [zone_rules](modules/zone_rules.md) |
| `ledger/` | Loads, checks and samples the Assumption Ledger and the scenarios | [ledger](modules/ledger.md) |
| `proforma/` | Project budgets: ADU break-even rent, residual land value | [proforma](modules/proforma.md) |
| `scenarios/` | One module per reform: which sites open up, how costs change | [ADU](modules/scenario_adu.md), [missing middle](modules/scenario_missing_middle.md), [TOD](modules/scenario_tod.md), [parking](modules/scenario_parking.md), [fees](modules/scenario_fees.md), [extra scenarios](modules/scenario_extra.md) |
| `baseline/` | The no-reform projection, its rule contest and backtests | [baseline](modules/baseline.md) |
| `engine/` | `run()`, the state context, reform registry and adapters, state rights in the baseline, variants, packages, outcome contract, readouts, hashes, options | [engine](modules/engine.md), [engine_state_rights](modules/engine_state_rights.md), [records](modules/records.md), [correlated](modules/correlated.md), [market](modules/market.md), [capacity](modules/capacity.md) |
| `engine/comparisons/` | Interactions, policy dials, take-up x cost matrix, data ablation, ranking stability | [comparisons](modules/comparisons.md) |
| `sensitivity/` | Tornado, rank correlation, variance shares, ranges with one input fixed | [sensitivity](modules/sensitivity.md) |
| `explain/` | Sentences, verdicts, funnels, limits and slide spec, every number cited | [explain](modules/explain.md) |
| `grades/` | A to D evidence grades and the step-by-step number trace | [grades](modules/grades.md) |
| `report/` | The brief and the hearing brief as files | [report](modules/report.md) |
| `profile/` | Place profiles for a county or tract | [profile](modules/profile.md) |
| `districts/` | Results by state legislative district | [districts](modules/districts.md) |
| `validation/` | Studies that test the method: donor pool, California stages, validation cards, nested selection, plausibility, take-up fitted to real places, pre-registration | [validation_takeup](modules/validation_takeup.md), [validation_donor_pool](modules/validation_donor_pool.md), [validation_california](modules/validation_california.md), [validation_cards](modules/validation_cards.md), [validation_nested_selection](modules/validation_nested_selection.md), [validation_plausibility](modules/validation_plausibility.md) |
| `evidence/` | Retrospective reform panel and cross-state comparison records | [evidence_retro](modules/evidence_retro.md), [evidence_states](modules/evidence_states.md) |
| `intake/` | Per-input intake manifest, value states, readiness check, "reproduce this number" | [intake](modules/intake.md) |
| `api/` | FastAPI app, run queue and caches, card and view builders | [api](modules/api.md) |
| `context/` | Background facts beside the estimate (migration with the top five moves, large employers, investor-financed purchases, county screen, Patterns, sun-and-shade pilot with its sun geometry table and the Place map's Sunny yard layer); never on the State, Reform or Compare screens, never read by the engine | [context](modules/context.md), [context_migration](modules/context_migration.md), [context_employers](modules/context_employers.md), [context_hmda](modules/context_hmda.md), [context_screen](modules/context_screen.md), [sun](modules/sun.md) |
| `ask/` | The optional Ask assistant (live app only, off without a model key): a server-side loop in which an Anthropic Claude model answers questions only through fixed tools that read the app's own addresses and copy the engine's records; the document search; the question set and its strict scorer. Never read by the engine, outside every fingerprint | [ask](modules/ask.md), [method](methods/ask_assistant.md) |
| `export_static.py`, `compact_profiles.py` | The no-server copy of the results | [web](modules/web.md) |
| `cli.py`, `paths.py` | The `visionhousing` command line; safe paths from outside input | [api](modules/api.md), [engine](modules/engine.md) |
| Synthetic states | Testland and the demo state | [testland](modules/testland.md), [demo_state](modules/demo_state.md) |

Methods, one note per reform and topic: [docs/methods/](methods/) ([outcome contract](methods/outcome.md), [ADU](methods/adu.md), [missing middle](methods/missing_middle.md), [TOD](methods/tod.md), [parking](methods/parking.md), [fees](methods/fees.md), [comparisons](methods/comparisons.md), [evidence](methods/evidence.md), [ADU levers](methods/adu_levers.md), [capacity](methods/capacity.md), [context](methods/context.md), [county model](methods/county_model.md), [take-up fitted to real places](methods/takeup_fit.md), [extra scenarios](methods/extra_scenarios.md), [market](methods/market.md), [the Ask assistant](methods/ask_assistant.md)).

## Key invariants

These hold everywhere. Tests check most of them.

1. **Every number is a record.** A record holds a value or a P10 / P50 / P90 range, its unit, the formula written by the arithmetic that made it, its inputs, its ledger ids, its source ids and its data tier (the lowest tier of its inputs). The interface, the exports and the documents copy records; they never compute or type a number. Document tables between `<!-- generated: NAME -->` markers are written by `scripts/gen_docs_tables.py` (`make docs` fails when one is stale). Tests: `tests/test_records.py`, `tests/test_api_consistency.py`, `tests/test_explain.py`.
2. **Ranges, not points.** Results are P10 / P50 / P90 over the draws. The same seed, draws and three hashes give the same numbers, bit for bit.
3. **The percentile rule.** Percentiles are never added, subtracted or divided. Totals, differences, shares and ratios are worked out inside each draw, then summarised. In every draw the state equals the sum of its counties, and the five-year total equals the sum of its years (`tests/test_uncertainty_structure.py`, `tests/test_engine_invariants.py`).
4. **Paired draws.** Each ledger entry has its own seeded random stream, keyed by its id. The baseline, every reform, every variant and every comparison in a run see the same values draw by draw, so a difference is taken per draw ("with minus without, in the same simulated future").
5. **Benchmarks are frozen.** The five benchmark presets in `assumptions/scenarios.yaml` follow their fixed definitions exactly. A refinement or an alternative reading becomes a **named variant** (`assumptions/variants.yaml`) shown beside the benchmark, never a change to it (`tests/test_benchmark_variants.py`).
6. **Assumptions apart from mechanics.** Every parameter is a ledger entry, never a constant in code. Settings files in `assumptions/` hold rules and words only. The ledger a reform sees is built in one order: base ledger with the state's calibration, the scenario's overrides, the variant's swaps, the user's overrides, package changes.
7. **One outcome.** Every headline is additional units authorized by building permits, 2027-2031, as of the date in `assumptions/outcome.yaml`, counted as the Census permit survey counts them: one scope for the baseline and every headline (`headline_scope` in `assumptions/outcome.yaml`). Each reform also carries gross and net records, yearly splits and five accounting record types ([outcome contract](methods/outcome.md)).
8. **Fixed study rules are fingerprinted.** A study that fixes its rules in advance scores only if the SHA-256 of its rule block matches `assumptions/preregistration.yaml`.
9. **Reform modules read no law tables.** `scenarios/` never imports `visionhousing.law`; the engine (`engine/context.py`, `engine/law_floor.py`, `engine/zone_scope.py`, `engine/place_scope.py`, `engine/adapters.py`) reads laws and zoning and passes plain values in (`tests/test_law_tables.py`).
10. **Data by script only.** Every dataset is fetched from its publisher by the registry and reader code, except the three documented inputs in the Overview, section 3 (four Massachusetts files the state serves only to a browser, the law readings a person read and cited, and the ADU fit table); none is stored in git. Hosts that refuse scripted reading are not read (commercial municipal-code hosts are refused by the ordinance reader, `assumptions/law/parser.yaml`).
11. **No AI in the estimate.** Every number, explanation and fixed-rule answer is made by deterministic code. The only model calls are the optional Ask assistant, "Score a bill" and the AI draft of the brief (`ask/`, `ask/bill/`, `ask/brief/`, off without `ANTHROPIC_API_KEY`, never on the static site). The assistant reads the engine through tools that copy records and feeds nothing back; "Score a bill" only proposes levers with quotes, which a script checks word for word and the reader confirms before the engine runs them as an ordinary scenario; the AI draft of the brief is shown beside the fixed-rule brief, and a script removes any sentence with a number the engine did not write. No engine, scenario, baseline, sensitivity or ledger module imports it (`tests/test_hashes.py`), and it is outside every fingerprint.
12. **Outside input never builds a raw path.** State codes and file names from requests pass through `visionhousing.paths` (`tests/test_engine_paths.py`).
13. **Context never feeds the model.** Background facts live in `visionhousing/context/` and `data/context/<ST>/`. No engine, scenario, baseline, sensitivity or ledger module imports them (import-wall test in `tests/test_context_contract.py`). Every indicator carries `feeds_model: false`, and they are outside every fingerprint.
14. **Not measured is never zero.** A value that could not be measured has its own state and shows no number. It is left out of rankings and shares.
15. **One way to write a number.** Every record is written by `explain/numbers.py` at one setting, `DISPLAY_SIG` (three significant figures; homes whole), on every screen, slide, brief and answer, so the same record prints the same text everywhere (`tests/test_display_rule.py`). Rounding is for display only: verdicts, classes and rankings use the unrounded values. Shares of draws keep their own rule (whole percents with their Monte Carlo standard error).

## Fingerprints and caches

Every run carries three SHA-256 hashes (`engine/hashes.py`):

| Hash | Covers | Changes when |
|---|---|---|
| code | Every `.py` file of the package except the state context layer (`visionhousing/context/`; background facts, not the engine's `StateContext`) and the Ask assistant (`visionhousing/ask/`) | Any other Python edit in `src/visionhousing/` |
| data | The pack files the run reads (Testland for `TL`) | A pack rebuild or add-on step |
| assumptions | The ledger after overrides, plus every assumption file that can change a number (the `engine` class of the one list in `engine/hashes.py`) | An edit to one of those files; never a words-only file or a file under `assumptions/context/` or `assumptions/ask/` |

Caches are keyed on them, so a stale result is never served:

- the engine's in-memory result cache (`engine/core.py`) and the API's reply and result caches (`api/runner.py`);
- the comparisons disk cache, `data/cache/comparisons/<ST>/<fingerprint>/<part>.json.gz` (`api/comparison_cache.py`). Its key also stamps the bytes of the same `engine`-class assumption files (a part that stores text written from words-only files adds that class). Switch ranges, the Alternatives table, the ADU budget grid and the law-change read-next bounds use the same cache;
- tract profiles, `data/cache/tract-profiles/` (pack, code and assumption files in the key).

A run id reads `ST/<run key>/<code>.<data>.<assumptions>/seed-<n>/draws-<n>`, with the first 12 characters of each hash (`api/answers.py`, `run_id`).

## How to add a state

1. Check the machine: `uv run visionhousing doctor`.
2. Fetch and build: `make data STATE=XX`. National (tier 0) sources cover every state, so the method runs anywhere a pack can be built. The build prints a size report; the pack must stay under 12 MB.
3. Check the inputs: `uv run visionhousing state-readiness --state XX`, `uv run visionhousing state-intake --state XX` and the data report card (`GET /api/v1/report-card?state=XX`). Missing inputs fall back to national defaults, and ranges measured in another state are widened (`assumptions/transfer.yaml`).
4. Add what the state has, if anything: its law records (`assumptions/law/states/<st>.yaml`, `assumptions/law/timeline.yaml`), an already-legal table (`assumptions/calibration/already_legal_<st>.yaml`), state rights that hold with or without a reform (a `<st>_application` block in `assumptions/law/statutory_rights.yaml`; [law_state_rights](modules/law_state_rights.md)), cross-state evidence (`assumptions/evidence/states/<st>.yaml`), transit feeds outside the catalog (`assumptions/transit_feeds.yaml`). A state where no reform law is found and no local rule is read runs on the national default ranges; say so in its notes. Before any fetch, read each new host's robots file; a host that disallows the build's paths goes in `assumptions/host_policy.yaml` and is never asked ([host_policy](modules/host_policy.md)).
5. Run it: `uv run visionhousing run --state XX`. Optional checks: `validate-state-holdouts`, `baseline-card` (its states are listed in `baseline/card.py`).
6. Publish it on the static site: warm the caches (below), `make export-static STATE=XX`, then `uv run python scripts/gen_docs_tables.py` and `make docs`. The size budget covers the whole `web/public/data/` folder, every state together; a new state can get its own budget (`--state-budget-mb`) and be saved in county form (`--tracts no`), so the states already there lose nothing ([web](modules/web.md), "Size budget").

## How to add a data source

1. Check the host's `robots.txt` and terms of use before the first download. Do not read a host that forbids automated use. For a transit schedule feed, a `robots.txt` that cannot be read (for example HTTP 403) or that redirects counts as forbidding; a host with no robots file (HTTP 404) does not (`assumptions/transit_feeds.yaml`).
2. Add one entry to `src/visionhousing/data/sources.yaml` (publisher, address, edition, licence, geography, tier, access method, cleaning steps). `load_registry()` checks it on load.
3. Write the reader, `src/visionhousing/data/sources/<name>.py`: download through `data/http.py`, read the published file by its header names, return a tidy table.
4. Turn it into measures with a pure function in `features/`.
5. Add the table to the pack in `src/visionhousing/data/pack.py`: its data-dictionary entry (unit, description, source ids, tier), and either the main build or an add-on step in `RETROFITS` with its own command in `cli.py`.
6. If the engine reads it, read it in `engine/context.py` so it enters the data hash, cite its source ids in the records, and list it in the report card (`src/visionhousing/data/report_card.py`) and, if it has a fallback, in `assumptions/data_tiers.yaml`.
7. Test it offline with a small fixture under `tests/fixtures/`; mark checks against the live file `@pytest.mark.realdata`.
8. Write the module note, add its row to [modules/README.md](modules/README.md), and run `uv run python scripts/gen_docs_tables.py` so `DATA_PROVENANCE.md` and `DISCLOSURES.md` list the source and its licence.

## How to add a reform variant

1. Put every new number in `assumptions/parameters.yaml` as its own ledger entry, with its range, kind, source or rationale and status.
2. Add the variant to `assumptions/variants.yaml`: `reform`, `title`, `question`, `overrides` (target ledger id -> source ledger id) and `options`.
3. If it needs a new engine option, add it to the reform's adapter (`engine/adapters.py`) and to the scenario function as a keyword whose default keeps the benchmark path unchanged. Code that reads law or zoning tables goes in `engine/`, not `scenarios/`.
4. Add its row to `assumptions/alternatives.yaml` (every named variant needs one) and, for the lever card, to `assumptions/cards.yaml`.
5. Test that it is paired with the benchmark draw by draw and that the benchmark headline is unchanged.
6. List it in the variant table of [engine.md](modules/engine.md) and in the reform's method note.

Editing `parameters.yaml` or `variants.yaml` changes the assumptions hash, so every run id and every cached result changes; warm the caches again before an export.

## How to add a UI card

1. **Payload on the server.** Build it in `src/visionhousing/api/<card>.py` from engine records. Numbers and their text come from the server; the browser adds no arithmetic. Words and choices go in `assumptions/<card>.yaml`. Register the route in `api/app.py` with the module's `register(app, ...)`. Keep a slow payload in the comparisons disk cache.
2. **Static copy.** In `export_static.py`, save the payload as `ST/<file>.json`, set a flag in the state's `index.json`, and decide where it sits in the size-budget order (what is dropped first when the folder is over the limit).
3. **Component.** Write `web/js/ui/<card>.js` (Preact with htm) and `web/css/<card>.css`. Read the live address through `web/js/lib/api.js`; when `IS_STATIC`, read the saved file if the index flag is set, else show the "needs the local app" note. Mount it in a screen under `web/js/screens/`.
4. **Tests.** An API test in `tests/`, a browser check in `tests/e2e/`, and a check that the static file equals the live reply.
5. **Docs.** The endpoint in [api.md](modules/api.md), the component in [web.md](modules/web.md).

## Commands

| Command | What it does |
|---|---|
| `make setup` | Install Python dependencies (uv), the test browser and the web build tools |
| `make data STATE=PA` | Fetch the sources and build the state pack |
| `make test` / `make test-unit` / `make test-browser` | The offline suite / without browser checks / browser checks only |
| `make verify` | Lint, tests, licence audit, secret scan, generated-docs check, SBOM check |
| `make app` / `make dev` | Serve the tool at http://localhost:8000 / live-reload interface on :5173 |
| `make warm STATE=PA` | Work out the live app's slower cards in advance (comparisons, switch ranges, alternatives, budget grid) |
| `make context STATE=PA` | Fetch and build the background facts in `data/context/PA/` (never read by the engine) |
| `make context-sun STATE=PA` | Measure the sunny-yard sample tile by tile (hours; resumes where it stopped) and rebuild the background facts |
| `uv run visionhousing comparisons --warm --state PA` | Compute every comparisons part into the disk cache |
| `uv run visionhousing switch-ranges --state PA`, `uv run visionhousing adu-budget-grid --state PA`, `uv run python -m visionhousing.api.alternatives --state PA` | Warm the other cached payloads the static export reads |
| `make export-static STATE=PA` | Save the state's default results to `web/public/data/` |
| `make web-static` / `make site` | Build / preview the no-server site |
| `make ask-eval` | Ask the Ask assistant's question set with a scripted model (no key, no network) and score it; the live run and rescoring are in the [method page](methods/ask_assistant.md#the-question-set-and-its-score) |
| `make docs` | Fail if a generated document table is stale |
| `uv run python scripts/page_check.py` | Print the Overview and the Policy Scenario Comparison to PDF (headless Chromium, US Letter) and fail if either is over its page limit |
| `uv run visionhousing --help` | Every other command (validation studies, add-on pack steps, profiles, reports) |
