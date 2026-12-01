# State context layer

Code: `src/visionhousing/context/` (`schema.py`, `records.py`, `store.py`,
`build.py`, `indicators/`, `wording.py`, `patterns.py`, `panel.py`, `static.py`,
`routes.py`, `commands.py`) and `src/visionhousing/api/context.py` (one
`register` call). Settings: `assumptions/context/` (`settings.yaml`,
`indicators.yaml`, `patterns.yaml`, `panel.yaml`, and `preregistration.yaml`
once pairs are declared). Built files: `data/context/<ST>/` and `data/context/US/` (not in
git). Example: `tests/fixtures/context/` (made by
`scripts/make_context_fixture.py`). Command: `visionhousing context build |
show | static | declare`. Tests: `tests/test_context_contract.py`.

Method: [context method](../methods/context.md).

## What it is

Background facts about a state and its counties, one click behind the
decision: who moves in and out, jobs at large firms, home-purchase loans for
investment properties and second homes, prices, rents and growth, sun and
shade. Every value is a record with its formula, sources, licence, period and
value state, and every reply carries the badge **"Context — not used in the
estimate"**.

The words "state context layer" mean this package. The engine's
`StateContext` (`engine/context.py`) is a different thing, "the run context":
the data and assumptions one run reads.

## The wall

The layer describes places. It never reaches an estimate:

- No module in `engine/`, `scenarios/`, `baseline/`, `sensitivity/`,
  `ledger/`, `proforma/`, `validation/`, `law/`, `features/` or `data/`
  imports it. The test reads each file's syntax tree (a text search would
  confuse it with `engine.context`), resolves relative imports, and fails on
  any import of `visionhousing.context` or `visionhousing.api.context`,
  anywhere in the file, and on any string that names them. It also follows
  every module-level import from those packages through the whole package,
  and runs the engine on Testland in a fresh interpreter to check the layer
  is never loaded.
- Its code and its settings are left out of the run's code and assumptions
  fingerprints and of the comparisons cache stamp (`engine/hashes.py`; the
  layer has its own fingerprint, `context_hash`). So adding or changing a
  context indicator never changes a run id or stales a cached result. The
  routes live in this package for the same reason; `api/context.py` only
  hands them to the app.
- It is not in the state packs. A pack change would move the data
  fingerprint and every run id.
- Every registry entry says `feeds_model: false`; any other value stops the
  load.

The layer may read finished results (for example a county's modeled homes,
to set beside a context measure in a pattern). Nothing flows back.

## The indicator registry

`assumptions/context/indicators.yaml`, checked by `schema.load_registry`.
Unknown fields are refused.

| Field | Meaning |
|---|---|
| `id` | Short lower-case name, unique |
| `title` | What is measured, in plain words ("loans", "tax filers", "jobs at large firms"), never what it stands in for |
| `what` | One sentence: what it is |
| `unit` | The unit of the value |
| `group` | `migration`, `employers`, `buyers`, `market` or `sun` (the settings' `groups`; also the profile keys reserved in `profile/registry.py` `CONTEXT_SECTIONS`) |
| `levels` | Any of `state`, `county`, `tract` |
| `sources` | Source ids in `src/visionhousing/data/sources.yaml`; the licence, name and publisher come from there |
| `period` | The years or edition covered |
| `formula`, `denominator` | How it is calculated, in words |
| `caveat` | What it cannot tell you (the only field where "cap rate" may appear, as a denial) |
| `feeds_model` | Always `false` |
| `basis` | `observed` (measured by the publisher) or `modeled` (worked out here; needs a range) |
| `label` | Blank, `proxy`, `floor`, `at_least` or `assumed` |
| `thin_data` | Optional `{min_count, windows}`; else the rule in `settings.yaml` |
| `static` | Whether its state and county values go to the static site |
| `module` | The builder, `visionhousing.context.indicators.<name>` |

The first real entries are the `acs_*` indicators (see "ACS cells" below). Each new indicator adds its entries here,
its source rows in `data/sources.yaml`, and one builder module.

A builder module exposes `build(inputs, indicators) -> Rows`. `inputs` gives
the state, the download folder, the pack folder (read-only), the settings and
the registry; `indicators` are the ids it must fill. A builder whose source
has not been fetched raises `FileNotFoundError`: its indicators are listed as
"not built" with the reason, and nothing is written for them. The reason
names files from the repository folder down (`data/context/OH/sun_yard.json`),
never a full path, because it is printed on screen and saved in the static files.

## ACS cells

`indicators/acs.py` is the layer's one reader of American Community Survey
cells (5-year estimates, 2020-2024; 2015-2019 for one change). Every context
item that needs an ACS cell reads it here; the cells never go into the packs.

| Ids | Cells | Levels |
|---|---|---|
| `acs_renter_one_unit_homes`, `acs_renter_one_unit_share` | B25032 renter-occupied 1-detached and 1-attached, over all occupied one-unit homes | state, county, tract |
| `acs_renter_one_unit_share_change` | the same share, 2020-2024 minus 2015-2019 | state, county (tracts were redrawn in 2020) |
| `acs_median_home_value`, `acs_median_family_income`, `acs_median_household_income`, `acs_median_gross_rent` | B25077, B19113, B19013, B25064 as published | state, county, tract |
| `acs_home_value_to_family_income`, `acs_rent_to_household_income`, `acs_gross_rent_yield` | B25077 / B19113; 12 x B25064 / B19013; 12 x B25064 / B25077 (label `proxy`, caveat "Not a cap rate") | state, county, tract |
| `acs_moved_from_other_county_share`, `..._other_state_share`, `..._abroad_share` | B07003 over residents aged 1 or older | state, county, tract |
| `acs_owned_without_mortgage_share` | B25081 without a mortgage over all owned homes | state, county, tract |
| `acs_seasonal_vacant_share` | B25004 seasonal vacant over B25002 all homes | state, county, tract |

Rules: special codes become blanks, never zeros (a controlled estimate's
margin is 0); a median in the top open interval ("2,000,000+") keeps the label
`at_least` and no margin, a ratio with it on top is `at_least`, and a ratio
with an open-interval median underneath (or any open interval, for the
yield) is left blank; derived margins use the Bureau's sum, proportion, ratio
and difference approximations; `low`/`high` are the 90% range; `n` is the
universe count (homes, people, families), so the build withholds a value under
`suppress_below` and flags it `thin` under the thin-data count; `window` is 5.
A ratio is worked out from the place's own cells, never by averaging tract
medians.

Fetch (Census Data API, needs `CENSUS_API_KEY`, a few hundred KB a state):

```
uv run --env-file .env python -m visionhousing.context.indicators.acs fetch --state PA   # also VT, MA, WY, US
uv run python -m visionhousing.context.indicators.acs check --state PA                   # tract counts add up to the county
visionhousing context build --state PA
```

Replies are kept as received in `data/context/_raw/context_acs/<year>/` with
a fetch log (no key is stored); the build reads them with no network. Tests:
`tests/test_context_acs.py` (a recorded three-county Wyoming reply in
`tests/fixtures/context_acs/`, Testland replies with the edge cases, and a
fake client for the fetch).

## The sidecar

```
data/context/<ST>/context_manifest.json   registry fingerprint, sizes, built and missing indicators
data/context/<ST>/context_county.csv.gz   one row per county value
data/context/<ST>/context_tract.csv.gz    one row per tract value (local app only)
data/context/<ST>/flows_county.csv.gz     flows between counties (local app only)
data/context/US/context_state.csv.gz      one row per state value, every state
```

Each table is long: `indicator, level, geoid, period, value, low, high, moe,
value_state, label, basis, n, window, coverage, thin, source_ids`. The rules
(`schema.check_row`), checked on every row before anything is written:

- `value_state` is `observed` or one of the six shared value states
  ([intake](intake.md)). A value is present exactly when the state carries one
  (`observed`, `true_zero`, `imputed`); a gap is never written as zero.
- `low <= value <= high`; a modeled value has a range.
- A value built from fewer than `suppress_below` units (`settings.yaml`) is withheld: its
  value, range and count are blanked and its state is `suppressed`.
- `window` is the number of years pooled; `thin` is 1 when the count stayed
  under the thin-data rule even at the widest window.
- `coverage` is the share (0 to 1) of the place the value covers.
- The folder must stay under `state_budget_bytes` (`settings.yaml`) or nothing is written.

Files are byte-stable: sorted rows, a fixed number format, gzip with no time
stamp.

## Records and the loader

`store.open_state(ST)` opens a built folder read-only and returns a
`ContextSidecar`; `records(level, indicator=, geoid=, county=)` gives
`ContextRecord` objects: the row joined with its registry entry (title, unit,
formula, denominator, caveat, licences, badge, `feeds_model: false`) and an id
`context.<indicator>.<level>.<geoid>.<period>`. A state with no folder raises
`ContextNotBuiltError`: "Context not built: run `make context STATE=ST`". A
folder built from an older registry reports `stale`.

`records.ranks` places each value within its state: rank 1 is the highest;
`pct_rank` runs from 0 (lowest) to 1 (highest) for the colour scale; a
withheld or missing value has no rank and is grey, never last.

## Addresses

| Address | Reply |
|---|---|
| `GET /api/v1/states/{st}/context` | Definitions once, then state and county values column by column, with ranks. `?level=tract&county=` adds one county's tracts (local app only) |
| `GET /api/v1/states/{st}/context/screen` | The county screen (one row per county, ranks, colour bins, growth rank band); `?format=csv` gives the CSV file |
| `GET /api/v1/states/{st}/context/sun-geometry` | The trimmed sun height and shadow table (the same block as `sun.geometry` in the state reply); `?full=true` gives every record with its formula |
| `GET /api/v1/states/{st}/context/flows?county=` | The five largest moves into and out of one county, tax filers (local app only) |
| `GET /api/v1/context/us` | Every state's values, ranked across states |
| `GET /api/v1/context/patterns?state=` | The declared pairs and their patterns across the state's counties |

A state that is not built answers 200 with `{"status": "not_built", "message": ...}`,
so the screen prints the message.

## The Place screen panel

`panel.py` and `assumptions/context/panel.yaml` turn the state reply into what
the "State context" panel on the Place screen prints (`web/js/ui/context-card.js`).
`store.payload` calls `panel.decorate`, so the local app and the static file
carry the same words:

- every value column gains `text` (the value as printed, wrapped by its label:
  "at least 4.2%" for a floor, "$2,000,000 or more" for a capped median; a gap
  prints its value state, "withheld by the publisher", never a zero),
  `range_text` (the 90% margin or the worked-out range), `note_text` (thin data,
  years pooled, share of the place covered) and `bin` (the place's fifth within
  the state, 0 = lowest, cut from the store's percentile rank; no value, no bin);
- the state's own row gains `us_rank`, `us_of` and `us_bin`: its place among the
  states, from the every-state table;
- one `panel` block: the groups in order (Migration, Jobs at large firms,
  Housing costs, Buyers, Growth rank, Sun and shade), each with
  its measures, the rest under "More", the ones not built yet, a group caveat
  and linked pages; a short caveat per measure for beside the value ("not a cap
  rate", "tax filers", "investor-financed purchases — a floor"); the label tags;
  the rank sentence templates; the county table's columns; and each source's
  download and terms addresses from the source registry.

- one `sun` block (`panel.sun_view`): which sun entry is which day, in season
  order (21 December, 20 March, 21 June, 22 September; `sun_view.days`), each
  day's test ("2 hours of sun or more"; the hours from `sun.yaml`), how the shares
  were made with the tiles measured of those planned and how many were left out
  for lack of 1 m ground elevation (`sample.per_stratum` of the state's
  `sun_yard.json`), the yardstick sentence, and the limits, largest first
  (trees, then the leaf-off line: on the leaf-off days every tree is treated as
  leafless, evergreens included; modelled heights, lot lines, clear sky, four
  days). Where the yard-estimate correction is borrowed from other states
  (Vermont, Wyoming), `correction` holds its words and they are the first
  limit; `thin_rule` holds the words of the rule that leaves a thin place
  without a value (`""` when absent; readers use `.get`). `fifths_min` and
  `few_counties` tell the map key to draw no fifths when fewer counties have a
  value (one colour, and the reason in words). The panel's sun table shows each
  value's label tag ("assumed") and a gap's own note (the share of the
  place covered) with that rule. The values are the reply's own columns. With no sun
  entry built, the block says `not_built` and the panel prints "Not in this
  build". Inside it, `geometry` (`panel.geometry_view`): a trimmed copy of
  `sun_geometry.json`, the middle latitude's noon sun height, each prototype's
  noon shadow and the hours of sun lost at 3, 6, 10 and 15 m north, each printed
  with the range from the southern to the northern latitude (about 0.9 KB gzip a
  state, under the 1,500-byte cap).

A county's Migration tab ends with its top five moves in and out
(`panel.flows_view`, from `flows_county`; the first built entry of
`flows_view.indicators`), labelled "tax filers". It is read from the local app
only; the static site prints "In the local app". A withheld pair is never
listed and never counted as zero; a county outside the state is named by its
code and state.

A growth rank is itself a rank, so its colour comes from its composite
(`colour_from`) and the screen prints only its fifth beside the band. Formats are
rules in `panel.yaml` (first match on the indicator id and unit). The browser does
no arithmetic: it picks fields and fills the server's sentence templates with the
server's own ranks. The texts add about 45 KB gzip to the static context files
(all four states and US with the loan records: about 230 KB of the 300 KB allowance).
Tests: `tests/test_context_panel.py`; browser checks: `tests/e2e/test_context_ui.py`.

## Static site

`context/static.py` saves the same replies as files, state and county values
only (tracts and flows stay local; so does any indicator with `static: false`):

| File | Content |
|---|---|
| `web/public/data/<ST>/context.json` | `/states/<ST>/context` without tracts |
| `web/public/data/US/context_state.json` | `/context/us` |
| `web/public/data/<ST>/context_patterns.json` | `/context/patterns?state=<ST>` (written by `patterns.py`) |

All context files together (every `context.json`, every
`context_patterns.json` and `US/context_state.json`) stay within
`static_budget_gzip_bytes` in `settings.yaml` (gzip level 6 per file, summed,
as the exporter measures); `static_files`, `static_size` and `over_budget`
check it. The static exporter calls
`write_static` for each state and `write_static_us` once, sets `"context":
true` in the state's `index.json` when a file was written, and counts the
files in the folder-wide check. Over the limit, the context file is dropped
after the law-change read-next bounds and before the hearing briefs, and the
index says `"context": false`, so the Place screen prints "Context is in the
local app". Per-county files were not chosen: the county table on the Place
screen needs every county at once, and each extra file adds its own gzip
overhead.

## Words

`wording.py` checks every context text against the lists in `settings.yaml`:

- banned everywhere: "score", "best", "drives", "driven by", "causes" (and
  "causal"), "predicts";
- banned outside caveats: "cap rate", "institutional";
- banned in the text of a pattern: "effect", "impact", "leads to", "results
  in", "due to", "because", "explains".

The registry loader refuses an entry that breaks them; the tests scan every
settings text, both registries, and the API and static replies.

## Patterns

See the [method](../methods/context.md#patterns). Pairs are declared in
`assumptions/context/preregistration.yaml` with a date and fingerprinted
(`visionhousing context declare`) before anything is computed. Seven pairs
are declared, the same for every state: units authorized per 1,000 homes
against net domestic migration, jobs change, home value to family income, the
share of home-purchase loans for investment properties, the renter share of
one-unit homes and the seasonal-homes share; and the modeled accessory
dwelling units per 1,000 homes against the renter share of one-unit homes.

The decision rule ("moves with" needs the interval to leave out zero and |rho|
to reach the printed critical value) and its settings are a second block of
the same file (`rule`, `rule_declared_on`, `rule_note`), fingerprinted on its
own (`rule_sha256`, `patterns.rule_fingerprint`). It was added after the first
computation and only made the test stricter; the first fingerprint is
unchanged. `check` refuses both a changed pair and a changed rule; the
declared settings override `patterns.yaml`, and the reply carries
`rule_declared_on`, `rule_note` and `rule_sha256`. A matrix cell prints the
verdict with its direction ("moves with, in the opposite direction").

`patterns.state_patterns(st)` is the reply of `/context/patterns?state=`: it
checks both fingerprints, then computes exactly the declared pairs in order
(`matches_declared` tests that), and adds each measure's definition once
(`measures`), county names once (`names`), the fixed sentence, the
leave-one-out line, each county's ranks for a dot chart (no fitted line), and
a matrix with one cell per declared pair. A side named `run:<id>`
(`modeled_measures` in `patterns.yaml`) is read from the saved default run in
`web/public/data` through the static reader; nothing is run.
`patterns.write_static_patterns(st, out)` saves the same reply as
`<out>/<ST>/context_patterns.json` (about 5 to 11 KB gzip per state). The
screen is `web/js/ui/patterns.js` (`PatternsView`).

## Testland example

`tests/fixtures/context/` holds a synthetic registry and the tables the real
build writes from it (`indicators/synthetic.py`, seeded, reading Testland's
own tables): one example of every kind of value (observed, withheld, floor,
proxy, modeled with a range and coverage, pooled and thin, state rows, flows),
and the sunny-yard share on the four sun days (`tl_sun_yard_dec21`, `_mar20`,
`_jun21`, `_sep22`: state and county, modeled, with ranges; one county has no
value, so a gap is shown). `scripts/make_context_fixture.py` writes the tables; a
test rebuilds them and compares the bytes. Testland's sun geometry table
(`TL/sun_geometry.json`) is written by `visionhousing context-sun-geometry
--state TL --root tests/fixtures/context`; a test rebuilds it and compares the
bytes too.

## Tests

`tests/test_context_contract.py`: the wall (three ways; `report`, `explain` and
`grades` are inside it, with one named exception: the brief's appendix F in
`report/hearing.py`), fingerprints, the
registry and row rules, the build (withholding, pooling, missing sources,
ownership, size), the byte-stable example, the loader (read-only, not built,
ranks), the API, the static files, banned words, patterns and the CLI.
`tests/test_context_patterns.py`: the declaration and its fingerprint, the
decision rule and its own fingerprint (any changed setting stops every
pattern; "moves with" implies |rho| ≥ the printed critical value),
computed pairs equal the declared pairs, a pair not built is shown, seeded
interval, critical value computed per n (never typed), the county left out,
the modeled side read from a saved run, banned words (reply, settings, pairs,
screen), no fitted line, the static file and the API.
