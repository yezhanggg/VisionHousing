# Module: `web/` — the browser interface

## What it is

The interface people use: one full-screen map with floating panels, five modes, an intro page
and a slides view. It is plain HTML, CSS and
JavaScript modules. The screens use **htm** templates (HTML-like text inside JavaScript), so
nothing needs compiling; a build tool only bundles the files.

## What Vite is, and why

**Vite** (MIT) is a build tool for web pages. In development it serves `web/` and reloads the page
the moment a file changes. For release it **bundles**: it joins the screens, the stylesheets and
the libraries into a few compressed files in `web/dist/`, each named by a fingerprint of its
content so browsers can cache it safely.

Why it replaced the earlier copy-the-libraries script: libraries now install the standard way
(`npm ci` from the lockfile), the page loads in a few requests instead of dozens, MapLibre loads
only when the map is first shown, and the same build runs on a static host (Vercel) with no Python.

| Library | Version | Licence | Used for |
|---|---|---|---|
| preact | 11.2.0 | MIT | drawing the interface |
| htm | 3.1.1 | Apache-2.0 | HTML-like templates in plain JavaScript |
| @preact/signals (+ signals-core 1.14.5) | 2.11.4 | MIT | the app's state |
| maplibre-gl | 6.17.0 | BSD-3-Clause | the county map |
| vite (build only) | 7.3.8 | MIT | development server and bundler |

- `web/package.json` pins exact versions; `web/package-lock.json` records every package's address
  and SHA-512 integrity value. `npm ci` installs exactly that. Vite 7 is used, not 8: Vite 8 needs
  lightningcss, whose MPL-2.0 licence the project does not allow.
- `web/.npmrc` keeps new pins exact and the registry the public one.
- No plugins. MapLibre's worker file is copied into the build as is and named with
  `setWorkerUrl`, so it loads from the same site. The Content Security Policy allows this site
  plus one other host, the optional basemap (`https://tiles.openfreemap.org`, in `connect-src`
  and `img-src` only).

## Three ways to run it

| Mode | Command | What happens |
|---|---|---|
| Local app | `make app` | `npm run build` writes `web/dist/`, then FastAPI serves it at http://localhost:8000 with the engine under `/api/v1`. Every scenario works. |
| Development | `make dev` | FastAPI on :8000 and Vite on http://127.0.0.1:5173 together. Vite passes `/api/...` to FastAPI. Edits show at once. Ctrl-C stops both. (Or two terminals: `uv run visionhousing serve`, and `cd web && npm run dev`.) |
| Static site | `make export-static` then `make site` | No server. The exporter saves the default results as JSON in `web/public/data/`; `npm run build:static` builds a site that reads them. This is what Vercel runs. |

If `web/dist/` has not been built, FastAPI still answers `/api/v1/...` and every page address
shows a short page saying to run `make app`.

### Where the front end gets data: `js/lib/api.js`

Every screen asks `api` (never `fetch` directly). The build sets which version it gets:

| Setting | Default | Meaning |
|---|---|---|
| `VITE_DATA_MODE` | `live` | `static` reads `/data/...` files instead of the back end (`npm run build:static` sets it) |
| `VITE_API_BASE` | `/api/v1` | where the live back end answers |

In static mode each call maps to a file written by the exporter:

| Call | Live address | Static file |
|---|---|---|
| states | `GET /states` | `data/states.json` |
| summary | `GET /states/ST/summary` | `data/ST/summary.json` |
| run | `POST /run` | `data/ST/runs/{baseline, adu, missing_middle, tod, parking, fees, package}.json`; for PA (and Testland) also `pa_hb2186`, `pa_sb1346` (`extra_runs` in the index). A reform alone is saved with its top drivers |
| compare | `POST /compare` | `data/ST/compare/{same keys}.json` |
| county | `GET /states/ST/counties/FIPS` | `data/ST/counties/FIPS.json` (the five-reform run, with `tract_results`) |
| map | `GET /states/ST/map?r=...` | `data/ST/maps/{run key}.json` |
| tractPoints | `GET /states/ST/tract-points` | `data/ST/tract-points.json` |
| stateTracts | `GET /states/ST/tracts?r=...` | `data/ST/tracts/{run key}.json` |
| tractFunnel | `GET /states/ST/tract-funnel?r=KEY` | `data/ST/tract-funnel/KEY.json` (each saved tract-level reform alone; `tract_funnels` in the index) |
| permitYears | `GET /states/ST/permit-years` | `data/ST/permit-years.json` (`permit_years` in the index) |
| districtOutlines | `GET /states/ST/district-outlines?chamber=lower` | none (the old probe; the layer uses `districtShapes`) |
| districtShapes (`districtShapes`) | `GET /states/ST/district-outlines?chamber=lower\|upper` | `data/ST/districts/outlines-{lower,upper}.json`, only when the index says `districts: true`; otherwise "The district view needs the local app (make app)." |
| districtsReply (`districtsReply`) | `GET /states/ST/districts?chamber=&r=...` | `data/ST/districts/{lower,upper}/{run key}.json` (default assumptions only; same index flag) |
| outlines | `GET /states/ST/outlines` | `data/ST/outlines.json` |
| evidence | `GET /evidence?reform=KEY` | `data/evidence.json` (filtered in the browser) |
| reportCard | `GET /report-card?state=ST` | `data/ST/report-card.json` |
| comparisons | `GET /states/ST/comparisons?part=P` | `data/ST/comparisons/P.json` for `interactions`, `dials`, `matrix`, `ablation`, `ranking` (`comparisons: true` in the index) |
| confidenceSignals | `GET /confidence/ST` | `data/ST/confidence.json` (`confidence` in the index) |
| plausibilityCard | `GET /plausibility/ST` | `data/ST/plausibility.json`, every benchmark reform (`plausibility`) |
| leverCard | `GET /lever/ST?r=KEY` | `data/ST/lever/KEY.json`, state level, each benchmark reform (`lever`) |
| implementationRows | `GET /implementation/ST` | `data/ST/implementation.json`, every reform and place, picked in the browser (`implementation`) |
| grades (the slide deck reads them) | `GET /grades/ST?r=KEY` | `data/ST/grades/{baseline, each benchmark, package}.json` (`grades`) |
| exportUrl | `GET /export/{csv,html}?s=..&r=..` | `data/ST/exports/{run key}.{csv,html}` |
| switch ranges (read by the back end's `GET /switch/ST` from the saved folder; on the static site the decision view's "What to change" step reads them: Low / Central / High for the top three drivers, each record's `shown` text as the engine wrote it) | `switch_payload` in `sensitivity/switch_runs.py` | `data/ST/switch-ranges/{benchmark key}.json` (`switch_ranges` in the index lists the keys; `switch_ranges_counties: false` when the county records were left out for room) |
| (every screen file above) | | may say `"$shared": 1`: then blocks it shares with other files of the state are in `data/ST/pool.json`, read once (see "The exporter") |
| reforms | `GET /reforms`, `/reforms/KEY` | `data/reforms.json`, `data/reforms/KEY.json` |
| scenarios | `GET /scenarios` (each scenario's kind, description and `excludes`) | none (not exported, so not asked for); without it the extras keep their own short lines and nothing is greyed out for overlap (a mix is not on the static site anyway) |
| ledger, provenance | `GET /ledger`, `/provenance` | `data/ledger.json`, `data/ST/ledger.json`, `data/provenance.json`, `data/ST/provenance.json` |
| validation | `GET /validation?state=ST` | `data/ST/validation.json` |
| places | `GET /places/ST?level=county` | `data/ST/places/counties.json` (searched in the browser) |
| tract outlines | none: both builds read the file | `data/tract-outlines/ST/FIPS.json`, a picked county's census tract outlines (`tractOutlines`, only in the states listed in `VITE_TRACT_OUTLINES`; see "Census tracts on the map") |
| profile | `GET /profile/ST/GEOID` | `data/ST/profiles/GEOID.json`; a county saved compact (`county_profile_format: "compact"`) is rebuilt from `data/ST/profiles/county-template.json` and `data/ST/profiles/county-values.json`; a tract has no page, so no tract profile is read |

Four helpers read the baseline rule contest out of a validation reply, picking
fields only: `baselineContest` (every rule's scores, the choosing rule, the
winner, the sentences), `baselineCalibration` (the out-of-time test of the bias
correction and place-type ranges, before and after, by group),
`baselineSurges` (surge years and the named counties' error with and without
them) and `baselineStress` (the slump and boom alternative ranges). A reply
without a contest (an older export) gives `null` or an empty list.

`data/ST/index.json` lists what was exported. Only default assumptions (seed 0, default draws)
are saved. A scenario that was not exported raises a plain note: **"Changing assumptions needs the
local app (make app)."** for custom assumptions (also shown at the top of the screen), or "This mix
of reforms needs the local app" for a mix other than one reform alone or all five. A static build made before any export shows "The data for this site has not been exported
yet" instead of failing.

### Saved results in the local app

`make app` builds the page with these saved files beside it (`/data/...`). The live build reads a
saved reply instead of waiting for the engine when two things hold: the export holds that exact
reply (the default seed and draws, no changed assumptions, the typical housing cycle; the
baseline, a reform alone, the package or a state bill), and the saved files were made by the
engine the server runs now: the saved `ST/summary.json` carries the same code, data and
assumptions hashes, seed and draws as the server's own summary (`GET /states/ST/summary`, which
the screens ask for anyway; asked once per page and shared). Then the numbers are the same by
construction. Anything else asks the server, as before: a reply the export does not hold is
asked for at once; one it holds waits for that check at most 10 s, then the server is asked too
and whichever reply comes first is shown. After the first visit the server keeps the summary, so
the check is quick.

The calls that read saved replies this way: run, map, stateTracts, tractFunnel,
validation, permitYears, the district replies, and the county reply of the package (the export
saves each county's reply for the five reforms together). A reform alone is saved with its top
drivers; a request without drivers gets that run as the server sends it without them
(`withoutDrivers`: no drivers, no drivers slide, no top inputs in the evidence mix), checked
against the server's own two replies in `tests/test_saved_first.py`. A county opened on a saved
scenario other than the package still needs the server's run, so once a saved scenario has stayed
on the map for 3 s the page asks the server for its map in the background (the reply is not
used): the run starts there before the reader clicks a county.

### The exporter

`visionhousing export-static --state PA --out web/public/data` (or `make export-static`) calls
the app in memory, so each file holds exactly what the live interface sends. It prints a size
table. The screen files (`runs`, `compare`, `maps`, `tracts`, `tract-funnel`, `counties`, `profiles`, `comparisons`, `districts`, `lever`, `grades`) are saved **packed**
when that saves at least 5%: a block that repeats (the same assumption or source list under every
number of an explanation) is stored once in `$pool` and replaced by `{"$p": n}`. Nothing is dropped
or rounded; `unpack` in `web/js/lib/api.js` (and `visionhousing.export_static.unpack`) gives back
the live reply exactly. Then a second pass (`share_state_pool`) works across the whole state:
lists of like objects are laid out as columns (`{"$c": keys, "$v": columns}`) and every block
that two or more screen files hold (the same county records in every run, the same district
names in every district reply) is stored once in `data/ST/pool.json` and replaced by
`{"$s": n}`; such a file carries `"$shared": 1`. `file()` in `web/js/lib/api.js` fetches the
pool once per state and puts every file back exactly (Python: `export_static.read_saved`).
Nothing is rounded or dropped. Packing cut Pennsylvania's runs from about 12.5 MB to about 2.6 MB (the whole folder from 27.8 MB to 16.9 MB), which
leaves room for a second state. Files offered as downloads (ledger, sources, report card,
backtest) are never packed. The source list (`provenance.json`) names a file the download step
cut out of a publisher's file (one state's rows, the tables used) by the publisher's own file
name, with the cut in a `part` field (`"file": "acs/2024/ACS20245YR_Table_Shells.txt",
"part": "subset"`); checksum and dates are kept. The export stops before writing anything if
the saved source list would trip the repository's secret scan, and
`export_static.rewrite_provenance(out, state)` applies the same rule to a folder already
exported, with no engine run. Options: `--tracts auto|yes|compact|no` (tract profiles; `auto` saves them whole under
`--tract-budget-mb`, default 12, measured before packing, and **compact** over it; `make export-static` passes `TRACT_BUDGET_MB`, default 4), `--explain auto|yes|no` (each run's explanation; `auto` drops it
only if the folder would be over the budget), `--tract-cache DIR` (see below), `--comparisons yes|no` (the five comparisons parts; run `visionhousing comparisons --warm --state ST` first, or each part takes minutes on a large state), `--extras` (also save each extra scenario alone, `extra_runs` in the index; without it the extra switches say "Needs the local app (make app)."), `--law-changes yes|no` (default yes: "What this law changes" per reform in `ST/law_changes/KEY.json`, listed under `law_changes` in the index; each file carries the read-next bounds only when `python -m visionhousing.api.law_changes --state ST --read-next` has cached them), `--budget-grid yes|no` (default yes: the ADU budget-and-target grid in `ST/adu-budget-grid.json`, `adu_budget_grid: true` in the index, read from the disk cache only, so run `visionhousing adu-budget-grid --state ST` first; without it the panel says it needs the local app), `--alternatives yes|no` (default yes: the five benchmarks' Alternatives table in `ST/alternatives.json`, compact (P10/P90 numbers and standard errors left out, their text kept), `alternatives: true` in the index, read from the disk cache only, so run `python -m visionhousing.api.alternatives --state ST` first; without it the table says it needs the local app), `--draws`, `--seed`. The cards, the grades and the districts (for a state whose pack holds district outlines, both chambers) are always saved; each is flagged in the index only once all its files are saved. Exporting a second state adds to
`states.json`.

**Size budget.** The folder is committed for the static host. It must stay within two limits,
both set in one place (`GZIP_LIMIT_BYTES` and `SIZE_LIMIT_BYTES` in
`src/visionhousing/export_static.py`); `tests/test_web_package.py` fails above either. The
limits and the folder as it is now:

<!-- generated: static_budget -->
*Generated from the limits in `src/visionhousing/export_static.py` (`SIZE_LIMIT_BYTES`, `GZIP_LIMIT_BYTES`) and the files in `web/public/data/` as they are now; MB = 2^20 bytes. A state's own budget is read from `state_budget` in `assumptions/static_site.yaml` when it is set there.*

| Part | Limit | Now |
|---|---|---|
| Whole folder, uncompressed | 192 MB | 170.21 MB |
| Whole folder, each file gzip-compressed (level 6) | 30 MB | 28.06 MB |
| Massachusetts folder, uncompressed | no budget of its own | 11.50 MB |
| Maine folder, uncompressed | 25 MB (its own budget) | 7.94 MB |
| Michigan folder, uncompressed | 25 MB (its own budget) | 21.23 MB |
| North Carolina folder, uncompressed | 25 MB (its own budget) | 25.20 MB |
| Ohio folder, uncompressed | 25 MB (its own budget) | 22.30 MB |
| Oregon folder, uncompressed | 25 MB (its own budget) | 12.85 MB |
| Pennsylvania folder, uncompressed | no budget of its own | 32.08 MB |
| Vermont folder, uncompressed | no budget of its own | 7.14 MB |
| Washington folder, uncompressed | 25 MB (its own budget) | 14.36 MB |
| Wyoming folder, uncompressed | no budget of its own | 8.76 MB |
<!-- /generated: static_budget -->

- **Compressed** (each file gzip-compressed, level 6, added up). Git stores every file
  compressed with the same method (zlib), and the host sends JSON gzip- or brotli-compressed,
  so the compressed size is what the repository grows by. The files are repetitive JSON and
  shrink to about a fifth.
- **Uncompressed**, a hard ceiling, so a checkout and the built site stay a sensible size even
  when files compress very well.
- **Why the limits are this size.** They are the project's own; no host sets them. A visitor's
  browser fetches one state's files at a time, and the home page fetches no state folder, so
  the folder total is not what a visitor downloads. The limits were raised when the site went
  from four states to seven. The static host's own published limit on a command-line upload
  is lower than the uncompressed limit (the host quotes 100 MB; the limits here are MB of
  2^20 bytes), so the site is deployed by the host from the repository, not uploaded from a
  laptop. The link between the repository and the host project is a setting on the host;
  `vercel.json` holds only the build settings.
- **A state's own budget** (`state_budget` in `assumptions/static_site.yaml`, uncompressed,
  counting only that state's folder; `--state-budget-mb` overrides it for one export; most
  states have none). Over it, that state alone walks the drop order below, so a state added
  later never makes an earlier state lose anything. The states added last are also exported in
  county form (`--tracts no`): no tract profiles.
- **Never a quiet pass.** A state still over its own budget, or a folder still over a limit,
  after every drop step makes `visionhousing export-static` exit with status 3 and say why.

Over the budget, the exporter first drops optional extras: the law-change files are saved again
without their read-next bounds, then the state's context file (`ST/context.json`; the index then
says `"context": false` and the context stays in the local app), then the hearing briefs are kept
only for the package and each benchmark reform (the baseline's and the state bills' briefs go). Then it saves the switch ranges
without their county records, then `--tracts auto` drops the tract profiles, then `--explain auto` drops the
run explanations. Each benchmark's headline range, citation, coverage and status, the baseline
card, the accounting records and the reproducibility record sit in the runs and cards, which no
step before the last one touches; the Alternatives table (about 8-9 KB compressed per state) is
never dropped. The size table ends with both totals.

**Tract sections on the static site.** A tract page on the static site keeps the sections a
reader needs to judge a reform there; the general background facts stay in the local app. The
list is a setting, `tract_profiles.static_sections` in `assumptions/static_site.yaml` (homes,
permits, cost and affordability, zoning, plans, state law, transit, water and sewer, hazards,
data quality); every other section, including one added later, is left out of the tract files
(`--tract-sections static`, the command line's default; `--tract-sections all` keeps them all).
Each kept section is the live reply's own, unchanged, and the profile's source list keeps only
the sources the kept sections cite, in the live order. The index lists what was left out
(`tract_sections_local`, key and title, and `tract_sections_note`). The page itself opens no
tract (a tract has no page; an older link to one opens its county), so it reads none of the
tract profile files. County pages keep every section. The context layer's section keys
(`CONTEXT_SECTIONS` in `profile/registry.py`) are not profile sections, so they change no
profile file. `export_static.update_saved_state(out, ST)` applies the list (and the context
files) to a state already exported, without an engine run: it reads the saved tract files back,
writes them again without the left-out sections, and lays out the state's shared pool again. Sizes, measured on 2026-11-27 by re-packing the saved profiles with each section removed:
the eight left-out sections held 2.5 MB of the 5.5 MB compressed (8.3 of 17.6 MB uncompressed)
that the four states' tract profiles took; the largest were People (1.2 MB compressed), Jobs and
employers (0.7 MB) and Places like this one (0.3 MB). After the change Pennsylvania's tract files
are 5.7 MB (1.9 MB compressed) and the whole folder 50.1 MB (9.5 MB compressed), against 58.3 MB
(12.0 MB compressed) before.

**Context files.** Each export also calls the state context layer's `write_static` (state and
county values only, `ST/context.json`) and `write_static_us` (`US/context_state.json`, every
state), sets `"context": true` in the index when the state's file was saved, and counts both
files in its size table and the folder-wide check (`--context no` leaves them out; a state whose
context is not built gets `"context": false` and a note). The context files have their own
budget, 1,150,000 bytes compressed for all states together (`static_budget_gzip_bytes` in
`assumptions/context/settings.yaml`), raised from 300,000 bytes when the site went from four
states to seven and from 720,000 bytes when it went to ten, so each new state can keep its
context layer. In this build Ohio, North
Carolina and Michigan have their context layer except the sunny-yard share, which was not run
for them.

**Compact tract profiles.** Whole, Pennsylvania's 3,445 tract profiles take about 474 MB
(about 138 KB each); compact, about 12.0 MB (a 0.72 MB template and 67 county files, the largest,
Philadelphia, 1.35 MB), about 3.7 MB compressed.
Most of that is the same words in every tract: titles, labels, units, sources, limits, chart
titles and notes. Compact saves them once in `ST/profiles/tract-template.json` (the shape of a
profile and every value that is the same everywhere) and, per county, only the values that change
in `ST/profiles/tracts-FIPS.json`, one column per value with one entry per tract (a value the same
for the whole county is saved once). A sentence with numbers in it keeps its wording in the
template and only its numbers, as the server wrote them, in the county file. The browser
(`assembleTract` in `js/lib/api.js`) walks the template and copies each value in: nothing is
formatted, rounded or worked out. The export rebuilds every tract from the saved files and checks
it equals the live reply; a tract that does not come back exactly is saved whole in its county
file. Format: `src/visionhousing/compact_profiles.py`. The size budget still applies. With the
shared pool per state, all four exported states keep their compact tract profiles (on 2026-11-25
the folder was 52.4 MB uncompressed and 11.4 MB compressed, against 74 MB and 14.6 MB without
the pool), so `--tracts auto` keeps them; it drops them only if the folder would be over the
budget. Raw numbers in profiles are shortened to 4 significant
digits where that shows the same text (see `docs/modules/profile.md`), which made the compact
files about a sixth smaller.

**Compact county profiles.** County profiles use the same format: `ST/profiles/county-template.json`
and one `ST/profiles/county-values.json` with every county's values (the counties take the place
of the tracts). The exporter saves them compact whenever that is smaller compressed than the whole
files, and checks that every county rebuilds to the live reply; the index says which
(`county_profile_format`: `compact` or `full`), and `api.profile` rebuilds a county the same way
it rebuilds a tract. Pennsylvania's 67 county profiles: 2.0 MB compressed whole, 0.19 MB compact.

**Fetch time, progress and resume.** Building the compact files needs every tract profile once,
so an export with tract profiles takes longer (about 15 minutes more for Pennsylvania). The
exporter prints one line per county as it goes ("PA tract profiles: county 42001 (1 of 67), 27
tracts asked, 27 so far, 0:12"). With `--tract-cache DIR` (default `data/cache/tract-profiles`,
git-ignored; `none` turns it off) each county's tract list and replies are saved as they arrive
(`DIR/ST/KEY/FIPS.json.gz`, the replies exactly as sent), so an export that was stopped picks up
at the next county ("from cache"). `KEY` is a fingerprint of the state pack, the code (the same
fingerprint a run carries), every assumption file (except the context layer's settings and
`static_site.yaml`, which no profile reply reads) and the profile, law and feature files, so
after any of them changes the old replies are never read; delete the folder to free the space.
Each county's tract list is asked by county code (`GET /places/ST?level=tract&county=FIPS`), and
the export stops if a list comes back cut short or holds a tract of another county.

### Vercel

`vercel.json` (repository root) sets everything, so the Vercel project needs no build settings:
framework none, install `cd web && npm ci`, build `cd web && npm run build:static`, output
`web/dist`. It sends the same safety headers as FastAPI (Content Security Policy, nosniff, no
referrer, no framing, same-origin isolation, permissions policy), long caching for the
fingerprinted `assets/`, and revalidation for `data/`. The root `package.json` only pins Node
(22.12 or newer) for the host. It also declares one Python function, `api/ask.py` at `/api/ask`:
the hosted Ask assistant (see [the Ask module note](ask.md#the-hosted-site-apiask)). It reads only
the site's own saved files, keeps its limits per running copy, and is turned off with
`ASK_LIVE=off` in the host's environment, or by building with `hosted_ask: "off"`; the Ask box
then says the assistant is not available.

## Files

| Path | What it does |
|---|---|
| `index.html` | Page shell; Vite adds the bundled script and stylesheet links |
| `package.json`, `package-lock.json`, `.npmrc` | Exact package pins, the lockfile and npm settings |
| `vite.config.js` | Dev server (port 5173, `/api` passed to :8000), build into `dist/`, the `static` mode |
| `public/data/` | The static-site export (committed; see above). Copied into `dist/data/` by the build |
| `css/tokens.css` | Design tokens: colours (warm off-white page, near-black text, one violet accent, warm-grey plain panels, the page wash), `--figure` (the strong violet every result number uses: likely ranges, middle estimates, number buttons, county and chart values, slide numbers; years, data counts and prose stay in the text colour), type (one family, DM Sans, for every word; headlines differ by size and weight only, `--weight-head`, `--track-head`), scale, spacing, radius (panels 32 px, pills), soft violet-grey shadows, violet focus ring, motion. The map's data colours are unchanged |
| `css/fonts.css`, `fonts/` | The one self-hosted web font the interface uses, DM Sans (SIL Open Font License 1.1, `fonts/OFL-dmsans.txt`), Latin only, weights 400 to 700, built by `scripts/fetch_fonts.py` from Google Fonts' own repository; `font-display: optional` and a measured fallback, so loading it moves nothing. Ids, formulas, keys (`code`, `kbd`) and the map box use it too (`css/app.css`); `tests/e2e/test_panels_layout.py` fails if any word on a key screen is drawn in another family |
| `css/theme.css` | The site's look in one place: the text and headline letter spacing and the one headline weight on every page (same family as the text), full-pill buttons, the big rounded panels. Also the right panel's shared layer: the section titles (`.rp-head`), the unit line, the sticky summary and phone peek, the shared `.not-measured` chip (hatched grey), and one focus ring rule for every control (`:focus-visible`, 2 px violet outline, 2 px gap) |
| `css/layout.css` | Loaded last: the left panel's order and its bottom fade, the county search field in the left panel, the folded "Map" section, the panel headers kept clear of the top menu bar (`--bar-clear`), the compact legend with its "i", rounded inputs, the county's key-figure tiles, and the phone sheet (the left panel first, then the results; no inner card border) |
| `css/topbar.css` | The top menu bar (see "Top menu bar" below) |
| `js/ui/controls.js`, `css/controls.css` | The left panel, the same on every tool screen (`Controls`, mounted by the left `Dock`, titled "Controls"); it holds the inputs only; each numbered section has a number and a name (no line explaining it), and the numbered sections each sit in their own rounded card with a light border (`.ctl-card`: a 1 px `--line` border, `--radius-card`, fixed padding, so nothing moves when a part inside opens or closes); the panel keeps its scroll position when a result tab changes the screen (`useKeepScroll` in `dock.js`): **1 State** (the state chooser, then the county search), **2 Reforms** (the five benchmark switches, one line each: the name, the switch and an "i" that opens the reform's short card, `ReformInfo`: a centred modal dialog over the dimmed page with a still blur, the reform's one line and the engine's definition from `GET /reforms/KEY`, Esc or a press outside closes it and the focus returns to the "i"; no figures, the homes a reform adds are results; a reform not measured statewide keeps its hatched "Not measured" chip, `useNotMeasured`; the short description is the switch's accessible description, shown as a tip under the row on keyboard focus, and the whole description its tooltip; "All five" and "Clear" on the title line; the static site's `useUnsaved`: a switch whose press would make a mix the export did not save is greyed from the start, its reason "Not on this site: this mix of reforms runs only in the local app." its tooltip and, kept out of sight, its description; no line in the panel), **3 Map** (the shell's "Map" section, ui/map-shows.js), no "4 Why" (`WhyPicker`, the reforms on as pills, each a link to the Why tab on that reform, the one in view marked, heads the Why tab in the right panel: `WhyControls` in `screens/reform.js`, with "Add to scenario" for a reform a link opened while it is off, the map funnel stepper, and one line when the address names a reform this state cannot show), the folded **More** (Current law, the bills and extra scenarios, Score a bill), on Why the folded **Advanced** (the `advanced` part: the assumptions, which open short: the few that move the result most, in the run's own driver order, each a name and a low – central – high range, then one "All assumptions (n)" fold with both groups, one status line per group for where the ranges come from and how many are still to be checked, a chip only where a row differs, the ledger ids on hover or focus; and the housing cycle in the local app), and the foot (frozen at · run id, the same as the exports print, and the tour) |
| `css/story.css`, `js/ui/story.js` | The story: "Story" in the right panel's header opens the engine's slide deck as tall pages, one at a time (see "The right panel: tabs, Expand and the story" below). A page slides in 24 px from the side of travel (`--dur-slow`, `SPRING.panel`), the progress segment fills by `scaleX`, a touch drag follows the finger and snaps past 40 px; a page seen before shows its final state; a new deck starts at page 1; a stamp line under each page (`data-testid=story-stamp`) |
| `js/ui/preview.js` | The right panel's cards: `PreviewCard`, `TopCounties` (the three counties with the most homes added, each with a small bar of its middle on the first one's), `TopRanked` (the top five as ranked bars, with a tiny map beside the title marking where they are, ui/tiny-map.js), `OneLine`, `LookMore` ("Expand" at the end of a Look closer view's short view, Compare, Why and a county open on the Answer: the full detail opens under it in the same panel, which keeps its width, and the reader scrolls down; the button then reads "Show less", with a second "Show less" at the end of the detail that brings the button back into view and puts the keyboard focus back on it, since the "Show less" it was on is gone; `aria-expanded` and `aria-controls`; the detail is a region that is `hidden` while closed and drawn only while open; the detail fades in by opacity only; one choice for every view, `lookMore` in `store.js`, kept for the browser tab), `NextLink` (one link at the end of an Answer section: "Compare all five reforms", "Open a county", "See every step", "What moves this number", the last opening Why at its Drivers and limits part through `whyJump`), and two small infographics: `MiniFunnel` (one reform's funnel from the run's own steps, `explanation.funnels`, each step's middle as a bar on the largest of the same unit) and `YearSpark` (the five years as a small line, `annual.package.state` middles, the first and last year's engine text at its ends). Bars grow and the line draws in once (transform and stroke only; none under reduced motion) |
| `css/app.css` | Cards, popovers, the screens' parts, tables, phone rules |
| `js/ui/answer-lines.js` | Short lines that bring a piece of the export up to the Answer, one line each with the detail one link away (every figure the export's own text): `Chances` (the chance of at least N homes, the run's readouts), `LawLine` (what the rule in force already allows statewide: already allowed, a changed condition, newly allowed, unknown, from the law-changes reply's `statewide` shares, with a tiny map of each county's answer; where the engine applies state law itself, `engine_rule`, the law and its share of lots already allowed; with no verified rule anywhere it says so plainly), `DataLine` (the data report card's counts: inputs used, assumed, missing, and a thin-data note where few inputs have state data), `BacktestLine` (next to the baseline, one short line: how many past cases the ranges caught, from the validation export's counts; the export's own back-test sentence and the Methods link sit behind "How", a closed fold), `PlausibilityLine` (our likely rate beside the rates seen elsewhere as a thin strip; the plausibility card's sentence behind "Why", a closed fold), `WhenNear` (draws a part once it comes near the screen, for the large replies) |
| `js/ui/tiny-map.js` | `TinyMap`: a state's counties as a small plain SVG (no map library) from the county outlines the shell already loads, projected as the county panel's tract map (`project`); each county filled with a class colour of the map's palette (`MAP_COLOURS`) or left light, `marked` counties in the accent; a short caption (hidden from screen readers). The drawing is one picture, `role="img"`, whose `aria-label` (`tinyMapWords`) is what it shows (`label`) followed by counts made from the very classes it is drawn with ("N counties newly allowed, M already allowed", the reply's own class words when the caller passes them, else `CLASS_WORDS`; counties with no value counted too), or "N of M counties marked", so the words always match the picture. Loading: until the outlines arrive a box of the same size holds the place, itself `role="img"` named "<label>: loading."; with outlines but no classes yet, the name says "the county figures are still loading". The values it shows are always in text next to it. Used on the Answer (where the top five are), Compare (one map per reform, on one scale, with the scale's words), the current-law line and a county open on the Answer (where the county is). Compare asks for its maps one after another, each a map reply of that reform alone (`ReformTiny` and `WhereEach` in `screens/compare.js`); a map that fails says "Did not load" with its own Retry (a new request for that map), never a blank map with no word |
| `css/shell.css` | The shell's zones (one grid), the floating panels and their boxes, the right panel's one width (and its dragged width), the results' tab row, the phone sheet's "Change" line, the legend with the camera row under it, chat box, charts, rankings, the phone sheet |
| `js/ui/map-shows.js`, `css/map-shows.css` | The left panel's "3 Map", a card like 1 State and 2 Reforms, always open, the one layer control: "Colour by", a button that opens a list box (the shared `ListBox` of `js/ui/list-box.js`; each row: legend swatch, name and a one-line note; Homes added, What the law changes, Evidence coverage, Funnel stage, Sunny yard; one that does not apply here is greyed, cannot be picked, and its reason is the note; the arrows, Home and End move, Enter or Space picks, Esc closes and gives the focus back to the button, and a letter jumps to the next colour that starts with it), the "Show as" row (% of baseline, Per 1,000 homes, Number of homes), two switches (check boxes drawn as switches, `role="switch"`): **Districts** (greyed where it cannot be used, its reason the tooltip and a hidden description, so the panel keeps its height) and **Timeline** (`js/ui/projection.js`, off by default), the basemap check box and the sunny-yard day row; no line explains the section or says what the map shows (the button and the legend do); one layer at a time (a switch turned off goes back to the colour in the list), `layerOf` reads the existing signals. Also the camera row directly under the legend (zoom, fit, 2D / 3D, Show range, North up). See "The Map section" below The camera row's view buttons are "Tilted" (the default: the 2D map leans back 45°, `mapTilt` in `map-state.js`, kept for the tab), "2D" (flat) and "3D"; Ctrl-drag or a right-drag tilts and turns the map by hand. A "?" at the row's end replays the tool guide. |
| `js/ui/gap.js`, `css/gap.css` | The one "no number here" component: `Gap({kind, children, block, wait})` and `GapMark`; six kinds with one word and one mark each (Nothing picked, Unknown, Measured: none, Not applicable, Not in this build, Working). `Empty` and `Status` (`ui/bits.js`), the context panel's `ContextGap`, the legend's grey rows, the county table, the question box status and the transit "not shown" word all draw it; the map hatches counties with no data (`gap-hatch` layer in `ui/map.js`). See "No number here" below |
| `css/slides.css` | Slides view and its print rules (one slide per page). The slides bar has no ground of its own on a wide screen: `screens/slides.js` `barMode` measures it and, when both groups fit beside the top menu bar's pill, puts it in the pill's row (`is-up`; `is-compact` shows Read as page and Print as icons); otherwise it is a row under the bar (with a ground on a phone) |
| `js/main.js` | Imports the stylesheets, mounts the intro page (bare address), the shell (every mode) or the slides view |
| `js/ui/context-layer.js` | The "Sunny yard" context layer, offered while a county is open on the Answer: reads the state context reply into `contextView`, its legend (`ContextKey`, drawn by `MapLegend`) and hover card (`ContextHover`, drawn by `MapView`). See "Sunny yard" below |
| `js/ui/hover-ring.js`, `css/hover-ring.css` | The map's hover card as a circle (the "hover ring"), 248 px across, kept simple: the place's name, ONE number in large type and one plain line saying what it is, all text 14 px or more. No reform on: the homes expected there under current law ("homes expected in 2027–2031 under current law", the period read from the record's own name, `periodOf`); a reform on: the homes it adds there ("homes added by this reform in 2027–2031"), whatever the map shades; evidence coverage, a dial level and a funnel stage each give their one value the same way. "Not measured" and "No permit records" are the large words with one plain line; a county with a figure and no permit records gets a small note. The likely range and the class words stay in the county panel, the lists and the keyboard announcement. The ring is a gauge drawn from the map reply: with a reform on, the added homes as a share of the county's baseline on the three verdict classes (the reply's `thresholds`, ticks at the breaks, the P10 to P90 range as a thin inner arc); per 1,000 homes or homes added, the map's four classes filled up to the county's; evidence coverage, the checks met; no reform on, the county's rank by baseline homes; a dial level, the county's place on the map's dial shading with the benchmark ticked; not measured or no baseline, a dashed track. It sweeps in when it opens and morphs between counties (nothing moves under reduced motion). It sits beside the pointer, off the county's middle, clear of the panels and floating controls, and flips at the edges; a list row places it by the county's middle; on a phone it is a slim card under the top bar with a small ring, the name, and the number beside its line. The 3D column card (`ColumnRing`) uses the same simple card; the sunny-yard and district cards (`RingCard`) keep their range, class and caption lines. Drawing only (`aria-hidden`); the map's keyboard steps say the ring's meaning in words (`ringSentence`) Only one hover element is ever on screen: a funnel stage's tract or county value goes into this same circle (`funnelFace` in `ui/map-funnel.js`): the value at the stage shown and one plain line ("lots with room to build (step 2 of 4)"), the ring one part per stage. When the card opens on a new place, each digit of the large number rises into place and the ring sweeps in (about 300 ms; the text is final from the first frame; keyed by the place, so small moves never replay it; none under reduced motion). |
| `js/ui/shell.js` | The shell: the map that stays mounted, the zones, the free area it tells the map (`mapInsets`), the hover card, the county search handed to every left panel under the state chooser (`FindSlot`: "Find a county", `/` to jump there; a county found opens on the Answer, in its county section, and on Compare and Why in their county panel; while the district layer is on it is "Find my district"), the "Map" section handed to every left panel, folded, under the screen's own controls (`MapSectionSlot`) and the camera row under the legend (`ui/map-shows.js`), the right column (results, then the legend, then the camera row; `useKeyColumn`), the panels started at the top menu bar's own top edge on a wide screen, with a panel header that reaches under the bar keeping its words clear of it (`placeBar`, `--bar-clear`), picking a county (centred; Esc closes), Left / Right stepping through the counties by rank while the map has focus, the phone sheet, and the guided tour (mounted while `tourOpen` is true; on a phone it pulls the sheet up first; the first-visit offer is the top bar's, `js/ui/topbar.js`). Desktop grid: the left panel runs down to the question box. The right column stacks the results panel, then the legend (as wide as the panel; `useKeyColumn` measures it and sets `--keycol-h`, so the panel ends above it, open or folded), then the camera row, all flush with the 16 px right gutter (css/shell.css "The right column"). The map's free area ends at the right column's left edge (`useInsets`); a picked county is fitted into the free area too, so it stays in view when a panel folds or is dragged wider. Tab order: the left panel, the map, the right panel, the legend, the camera row. A screen change keeps the pressed result tab focused (ui/controls.js) and does not replay the panels' entrance (`data-entered`). The map's free area (`mapInsets`) carries the window's size too, so a resize or a browser zoom fits the state again (unless the reader has moved the map by hand). From 768 to 1099 px the key takes the phone's compact form. "Find a county" opens, on Enter, the county whose name is the text, else the first that starts with it, else the first that contains it, and says "No county matches" in a polite status otherwise |
| `js/ui/dock.js` | A side panel ("dock"): header (the title words only, no icon), scrolling body, fold into a box (icon, title, key number) with a size morph. The left dock is the shared left panel (`Controls` in ui/controls.js; its title is always "Controls" and its line names the state and the scenario; both panel titles use the Results headline's type, the sans face, bold, 20 px); the right dock's title is always "Results" (its line says what for: the state and period, the reform alone, the county picked). Under the right dock's header, while a reform is on, one row of tabs picks the result to read: **<the reforms on> · Why** (`ResultTabs` in ui/controls.js; the first tab is named by the reforms on, `answerTab`: one reform by its own name, "Accessory dwelling units" (its short name on a phone or when the name is long), two by their short names when they fit ("ADUs + Parking"), the five benchmarks "All five reforms", else "3 reforms together"; with no reform on there is no row, and the body is no tab panel; there is no Place tab: a county opens at the top of the results; Compare is no tab: `CompareButton` in ui/compare-menu.js, below). To a screen reader the row is a `role="tablist"` ("Results views"): two `role="tab"` links, the one in view `aria-selected` (and `aria-current="page"`), each `aria-controls` the right dock's body, which is the tab panel labelled by the selected tab. To the keyboard it is one Tab stop, on the tab in view (the first tab when no results screen is in view); Left / Right (round the ends), Home and End move the focus along the row without opening anything, and Enter or Space opens the tab the focus is on (each view is an engine run, so the arrows only move). Each tab is still a link to its view's address, so Back, a new browser tab and a shared link work. The tab opened with the keyboard keeps the focus across the screen change; on a phone the row stays at the top of the sheet. The Answer tab's address carries the county open on it (`c=`), and, pressed on Compare or Why, the county last opened on the Answer in this state (`lastCounty` in `store.js`; closing it on the Answer lets it go). Until the reader acts (`engaged` in `store.js`: a state, a reform, a result tab, or a county on the map or in the table) the right dock holds only `ResultsWait`: one line, "Pick a state on the left to see results" ("below" on a phone), with no numbers, header buttons or loading marks; an address that names a scenario (`s=`, `r=`, `a=` or `c=`, or a Compare, Reform or old Place address) opens with its results, on a fresh load and when it is followed inside the page (the `hashchange` listener in `screens/state.js`). The home page's "Open the tool" writes the state into the address, so it opens the State screen with that state's baseline results (no reform on), never "Pick a state"; a bare `#/state` with no scenario still waits. The right dock's left edge is `PanelGrip`, a focusable separator (`role="separator"`, `aria-valuenow` in px; Left / Right by 16 px, Shift by 64, Home / End; col-resize cursor; a pill grip): a drag or the keys set the panel's width (`panelSize` in `store.js`, kept for the browser tab), css/shell.css caps it so the map's free area stays at least `--map-min` (360 px), and a double-click or Enter gives the panel its own width back. The panel has one width: nothing widens it (a Look closer view's full detail opens under its short view, ui/preview.js `LookMore`). While it loads, the right dock's body keeps its height (`useHoldHeight`) and the Preview shows still card outlines (`Status` with `ghost`) at once; the line under "Results" keeps the period. The right dock's header is one row (`ResultActions`): Story (primary), then "Compare with other reforms" while a reform is on (`CompareButton` in ui/compare-menu.js: a small menu with "All reforms" and one box per other reform the state offers, then "Compare", which opens `#/compare/<ids>` for the reforms on plus the ones ticked; `#/compare` with no ids is every reform offered; the comparison reads saved results only, each benchmark alone from the five-reform run and each bill's own run, so no choice starts a run; its words fit whole at the panel's own width, and on a phone it is its icon), then the Share and export menu; a screen's own export items join the end of that menu (`more`: an open county's "Print / save PDF", which opens the full detail and "More detail", then prints the county alone); the county table opens from the results ("All counties (table)", `TableButton`). The fold glide starts from the panel's real box (`useMorph`). `ResultSummary`: state · scenario · likely range · middle, the engine text of the same run the screen reads (same cache key, no second request), through `Ticker`; in the right panel a zero-height sticky line (it takes no room, so nothing shifts) shown once the body has scrolled (on Why the row of jump links is the sticky line instead); on a phone it heads the sheet as a 72 px results peek while the sheet is down; pulled up, the peek is hidden (the answer card under it says the same, so the headline shows once), unless it holds the keyboard focus (css/layout.css). On a phone the sheet opens on the results with a compact header, two rows before the answer: "Results  <State> · <reforms>  Change" (`PhoneChange`, `phoneChange`: the Results title merged with the controls folded into one line; "Change" opens them, "Done" folds them, and while they are open the Results panel shows its own title below them), then the tabs (while a reform is on) with the results' actions at the row's end (`TabsRow`: Story, Compare, then Share and export; each a 44 px target; Story is its icon under 380 px). The Results heading stays in the right panel for screen readers. |
| `js/ui/state-chooser.js`, `css/state-chooser.css` | The state chooser in the left panel's "1 State": the US as squares beside the turning wheel (a listbox that scrolls and snaps one row at a time; the row in the violet band is the state in view; a scroll, Up / Down, Home / End pick after a short pause, Enter at once; a row or square press picks at once; the turn's aim logic keeps two quick key presses two rows). No faded bars over the names: where the browser supports scroll-driven animations each row tilts and dims a little away from the band (transform and opacity; none under reduced motion). Only the reader's own turn, key or press counts as a pick of the state already in view (`engaged`). Testland and the demo state are rows only while one is the state in view, or when the build has no real state |
| `css/legend.css` | The legend (`MapLegend` in `ui/map.js`): title "Legend" and its "i", one layer line, the classes as rows (swatch, word, range: the map reply's own labels), the special classes under a hairline; pending rows mirror the real rows so nothing shifts on load On a wide screen the legend starts folded into one 44 px bar (`LegendBar` in `ui/legend-bar.js`: "Legend", the lowest class word, one swatch per colour class and the highest class word, the map reply's own words; a key of its own shows its layer line instead), so the results above it get the right column's full height; the bar is a disclosure button (`aria-expanded`, `aria-controls` on the legend's region `map-legend-panel`), a press or Enter opens the legend and its "–" button (`legend-fold`) folds it back, the focus following; the choice lasts for the browser tab (`legendMin` in `store.js`; null until the reader picks, then a phone shows the legend's compact row). |
| `js/ui/charts.js` | Hand-written SVG charts: donut, bars, 100% stack, small range bar, sparkline, rank words, a step chart ("share of modeled draws with at least N", with each share's Monte Carlo standard error) and year columns with a likely-range whisker; each a figure with a spoken summary and a table twin. A chart's source line and method words sit behind "(i) About this chart" (`About`, a native disclosure). `ProfileChart` draws a place profile's `charts` entries |
| `js/ui/budget-target.js` | The budget-and-target panel (Compare screen, folded) and its demo path; see "Budget and target" below |
| `js/ui/alternatives.js` | `AlternativesButton({state, reform, title})` on the Reform headline (benchmarks only): one "Alternatives" button that opens a modal side sheet (native `<dialog>`, styles in `css/alternatives.css`) with the compact alternatives table; see "Alternatives at a glance" below |
| `js/lib/budget.js` | `gridLookup`, the browser twin of the server's budget-grid lookup (no interpolation), and `cellKey` |
| `js/ui/cycle.js` | The baseline housing-cycle preset (Low / Central / High) as three buttons; written into the link as `preset` |
| `js/ui/decision.js` | The decision view (Question, Answer, Where and why, What to change, Use it; one line and one visual each), the paired readouts ("How sure": share of modeled draws with at least N and its standard error, share of the baseline, the cost row), "What would narrow the range" (variance shares and the research-agenda sentence) and the binding-constraint card. Reads the run reply and the map reply's `decision` block; each part shows only when its data is there |
| `js/ui/county-table.js` | The county table (the map's twin, in State and Reform): baseline, homes added, per 1,000 homes, change, class and evidence coverage with its three checks; sortable |
| `js/ui/ask.js` | "Ask about this run": the chat box's frame (closed by default): the toggle with its "AI" badge (the same before and after the status reply, so nothing moves), the open box's height for the left panel, focus on open, Escape to close, and `contextOf` (the view on screen sent with each question). Its body is always the Ask assistant's chat (`js/ui/ask-chat.js`): no suggested questions and no rule-based answers |
| `js/ui/ask-chat.js` | The Ask assistant's chat panel (`ChatBody`, `useAssistant`, the `assistant` signal). Sends the question, the earlier turns of this chat (within the server's limits on turns and answer length) and the screen context (`contextOf`) to `POST /api/v1/ask` (the hosted site: `/api/ask`). Shows the answer as plain text (never HTML), chips for the screens and sources the answer's tool steps cite, "Explain more" under the last answer, "How it was answered" (each step in plain words, the run id, the model id), a note when the answer was cut short, plain-word errors with "Try again" where it helps and the wait in words, Stop (the question comes back) and Clear. Off or out of reach (the status says off, a 503 `ask_unavailable`, a 404 or 405, no connection, or a build that cannot ask: `CAN_ASK` in `js/lib/api.js`), it shows one line, "The assistant is not available right now.", and puts the question back in the text box so Enter tries again; no other answer. One line before the first question: "This tool keeps nothing. Your question, the screen you are on and the tool results go to an AI service (Anthropic). Not legal advice." (not shown in a build that cannot ask). The chat lives in a module signal: it survives a move between screens, is never stored, and a reload clears it |
| `js/lib/ask-links.js` | Pure helpers of the chat panel (no browser globals, so a test runs them in Node): links built only from the reply's steps (tool name and checked input to a screen of this page: a reform, Compare, the State screen, a place, a Methods & GitHub section; a data-source id to Methods & GitHub, Sources), document paths and unknown ids as plain text, unknown states, reforms and place codes dropped, never guessed; paragraphs, the history sent back, cut words and error words |
| `css/ask-chat.css` | The chat panel's extra styles (reuses `css/ask.css` for bubbles and the composer; colour tokens only) |
| `js/ui/bill-score.js`, `js/lib/bill-api.js`, `css/bill-score.css` | "Score a bill" ([method](../methods/bill_score.md)). A folded section under "Extra scenarios" in the State (and Compare) left panel: the bill text (an example bill or an address on an official legislature site, `POST /api/v1/bill/fetch`; or pasted text), "Propose levers" (`POST /api/v1/bill/propose`: the AI proposes, the server checks every quote word for word), one checkbox per checked lever with the bill's own words, what the engine runs, the number read from the quote and the labelled "AI note", the "Not checked" list (cannot run), and "Run the confirmed levers" (`POST /api/v1/bill/scenario`, then the State screen opens on the scenario, so the usual results, map and county table are the engine's). Two reforms that reach the same lots are named and nothing runs. The card `BillCard` heads the State screen's right panel while that scenario is on. The static site says "Live app only" and never asks the server; a live server without the AI key still reads official pages and says the AI part is off. Nothing is stored in the browser |
| `js/ui/ai-brief.js`, `css/ai-brief.css` | The AI draft of the hearing brief and story ([method](../methods/ai_brief.md)): a folded card below the State results, beside the link to the fixed-rule brief. "Write an AI draft" posts the scenario to `/ai-brief`; the page shows the checked draft, the count of numbers checked, the removed sentences with the numbers that failed, and the limit of the check. Not shown with the assistant setting off, on the static site, or without a model key |
| `js/lib/answers.js` | The run-id helpers the screens share (`runKey`, `runId`, `presetOf`, `BENCHMARKS`), and the old question box's resolver, the browser twin of `src/visionhousing/api/answers.py`; no screen asks the resolver now (kept, with its Node parity test, until after submission). Imports nothing, so a test runs it in Node |
| `js/content/answers.json` | The resolver's intent table, written from `assumptions/answers.yaml` by `uv run python -m visionhousing.api.answers` (a test checks they match); no screen reads it now |
| `css/ask.css` | The Ask box's styles: the toggle badge, transcript, bubbles, composer, send button and the "not available" line (colour tokens only) |
| `js/ui/law-changes.js` | "What this law changes" on the Reform screen (see "What this law changes" below): the `LawToggle` button (test id `law-toggle`; mounted in the Current law card, and the same layer is also in the "Map" section), the legend with the four answers and the value switch, the county card, the table twin, the "Read next" list and the "This rule changed here" form; `lawView` signal (on, `units` or `capacity`); fetches `law-changes` (live) or `data/ST/law_changes/KEY.json` (static) |
| `css/law-changes.css` | Its styles (colour tokens only; the swatches use the same tokens as the map classes) |
| `js/ui/topbar.js` | The top menu bar on every page (`SiteBar`: Home, Tool, Methods & GitHub), `tabHref` and `openTour` (the left panel's Show rows and Tour use them). See "Top menu bar" below On the tool's four screens the bar is tucked: a short dash (`bar-tab`) in a small rounded outline (`bar-ring`), the pill itself at opacity 0 in its usual box (so nothing under it moves); pointing at it (after an 80 ms pause, so passing by does not open it), keyboard focus on a link (Tab reaches them as before) or a tap on the dash opens it: the ring grows into the glass pill (eased width, height and colour), the dash fades and the links fade and slide in one after another; leaving closes it after 180 ms, in reverse. Esc closes a bar opened by the pointer or a tap without moving the pointer: the bar takes `is-hushed`, which keeps the hover from opening it again until the pointer leaves the bar and comes back; with the keyboard on one of its links, Esc sends the keyboard on to the page's main content (`#main`), which closes it too. The moves are switched on (`is-armed`) two frames after the bar tucks, so arriving on or leaving the tool is instant; reduced motion makes every change instant. The home page, Methods and the slides keep it open. Under the bar, on a person's first visit to the tool, the tour offer (`TourOffer` from `ui/tour.js`), drawn straight after the bar (`OFFER_DELAY` after the tool shows), so it is the next Tab stop after the bar's links. `openTour` starts the tool guide on the tool screen in view (from elsewhere it opens State first). |
| `js/lib/api.js` | The one data client: live back end or static files. `askStatus()` and `askChat(body, signal)` reach the Ask assistant's two addresses in the live build. A static build sends no request and reports the assistant off, unless it was built with the hosted assistant on (`ASK_HOSTED`: `VITE_ASK_HOSTED=on`, set by `vite.config.js` only for a static build with the assistant on and `hosted_ask: "on"` in `assumptions/static_site.yaml`); then it asks the site's own `/api/ask` (GET for the status, POST for a question). `CAN_ASK` says whether the build can ask at all; when it cannot, `askChat` sends nothing and answers `ask_unavailable`. Every request that runs the engine goes through `retrying`: the two posts (`run`, `compare`) and the engine GETs (`slowGet`, exported as `engineGet` for the screens that build their own address: summary, county, map, tracts, tract points, tract funnel, permit years, comparisons, validation, report card, plausibility, lever, districts, the ADU budget grid, the law changes). Each first waits for one of the page's places (`engineSlot`): at most `ENGINE_AT_ONCE` (4) engine requests from one page are open at once and the rest wait their turn in the order asked, because the back end runs 2 jobs and lets 4 more wait (`api/runner.py`) and one screen can ask for many at once (the run, its map, the tract funnel, the checks, the ranking, the tiny maps), so without it one page could fill the queue by itself. A reply past the back end's time limit (504) is asked for again `SLOW_RETRIES` (6) times, `RETRY_MS` (15 s) apart; while it waits, the request's retry number is published by its key (`slowKey`, read with `slowTry` / `onSlowTry`), so a screen can say "Still running — retrying (n of 6)" (`slowWords`) instead of only "Running…". A full run queue (503 `busy`, on a post or an engine GET) is asked again after the wait its `Retry-After` names (between 1 and 5 s, `busyWait`), at most `BUSY_RETRIES` (4) times; then the back end's own plain message is the error shown |
| `js/lib/data.js` | `useJson` / `useRun` / `useMap` hooks (with a small reply cache), `numberOf` (a run's "explain this number" payload) and the sources/assumptions lookups the Explain panel reads |
| `js/lib/exports.js` | CSV and brief downloads of the current scenario (made by the engine) |
| `js/lib/format.js` | Rounds raw API values that carry no text form (ledger, evidence, backtest) for display; never derives a number |
| `js/ui/map-state.js` | Signals the map's extra layers share: `mainMap` (the loaded main map), `view3d`, `showRange`, `bearing`, `mapZoom`, `hoveredTract`, `columnPoint`, `mapFunnel` (reform, stage, previewed stage), `districtView` (on, chamber, picked district), `dialView` (a policy dial level shown on the map, or null), `timelineView` (the timeline: on, and the year it shows) |
| `js/ui/columns.js` | The 3D view (see "The 3D view" below): footprints, column layers, the one-number animations, the camera, the column hover card and the legend's column patch; and a policy dial level on the map in 2D and 3D, with its chip and key (see "Dial levels on the map") Each county stands on its own outline (raised as its real shape, `fill-extrusion` on the county polygon), not on a square; tracts, which have points only, stay columns close in. Leaving 3D goes back to the 2D camera (tilted, or flat after "2D"). |
| `js/ui/map-motion.js`, `css/map-motion.css` | The map's state focus and motion (see "The state in focus and the map's motion" below): the state's outline built from the county outlines, the veil over everything outside it, the flight between states, the light-up, the class wave and its pulses |
| `js/ui/tract-layer.js`, `js/lib/tract-outlines.js`, `css/tract-layer.css` | A picked county's census tracts on the 2D map (see "Census tracts on the map"): the outline file read and decoded when the county is picked, each tract filled by its class in the scenario's tract reply (`TRACT_COLOURS` in `js/ui/map.js`, from `MAP_COLOURS`), the tract under the pointer in the one hover card (`tractHover`, `tractFace`) and the small "Tracts" key at the top of the legend column (`TractKey`). |
| `js/ui/map-funnel.js` | The funnel on the map: the stage selector (`MapFunnelSteps`, in the county panel and the Reform screen), the legend while it is on (`FunnelKey`) and the map layers and tract card (`MapFunnelLayer`) The selector says what the stages are in plain words ("<reform>: how a lot becomes a home", one line naming the checks in order, tabs "1 In scope", "2 Fits", "3 Pays off", "4 Permit", `stageName` from the reply's own stage words). There is no second hover card: while a stage shades the map, `funnelHover` tells the one hover circle (`ui/hover-ring.js`) the reply, the stage and the tract under the pointer, and the circle shows that place's value at the stage shown, with one plain line saying what it counts and which step it is (`funnelFace`, `stageLine`). |
| `js/ui/projection.js`, `css/projection.css` | The timeline (the "Timeline" switch in 3 Map; see "The Map section" below): `useTimeline` (loads the saved files only while it is on), `timelineClasses`, `timelineKey`, `timelineFace` and the time bar (`TimeBar`: Play / Pause, the year, the year columns, the slider) |
| `js/ui/years.js` | The timeline's past years: `usePermitYears` (the state's permit-years reply, only while the timeline is on), `pastCell`, `pastClasses`, `pastTotal` |
| `js/ui/districts-layer.js` | The district layer (see "The district view" below): `useDistrictsAvailable` (whether the "Map" section offers Districts; in the live app its probe waits until the main map has loaded, so it stays off the first paint), the stand-alone "Districts" button (not mounted), the House / Senate switch and key, the 2D fill and caveat hatch, the 3D district columns, the hover card and "Find my district" |
| `js/ui/district-panel.js` | The district panel and its one-page printed brief (`css/district-brief.css`, `css/district-print-page.css`) |
| `js/ui/list-box.js`, `css/list-box.css` | The panel's list box (`ListBox`, `Swatch`), used by "Colour by" in 3 Map: a button that names the choice in force (its swatch, its name, a chevron; `aria-haspopup="listbox"`, `aria-expanded`, `aria-controls`) and a list that opens under it, or over it when the panel has no room below, never past the panel's visible edge (`role="listbox"` with `aria-activedescendant`; rows `role="option"`, `aria-selected`, `aria-disabled` when greyed). Each row: a small swatch of the legend's own colour tokens, the name and one plain line; a check on the choice in force; a row that cannot be picked is greyed and its line gives the reason. Keys: Enter, Space or an arrow on the button opens it; in the list the arrows, Home, End, Page Up and Page Down move (skipping greyed rows), Enter or Space picks, Esc closes and gives the focus back to the button, Tab closes and moves on, a letter jumps to the next row that starts with it; a press elsewhere closes it. 44 px button and 52 px rows on a phone |
| `js/ui/limits.js`, `css/limits.css` | "What the model cannot tell you", short by default (`LimitsFold`), on Why's limits card, in the district panel and in each profile section's facts: the first limits (three; two in a profile section) as one-line bullets, each the limit's own short form (`shortLimit`: its first sentence, or the words before its first colon when that sentence is long), and a button "Show all limits (N)" (no separate "N more limits" line: the button counts them) drawn like Expand (`LookMore`), one size down. It opens every limit in full in place, each group with its title and count, the engine's words in its order; it then reads "Show fewer". `aria-expanded` and `aria-controls` (the full list is a region, in the page and `hidden` while folded, so search holds every word); the focus stays on the button, and folding from far down brings it back into view. No button when the short view already shows everything (measured: a bullet cut at its line's end needs it). On paper the full list prints, with no short view and no button. Nothing is typed: the short forms only cut the engine's words at a sentence end or a colon |
| `js/ui/county-panel.js` | The county panel: its numbers (`CountyNumbers`; `part` "rows" draws the list only, with the caller's `tail` rows, "more" the transit ladders and each reform alone), "Past accuracy" and "Local rules read" (`notes` of the county reply, each a closed fold; `title` puts them under a heading), each reform alone, the SVG tract map and tract table (in view, most homes first: the middle over the likely range). `useShowAll(items, n, noun)` gives a long list's first `n` rows and its "Show all N" button (a list only two rows longer shows whole); `FactBlock` is one block of facts under a short heading. Their look is `css/facts.css`: each block one card, label and value rows with the numbers right-aligned, small tables, a missing value in words in the quiet colour |
| `js/ui/panel.js` | `PanelHead` (a right-panel section title in the left panel's title style: a small grey number, then the name; `ANSWER_HEADS`: 1 Statewide, 2 Where, 3 Why, 4 How sure; the first is a plain heading, never a tab's or a button's word), `UnitLine` (under a headline: the record's label · the run's span · the glossary term "Units authorized by permits", its definition on focus and hover), tabs for the side panels (arrow keys move between tabs; a pill glides to the tab that is on, by transform only), `hoveredCounty` (the county pointed at on the map or in a list), `hoverPoint` (where the hover card sits; `js/ui/hover-ring.js` `useRingPlace` moves the card there), `focusClass` (the class picked in the legend) and `mapMeasure` (what the map shades) |
| `js/ui/actions.js` | The scenario's actions in one "Share and export" menu (`ShareMenu`, a WAI-ARIA menu button: Enter, Space or Down opens on the first item, Up on the last; arrows, Home / End move; Esc closes and returns focus; Tab leaves; it names the scenario it exports): Share link, Open slides (a real link; left out in the Slides view), Brief, Slides, Table, Hearing brief, then, after a separator, a screen's own items (`more`: an open county's "Print / save PDF"). On a phone the button and every item are 44 px targets. All of them, the decision view's "Use it" step and the question box use `viewScenario()`: the reform shown alone on Reform, the five benchmarks on Compare, the address's scenario elsewhere. Downloads are saved as `visionhousing-ST-<reforms>-seed0.<ext>` |
| `js/ui/motion.js` | Rolling digits from the old engine text to the new (`Ticker`), a fade-in of the final text (`countUp`; it never shows in-between values), the entry reveal (`useReveal`), height glides (`useHeightMorph`: it pins min-height in its keyframes and keeps the old height while the element is `aria-busy`) and short exits for panels; `useGrow` (scale from an origin, once), `useMorph`, `stagger` / `Stagger`, `useCrossfade`, `Skeleton({lines, height})`, `dur(name)` (reads a duration token) and `play()` (one Web Animation within the budgets below: at most `MAX_RUNNING` = 12 at once, none with reduced motion or a hidden tab, `will-change` only while running; `STAGGER_STEPS` caps a stagger at 8 steps). The text is always the engine's exact text; off with reduced motion |
| `css/motion.css` | Loaded by `@import` at the top of `tokens.css`: `.grow-x`, `.stagger-list > *` (the stagger container; `.stagger` is a single item that rises in), `.xfade`, `.mskel` (skeleton), the chart transitions (bars by transform, year columns 40 ms apart, donut and sparkline 520 ms, range bars), the 12-row and 8-step caps and the reduced-motion block |
| `js/ui/infographics.js`, `css/infographics.css` | The State Results tab's parts, top to bottom: `Headline` (range and middle through `Ticker`, the range bar growing from its P50 mark, the evidence chip fading in after), `PendingHead` (a skeleton of the headline's last height and the running line), `ReformBars` (each reform alone on one shared scale, as `js/ui/explain.js` `EachAlone` draws it: a band for the likely range and a dot for the middle, the range in words, each row's own "How we got this"; "Not measured" and a hatched empty track for a hidden reform, never a 0), `PackageSteps` (the engine's waterfall steps, 240 ms each), `GrossNet` (for a reform whose run has homes removed above zero: "Homes permitted", "After homes removed", "Homes removed" (hatched), the glossary's short words, the record's long name as the tooltip and the table row name), `YearColumns` (the package year by year, two or more reforms, 80 ms apart), `EvidenceSlot` (`data-slot="evidence"`, its height kept for the evidence strip) and `useTabFade` (a tab change cross-fades). Tokens `--dur-build`, `--dur-year-stagger`, `--evidence-slot-h` (0 ms under reduced motion) |
| `js/ui/explain.js`, `css/explain.css` | The Results column explained (see "How we got this" below): `RangeDot` (a slim likely-range bar: band P10 to P90, dot at the middle, on a scale the caller gives; it grows out of the dot, 420 ms, and glides to a new range), `DotKey`, `DotBand` / `EachAlone` (reforms on one shared scale, in the benchmark order), `Explainer` ("How we got this": closed by default, one open at a time, a height glide), `ReformChain`, `LazyReformChain`, `BaselineChain`, `PackageChain`, `ChangeChain`. Every figure and word is the run reply's, the baseline card's, the ledger's or the ranking check's |
| `css/compare.css`, `css/look.css` | The Compare screen's parts: the bars with short names and their key (a status tag on its own line; a bill whose run is on its way keeps its row; a reform not measured statewide listed apart, `is-apart`), the top two's split bar (the share of paired draws, filled by `useGrow`, a tick at 50%, the engine's `share_text` as its only number) and the flip points (`FlipPoints`). `look.css`: the Look closer views' headline, cards, points and their one "More detail" fold (Compare, and a county on the Answer); the county section itself (`.county-answer`) |
| `css/funnel.css` | The Reform funnel and tornado motion (`screens/reform.js`) and the map funnel's mini bars: bars build top to bottom (`--dur-funnel-stagger` 90 ms, at most 8 steps), the binding row's one flash (`--dur-flash` 600 ms), tornado bands growing from the centre tick (`--dur-tornado-stagger` 50 ms); all 0 under reduced motion; phone bars 28 px tall |
| `js/ui/spine.js` | The product spine on screen (see "The five answers on screen" below): `SpineStrip` (state · scenario · "frozen at" · run id, and the five answers with the page's step marked; no page shows it now), `NextQuestion` (the last line of every right panel), `EvidenceChip` (the one evidence-grade chip beside a headline number, from the map reply's `decision.coverage`), `SpineFold` (the closed Variants and Background sections) and `methodJump` (the Methods part to open on arrival). Styles in `css/spine.css` |
| `js/ui/current-law.js` | The Current law card (answer 1): `CurrentLawCard` on Reform's Decision tab regroups `LawToggle` and `ReadNext` (ui/law-changes.js), `StatusTable` (ui/tod-status.js), `ImplementationRows` (ui/implementation.js) and the state's bills as "did not pass (session ended 30 Nov 2026)" what-ifs (`BILL_STATUS` in content/reforms.js); `CurrentLawNote` is the short closed form in State's left panel |
| `scripts/word-check.mjs` | The word check: reads every web/js file (not the county shapes, not answers.json) and fails on a word the glossary retires (`RETIRED` in content/glossary.js) or a "Soon" placeholder. Run by `tests/test_word_check.py` and `make docs` |
| `js/ui/tour.js` | The tool guide (`Tour({steps, onClose, ctx})`, mounted by `shell.js` while `tourOpen` is true; `useGuide` in `shell.js` is its host). `TOUR_STEPS`: Controls, 1 State, 2 Reforms, 3 Map, the map and its circle, Results, the drag edge (wide screens only, `stepsFor`) and Story and share; one plain line each, no numbers. Each step dims the page, lights up its part and may act on the tool (`enter(ctx)`: a reform switched on where none is, the results opened, the top county pointed at so its circle shows, the phone sheet lowered for the map). When the guide ends (Done, Skip, Esc) the tool goes back exactly as it was: the address (screen, state, reforms), whether the results were open, whether the full detail was open, the sheet. It never starts by itself: on a person's first visit to the tool, `TourOffer` (put just under the top bar by `topbar.js`) asks "New here? Take a 1-minute tour" with Start tour, No thanks and a close button. The offer is a small non-modal dialog (`role="dialog"`, `aria-modal="false"`), named by its line, which is announced (`role="status"`) when it comes in. It never takes the focus: it is the next Tab stop after the top bar. Esc means No thanks, inside it and anywhere Esc means nothing else (not in a text box, a menu, a list box or another dialog). When it goes, the keyboard returns to where it was before it entered the offer (else to the map's guide button), never lost on the page; Start tour hands it to the guide. It slides in and out (at once with reduced motion). The answer is kept (`vh.tour.offer.v1` in localStorage, inside try/catch), so it is asked once, and it is not asked where the tour was seen (`offerFirstVisit`; never in an automated browser unless the address says `tour=offer`). `tour=1` in the address starts the guide itself, once (`tourAsked` in `store.js` takes either flag out of the address before the router reads it). The "?" by the map buttons and the left panel's Tour start it at any time. Back / Next / Skip, Enter or Right next, Left back, Esc closes; focus stays in the card and goes back on close; no animation with reduced motion; the card never covers its spotlight: it goes below, above, right or left, whichever side fits, the spotlight and the card glide together only while the card keeps its side and jump when it changes side (`tour--jump`), and the part is measured again every frame for a short while after each step (`SETTLE_MS`) and whenever it, the phone sheet or the card changes size; the seen flag is `vh.tour.seen.v1` in localStorage (inside try/catch) |
| `js/ui/slide-face.js` | One slide's face, shared by the Slides view, the story and the live Brief preview. `stampFor(run, sc)`, `stampText` ("Frozen <as of> · Code … · Data … · Assumptions …"), `stampLine` (scenario and state · stampText · Run <short id>), and `useEntry` (the big range fades and rises, each chart band grows from its middle mark, sentences fade in `--dur-line` apart, at most 5; all through `play()`; a slide seen before is not replayed) |
| `js/ui/tod-status.js` | The transit status of a TOD run, as the server writes it in the run reply's `status_views` (`api/status_view.py`; see "Transit status" below): `statusView` / `hiddenView` / `partialView`, `HiddenRange` (in place of a hidden statewide range: the hidden word, the measured contribution, the completeness label), `PartialLabel` (beside a shown but partial range), `PackageNotes` (under a package total), `WalkNote` (the no-walkshed note), `Ladder` (one area's ladder: discovered, legal, coverage, headway, peak headway, feasible) and `StatusTable` (the Reform screen's card: the state's ladder and every county as a compact table); styles in `css/tod-status.css` |
| `js/ui/brief.js` | The brief preview (`BriefPreview`) and its fold (`BriefFold`, "Preview the slides of this view", drawn when opened): the scenario's slides as small live cards that open the Slides view. It sits at the end of Results (State) and under the decision view's "Use it" step (Reform) |
| `js/ui/dials.js`, `js/ui/comparisons.js` | The policy dial and the four comparison cards, with the folded section that loads them on demand (see "Policy dials and comparisons"); styles in `css/comparisons.css` |
| `js/ui/extras.js` | The extra scenarios (`kind: "extra"` in `GET /reforms`): `useCatalog(state)` (the engine's titles and descriptions from `GET /reforms` and `GET /scenarios`, and `blockers(id, on)`: the switched-on reforms whose family the scenario `excludes`, or that exclude it; the back end refuses such a package), `overlapReason` ("Not with ...: they reach the same lots or projects."), the folded "Extra scenarios" switch group under the benchmarks (State; Reform has the same group of pills), `OutsideCount` (adaptive reuse's `conversion_homes` record under "Outside the permit count", with the engine's name and range) and `RecordsCard` (every `reform_results.KEY.records.*` number of the explanation). Static site: an extra whose run is not in the state's index shows the one local-app line (`LOCAL_LINE`). Defaults (switches on, "All five reforms", Compare, the package, the tour) stay on the benchmarks |
| `js/ui/static-note.js` | The static-site notes (not exported yet; custom assumptions need the local app), and the local app's first-run note: a state with no built pack opens the first built state, else Testland, and says so (`fallbackState`) |
| `js/state/codec.js` | Reads and writes the scenario in the address (pure, no browser globals) |
| `js/state/store.js` | Signals for the route and scenario; navigation; the toast; `needsReform` (Compare and Why need a reform on: with none on, the router sends `#/compare` and `#/reform/<id>` to the Answer, and switching the last reform off there opens the Answer); `engaged` (whether the reader has asked for results yet); `lastCounty` (the county last opened on the Answer, with its state, which the Answer tab opens on from Compare or Why); `openCounty`, `showCounty()`, `closeCounty()` (the county open on the Answer, `c=` in the address; the old `#/place/<geoid>` address is sent on to it by the router); `tourOpen` and `startTour()` (switches ADU on when nothing is on, then opens the tour); layout `prefs` (localStorage) and `callAttention` (draws the eye to a card) |
| `js/content/*.js` | Words only: reform names and groups by engine key (benchmarks `adu`, `missing_middle`, `tod`, `parking`, `fees`; bills `pa_hb2186`, `pa_sb1346`; extras `transit_zoning_funded_infrastructure`, `commercial_land_housing`, `adaptive_reuse`, `starter_home_lots`, `fee_deferral_with_affordability`, so a shared link keeps them), state names (plus Testland, `s=TL`), glossary, and the reader of the engine's slide spec |
| `js/ui/*.js` | Scenario actions, popovers (glossary and Explain), map, small parts, icons |
| `js/screens/*.js` | Each mode's two panels (State: the Answer tab; Compare; Reform: the Why tab, short by default with one row of jump links, Decision · Drivers and limits, then Steps · Evidence · Full detail under the same Expand as Compare (a jump link to one of those opens Expand); the likely range is said once in the short view and the numbers with their sources sit in Full detail; `place.js`: the Answer's county section, `CountyAnswer`, heading the State screen's results while a county is open (`c=`; "Find a county" at the top of the left panel, the map, the lists and the keys open it; "Print / save PDF" is an item of the Share and export menu; its census tracts are drawn on the map, `js/ui/tract-layer.js`, and an older link to a tract opens its county): "Back to <state>" and a close button, one headline (`PlaceResult`: what it is and for which years, "Homes permitted under current law, 2027–2031" with nothing on, its likely range in large type as a number button, its middle under it, a tiny map of where it is) and at most four facts (`CountyFacts`: nothing on, the rank and the first fact of the homes, permits and people sections, each with its source as its tooltip; reforms on, the baseline, the change and the rank), with no notes; then Expand, closed: each reform alone, "Your district" (the House and Senate districts that cover it, from the exported district replies), whether the rule is in force (one benchmark reform on), the other key figures, "Background facts", its tracts' homes added (`CountyTracts`), its notes and the profile), the Methods & GitHub page (`method.js`, a plain document), the intro page and the Slides view. The tour button sits in the left panel's foot (ui/controls.js) and "Take the tour" beside "Open the tool" on the intro page (`intro.js`, through `onTour` from `main.js`). The intro page is plain and has few words. The first screen is words only, one window tall: the title and the two buttons, shown at once with no opening animation, nothing else (no other line, no card). Below it, four plain parts with lots of white space: the engine's three headline figures for a picked state (one heading, one line saying live engine or saved runs, the state picker; short labels, the engine's full label is each label's tooltip), "How it works" (three numbered one-line steps and the trust line "No AI in the estimate"), and the closing "Open the tool" button. "Open the tool" is a link to the State screen with the scenario's state in the address (`OpenLink`), so the tool opens on that state's baseline results, never on "Pick a state". Methods & GitHub and the county map are not on the home page: both are on the Methods & GitHub screen (`#/method?...`), and the old address `#method` opens that screen. The hero has no opening animation; a small mouse at the bottom means "scroll" until the first scroll; each section glides in once (blur, fade and a small move) as it reaches the screen; nothing holds the scroll. Reduced motion shows every final state at once. Its styles (`css/intro.css`) sit under `.intro` and do not touch the tool's tokens. On the static site the left panel greys a reform switch whose press would make a mix the export did not save, with the reason as its tooltip and description (`useUnsaved` in `ui/controls.js`, from `canShow`) |

The county atlas, *Every county* (`js/ui/county-atlas.js` with `simple`, `css/county-atlas.css`; on the Methods & GitHub page under the *County model check* card, drawn once that part's Details fold opens) and the *County model check* card (`js/ui/county-model-card.js`) read the national county model through `countyModel()` in `lib/api.js`: live `GET /context/county-model`, static `US/county_model.json`. The static reader asks for that file only when the build held it (Vite lists it at build time with `import.meta.glob`, keys only) and `states.json` lists a real state, so a site without it never gets a "not found" answer. A reply with `status: "not_built"` gives "The county model is not in this build yet." and no number. The atlas loads the county outlines (`js/content/us-counties.json`, a lazily loaded chunk) and the reply only when its part is open and it nears the screen. It decodes the outlines once into one path per county and draws them on two canvases that cross-fade by opacity, plus a top canvas for the pointed or picked county. A box grid with `isPointInPath` finds the county under the pointer. Colours are CSS custom properties read when a view is drawn. Four views: likely permits, growth type, past miss and held out. Classes come from the server's breaks, and values are printed as the server rounded them. The county table (one state, sortable, a button per row) is the keyboard and screen-reader path. The card prints the `beside` block, the verdict and coverage sentences, the four model rows of the picked hold-out (with the ranges as first registered), the coefficient and importance sentences, and the limits. Checked by `tests/e2e/test_county_atlas.py`.

The Methods & GitHub page (`#/method`, `MethodPage` in `screens/method.js`, `css/method-page.css`; the top bar's third link) is a plain scrolling document, not a map screen: no map, no panels (the shell does not mount for it; when it was mounted before, it stays hidden, so going back to the tool needs no new map). It runs edge to edge with the tool's side gutter (16 px; 24 px from 768 px; 40 px from 1280 px) on the site's warm canvas with the wash at the top: a large title, one line and a dark "View the code on GitHub" button (new tab); then what we do, in plain words for an everyday reader (`ABOUT`): four calm cards, two by two from 900 px, Data we use, Methods, Baseline, and Model and techniques, each three to six short bullets summarised from the repository's documents (no numbers) and one link to the document that holds the detail (DATA_PROVENANCE.md, the Model and Assumptions Overview, the Technical Appendix's baseline section, the Technical Appendix). No run strip and no steps bar sit on top. Under a hairline, "The full detail" for the state in view: the contents as a row of pills (buttons, since the address hash holds the route; on a phone one row that scrolls sideways inside itself), with "Open all details" at its end (kept for the browser tab in sessionStorage, `visionhousing.method.details`). Then a grid of cards: 3 columns from 1100 px, 2 from 700 px, 1 on a phone. "How the numbers are made" comes first (one key number; the bars behind "Details"), then one card per part (`SECTIONS`: the back-test, the baseline card, the county model check, take-up, the confidence signals, the sparse-data test, the rule contest, error by kind of place, the sources, the data report card, the ledger with its search, the glossary with its filter, the downloads). Each card shows a short heading, one plain line and at most three short bullets (words only, written in `SECTIONS`); the full part (its tables, long text and source lists, every number the engine's own) is behind a "Details" fold, closed by default. A pill opens its part's fold and jumps to it; an open card spans the whole row so its tables keep their width; the fold opens at once (no glide). The part's own title inside the fold is kept for screen readers only. "How the numbers are made" leads with the rules from `contestView` (the validation reply's `contest_view`): plain names, the contest's typical miss with the server's text, the rule in use, and the server's sentence when that rule is not the lowest. The data report card shows one compact block per input (name, then status, tier, edition and coverage on one line, then its limits).

The Methods & GitHub page's *Baseline rule contest* card reads `baselineContest`, `baselineStress` and `baselineSurges`: every rule's typical miss, typical error, coverage and range width (the winner marked, the pre-stated choosing rule behind "About"), the slump and boom stress ranges with their sentences, and the surge-year note. These scores carry no text form, so they are only rounded for display (`lib/format.js`).

The Methods & GitHub page's *Error by kind of place* card reads `by_place` from the validation reply: the rule-written findings, a table by grouping (small groups tagged "few cases"), and the county error key (`palette`: the diverging `--div-1`..`--div-5` tokens, blue where the baseline ran low, red where it ran high). A button opens the county error table with each county's class. (The page has no map; the shell's back-test shading is no longer used.)
| `css/place-print.css` | US Letter portrait page for printing an open county alone (no map, no controls, no state results); added once and switched on (media `print`) only while a county is open on the Answer, off (`not all`) after, never removed, so its request is never cancelled |

## The five answers on screen (`js/ui/spine.js`, `js/ui/current-law.js`)

The whole tool is one question with five answers: the
question, the answer, where and why, how sure, use it. The web side makes that shape visible
without making any number:

- **Which run.** On the tool's screens nothing sits over the map: the left panel's line names
  the state and the scenario, its "Show" marks the view, and its foot prints `frozen at
  <as-of>` and the run id (ui/controls.js). **The strip** (`SpineStrip`; no page shows it now, the Methods
  page included, which is read rather than worked): `State · scenario · frozen at <as-of> ·
  run <id>` plus the five answers as steps. The as-of date is `asOf(run)`; the run id is
  `runId(run, runKey(...))` from lib/answers.js, the same string the Ask box and the exports
  print, shortened with `shortRun`. The strip reads the run with the same `useRun` key as the
  screen, so it makes no second request. Each screen marks one step (`SCREEN_ANSWER`: State
  answer, Reform where and why, Compare and Methods how sure); each step links to
  its owner; "Use it" opens the right panel's Share and export menu. Phone: one line, the
  marked step only.
- **Next question** (`NextQuestion`, rendered by `Dock` at the end of every right panel and at
  the end of the Methods page): State → Reform → Methods → State (`nextOf`).
- **One grade per number** (`EvidenceChip`): beside the headline range on State (results and
  preview), Reform (headline and preview) and the Decision view's answer. It prints the map
  reply's `decision.coverage` as it comes (`decision.coverage.grade` when the payload has one,
  else each class word with its county count) and links to the Methods page's Evidence grade
  part (`methodJump`).
- **Current law card** (`CurrentLawCard`, Reform's Decision tab): the existing law-changes
  toggle and read-next list, the transit status table, the implementation rows and the bills
  as what-ifs, in one card. State's left panel has the short closed `CurrentLawNote`.
- **Variants** (`Variants` in screens/reform.js, a closed `SpineFold` tagged "never the
  headline"): Alternatives, the "How much reform?" dial (moved from the left panel), Budget and
  target (ADU) and an extra scenario's records. State's "More scenarios" fold is titled
  "Variants · More scenarios" with the same tag.
- **Methods order** (`SECTIONS` in screens/method.js, each with a `group`): evidence grade →
  back-test → what is judgement → what would flip it → second opinions, then sources, glossary,
  downloads.
- **Background drawer** (`Background` in screens/place.js): "Background facts (not in the
  estimate)", a closed `SpineFold` at the end of the Answer (the state's) and at the end of an
  open county's "More detail" (the county's) that holds the
  state context (sun and shade, migration, patterns, ...). Off the default path and the tour.
- **One vocabulary**: likely range, middle, homes added, baseline, current law, evidence grade.
  `GLOSSARY` defines them; `RETIRED` lists the old synonyms; `scripts/word-check.mjs` fails on
  them.
- **No placeholders**: every static-site gap that cannot run shows one line, `LOCAL_LINE` in
  lib/api.js ("Runs in the local app only (make app); not on this public site."); the older
  constant names (`LOCAL_ONLY`, `CARD_LOCAL_ONLY`, `COMPARISONS_LOCAL_ONLY`, ...) are aliases of it.

Tests: `tests/e2e/test_spine.py` (strip, Next question, chip, Methods order, Current law,
Variants, Background drawer, phone), `tests/e2e/test_tour.py` (every step of `TOUR_STEPS`), and
`tests/test_word_check.py`.

## Routes and the scenario in the address

`#/state`, `#/reform/<id>`, `#/compare`, `#/method`, `#/slides`,
each followed by the scenario; `c=<county or tract code>` on `#/state` opens that county on the
Answer (the code must be 5 or 11 digits, else it is dropped). The old `#/place/<code>` address
opens `#/state?…&c=<code>` (and `#/place` the Answer), so old links keep working:

```
#/reform/adu?v=1&s=PA&r=adu,fees&a=adu.takeup~h
```

| Key | Meaning | Rule |
|---|---|---|
| `v` | codec version | must be `1`; any other version falls back to the defaults |
| `s` | state | a known two-letter code |
| `r` | reforms on | known engine ids only, written in a fixed order, at most 8. The old id `middle` is read as `missing_middle`, so earlier links still work |
| `a` | assumption overrides | `ledger.id~l/c/h` or a plain decimal; at most 40; key ≤ 64 characters |
| `preset` | baseline housing cycle | `low` (weak) or `high` (strong); `central` (typical) is the default and is not written. Sent as `preset` in the run body and the query (`runBody`, `scenarioQuery`); the static site holds only the default, so another value is a custom scenario there. Chosen with `CycleChoice` (`js/ui/cycle.js`, at the top of the Assumptions card in the closed Advanced fold of the Why tab's left panel) |
| `c` | county open on the Answer | `#/state` only: a 5-digit county or 11-digit tract code; not part of the scenario (nothing is run for it); a bad code is dropped and said |
| `p` | retired view preset | no longer written; an older link that has it opens the same view, and the link note says it was left out |

The whole query may be at most 2,000 characters. Anything unknown or out of bounds is dropped,
never guessed, and never silently: the router keeps what the decoder dropped (`linkDropped` in
`js/state/store.js`) and the link note (`js/ui/static-note.js`) lists it in plain words ("unknown
link version 9", "reform xyz", "view preset (no longer used …)"). On the static site a custom
scenario (changed assumptions, or a mix of reforms the export did not save) gets its own status,
"Custom scenario, not on this site", with no number shown and a button that switches to the
default assumptions; nothing falls back to the default run by itself. Switching a reform replaces the history entry; moving between screens adds one,
so Back works as people expect. **Share link** copies the address, which is the whole scenario.

## Interface rules it follows

- One top menu bar on every page (Home, Tool, Methods & GitHub). Under it one map
  fills the screen and stays mounted across modes. **Every input is in the left panel** (1 State
  with the county search, 2 Reforms, 3 Map, the folded More and, on
  Why, the folded Advanced, and a foot with the run and the tour) and **every result is in the right panel**, which picks the result
  to read with one row of tabs while a reform is on (the reforms on, by name, then Why, whose
  own controls head it), with "Compare with other reforms" beside Story;
  the question box sits under the left panel, and the legend sits under the right panel,
  in the same column, with the camera row directly under it. They sit in fixed zones of one grid (`.hud` in `css/shell.css`), so they never
  overlap (the browser tests check this at 1440 x 900, 1366 x 768, 1280 x 720 and on phones,
  and that no text box, list box or slider sits in a right panel and no result card in a left
  one). A folded panel makes its column narrower;
  the shell measures the free area and the map fits the state inside it, while a picked county
  is framed with equal padding on both sides, so it sits at the true middle of the screen. Under
  768 px the panels become one bottom sheet that opens on the results, the controls folded behind
  its "Change" line (one row with the Results title), the tabs with Story and Share at their end.
- The scenario's actions travel with the results (`js/ui/actions.js`): one **Share and export**
  menu (Share link, Open slides, Brief PDF, Slides PDF, Table CSV, Hearing brief PDF) sits in the
  right panel's header in every mode, and in the Slides toolbar (without Open slides).
- Controls follow one model. The scenario (state, reforms, assumption changes) lives in the
  address and is written with `replaceState`, so toggles never flood Back. Layout choices (which
  panels are folded into boxes, whether the question box is open) are this browser's own:
  `prefs` in `store.js`, kept in localStorage, never in the address; whether a Look
  closer view's full detail is open (`lookMore`) and the right panel's dragged width (`panelSize`) last for the browser tab (sessionStorage). Picking and pointing (the open county, the county under
  the pointer, the class picked in the legend) are per visit and drive the map and the panels
  through signals (`hoveredCounty`, `hoverPoint`, `focusClass`). Esc closes what was opened last
  (a popover or menu first, then the county panel).
- One primary (filled) button per card. Every button shows its label; icons are decorative.
- **No typed numbers.** Every number is the engine's own text (`shown`) from the reply the screen
  loaded. The browser tests compare each screen with the API reply for the same scenario. While a
  reply loads, the panel says so in plain words; a value that is missing shows "—".
- **A new state clears the old numbers.** A reply loaded for another state is dropped the moment
  the state changes (`useJson`'s `keep` in `js/lib/data.js`; `useRun` and `useMap` pass the
  state), so the old range and sentence never sit under the new state's heading: the panels show
  their loading state until the new run arrives. Within one state the last reply stays while the
  next loads, so changed digits can roll.
- **Popovers sit above the panels.** The glossary and Explain panels are drawn in a layer at the
  end of the page (`createPortal` in `js/ui/popover.js`): the side panels are glass cards whose
  blur and transforms would otherwise offset or clip a panel placed in window coordinates. Tab on
  an open button moves into the panel and back out to the next control.
- **Decision view variation.** "Try it at its high value" keeps naming the input it moved while
  the variation is on (`triedLever` in `js/ui/decision.js`; the varied run may rank another input
  first), the headline says "Assumption changed: <input> at its high value", and "Back to the
  benchmark" removes exactly that change.
- **Explain this number.** Every number is a button (`Num`) that opens the engine's explanation:
  what it is, its likely range, formula, inputs, assumptions (with labels) and sources. A source
  with a web address is a link (`SourceLink` in `js/ui/popover.js`) that opens the source site in
  a new tab (`rel="noopener noreferrer"`), marked by an arrow and the screen-reader words "opens
  source site in a new tab"; the Method screen's ledger table and its Sources table (the
  publisher's terms) use the same link.
- Glossary words and **Explain** open popovers by click, Enter or Space (not hover-only); Esc
  closes them and returns focus.
- Keyboard: every control is reachable with Tab and has a visible focus ring. Tab follows the
  screen, not the page source: the top menu bar, the left panel (the reforms, the state list,
  the search, the "Map" section, 4 Why, More, Advanced), the map (its ring is drawn inside the canvas), the timeline's bar when it shows, the right panel, the legend, the camera row, then the question box (`ZONES` in `shell.js`);
  Shift+Tab goes back the same way (`useZoneTab` in `shell.js`; phones keep the page order).
  On the map, Left / Right step through the counties by rank and a hidden status line names the
  county and its likely range (the engine's text); Enter opens it. The Share and export menu moves
  with the arrow keys. The Results tabs are one Tab stop: Left / Right, Home / End move along
  them and Enter or Space opens one (see `js/ui/dock.js` in Files). The first-visit tour offer is
  the next Tab stop after the top bar and never takes the focus; Esc answers it "No thanks" and
  the keyboard goes back where it was. On the tool, Esc closes the tucked top bar (`is-hushed`;
  see "Top menu bar"). "Show less" at the end of a full detail puts the keyboard back on its
  Expand button. The slides move with Left / Right, Home / End; Esc closes them. Play on the
  timeline's bar and on the map funnel pauses with Space or Enter on the button; any other key or
  press stops it.
- Screen readers: one polite live region per screen (the lead number), not one per number; the
  timeline's slider says its year (and the model, in a model year) through `aria-valuetext`.
- Phones: every control in the panels, the sheet and the legend is at least 44 x 44 px (inline
  words and numbers in a sentence keep their line). The top menu bar shows short labels (Home,
  Tool, Methods); the sheet holds the left panel first (the same order as on a wide
  screen), then the results, and the "Map" section is in it with the other controls; the panels are parts of the sheet (no
  card inside it), and the legend is one row of classes with its "i". The sheet's handle can be
  tapped or dragged (it follows the finger; let go above or below and it settles open or
  closed); keyboard focus that moves into the closed sheet pulls it up. At rest the sheet sits on
  the screen's foot; pulled up, it grows over the legend and the camera row until its top rests
  64 px from the screen's top, just under the top bar, with its foot still on the screen's foot
  on every phone height (css/layout.css, css/shell.css `.hud.sheet-up`), so nothing is pushed
  below the screen, the end of the results can always be scrolled to, and the map and the legend
  never move while it moves. While it is up the results peek is hidden (see `js/ui/dock.js`).
- Colour: one accent (violet), warm greys, and one six-step sequential map ramp whose
  lightness rises steadily, so it reads in grey and for colour-blind readers. "No data" and
  "Not modelled" are grey. Text pairs meet WCAG AA (body text 18.4:1, muted text 10.0:1, quiet
  text 7.1:1, accent 5.7:1 on white; on the plain panel grey 17.0:1, 9.0:1, 6.4:1 and 5.1:1). A dimmed state
  (the classes not picked in the legend, a panel waiting for a newer run) fades the swatch or
  keeps muted text at 4.5:1 or more.
- Motion is short and is switched off when the reader asks for reduced motion. When the
  scenario changes, the digits that changed roll to the new value over the engine's exact text
  (the text itself is final from the first frame), with a short glow on what changed; range bars draw in and slide. Hovering or focusing a
  range bar shows its P10 / P50 / P90 text. Pages and cards rise in; the map's cards slide in
  from their side; tab panels slide in from the side of the tab pressed. While a reply loads,
  grey skeleton bars hold its place under a line that says what is loading; while a newer run is
  on its way, the old numbers stay, faded, with a thin loading bar in the panel header.
- **Motion rules** (every interface part follows them; the browser tests check them):
  - A number is never animated through values the engine did not send. The element's text is
    the engine's final text from the first frame. Changed digits may roll from the previous
    engine text to the new one with `Ticker`; a first appearance fades and rises. Nothing counts
    up.
  - Durations and curves come from the tokens in `css/tokens.css` (`--dur-fast`, `--dur`,
    `--dur-slow`, `--dur-tab`, `--dur-panel`, `--dur-fold`, `--dur-exit`, `--dur-bar`, the
    stagger, fade-in and shimmer tokens, `--ease`, `--ease-out`) and from `SPRING.panel`,
    `SPRING.fold`, `SPRING.out` in `js/ui/motion.js`. A part that needs a new duration adds a
    token (as `css/infographics.css`, `css/funnel.css` and `css/slides.css` do); every duration
    token is 0 under reduced motion.
  - Only `transform`, `opacity` and SVG stroke properties animate. Height changes only through
    `useHeightMorph`. Never `width`, `left`, `top` or `margin`.
  - No layout shift: at most 0.02 cumulative layout shift during a scenario change. Skeletons
    keep the height of what will land (96 px in the panels, the phone peek 72 px, the evidence
    slot its own height).
  - Budgets: at most 12 elements animate at once; a stagger stops after 8 steps; nothing
    animates while the tab is hidden; `will-change` only while animating (`play()` enforces
    all four).
  - Reduced motion (`prefers-reduced-motion: reduce`): every helper shows the final state at
    once, animation and transition delays are zero too, and no animation is left running 100 ms
    after a scenario change.
  - Phone (390 x 844, 4x CPU throttle): no long task over 100 ms starts within 50 ms of an
    animation start (the static site unpacks a saved run in slices for this,
    `unpackInSlices` in `js/lib/api.js`); tap targets stay 44 px or more.
  - Accessibility: `aria-live="polite"` only on the headline; decorative layers are
    `aria-hidden`; focus never moves because something animated; every chart keeps its table
    twin.
- The map (`js/ui/map.js`): the key floats at the top, never at the bottom, and the state is
  fitted under it. Pointing raises a county (white glow, accent outline) and shows the round
  hover card (`js/ui/hover-ring.js`) beside the pointer (or by the county's middle when a list
  row is pointed at); its ring sweeps in and morphs from county to county. Clicking ripples a
  ring, dims the rest of the state and eases the view to the county. Counties whose class changes
  fill in as a west-to-east wave (a `k` feature state per county runs from faint to full). None of
  this changes a colour or a number: the colours are the engine's classes from the first frame.

## Side panels

The State screen's **Results** card and the Reform screen's side column are tabbed panels
(`js/ui/panel.js`; Left / Right / Home / End move between tabs). The Results card folds away with
its arrow button (remembered in this browser). Its header stays fixed above the scrolling tabs.
The reforms are switched in the left panel's **2 Reforms**; in the Results tab each verdict
opens to say why, with a link to that reform's funnel and drivers. With no reform on, Results lists the five benchmarks as five rows
(`FiveChooser` in `screens/state.js`), each with its likely range alone from the server's ranking
check (`comparisons?part=ranking`, `ranking.benchmark.ranges`, the records the Compare screen's
ranking card shows); one press switches it on; a reform not measured statewide says so with the
gap component.

The State screen has three tabs and the Reform screen four (they had five and six; nothing was
dropped, only regrouped):

| Tab | State screen | Reform screen |
|---|---|---|
| Decision | — | The decision view (its step 5 "Use it" ends with the folded brief preview), then "How sure" (paired readouts and the cost row) |
| Results | In the four numbered parts: 1 The answer (the headline with its range bar, unit line and grade chip, the sentence, each reform alone as bars, how the package adds up, homes permitted and after homes removed, the package by year); 2 Where (the top three counties); 3 Why (with one reform on, the decision view); 4 How sure (the evidence slot, the key figures, the baseline card, the verdicts); at the end the folded brief preview | (the left column) |
| Counties | The ten counties that gain most (middle estimate), with range bars. Pointing at a row outlines the county on the map; pointing at the map lights the row and names the county over the map | — |
| Why and limits | Drivers: a reform alone, its top drivers (asks for the drivers run when opened); several, how the package adds up, with links. Then what the model cannot tell you, in folding groups | The sensitivity tornado (pointing at a driver dims the others), "What would narrow the range", then what the model cannot tell you, short by default (three one-line bullets and "Show all limits (N)", `js/ui/limits.js`) |
| Assumptions | — | The ledger entries with Low / Central / High / Custom |
| Evidence | — | Places where a similar rule was tried |

The brief preview cards are the same slides as the Slides view (`js/ui/slide-face.js`), drawn small.
They follow the scenario. As each card scrolls into view its numbers fade in, already the
engine's text, its bars draw in and its sentences fade in one after another (IntersectionObserver
and requestAnimationFrame; no library). Pressing a card opens the Slides view at that slide. The
Slides view plays the same entry on the slide shown. Print and reduced motion show the final state.

## Slides view

Each slide is drawn on a 960 × 540 logical frame that scales to the window. "Read as a page"
shows the same slides as text in one column; a screen narrower than 600 px opens that way. Printing (or **Share and export → Slides (PDF)**) gives one
slide per 13.333 × 7.5 inch page. The slides are the engine's own deck for the current scenario
(`explanation.slides` of `POST /run`): summary, one per reform, top drivers (a reform alone; the
view asks for the drivers then), the package waterfall and the limits. Every slide shows the
scenario and state and the frozen-at date at its top right (`.slide-meta`) and a one-line
footer: "VisionHousing", the disclaimer and the counter. The code, data and assumption
fingerprints and the short run id (`stampLine` in `js/ui/slide-face.js`) are in the footer's
`.slide-ids`, shown in print only, and at the end of "Read as a page". Layout (css/slides.css):
a chart of one to three rows runs the slide's full width under the big range, with the
sentences beside the range; a longer chart sits in the right column with all bars one width
(the rows share one subgrid); each row has its label on one line and its bar under it. The big
range keeps to one line; long sentences switch to a smaller size (`data-dense`). The sources
are one line, the whole list in its tooltip and, under a closed "Sources (n)", in "Read as a
page". A slide change cross-fades with a 12 px move in the
direction of travel (`--dur-slow`; the leaving slide is kept drawn with `is-leaving`); the entry
(`useEntry`) plays once per slide. Print forces the final state (no transform, no animation),
and so does reduced motion.

## The map

MapLibre draws the county outlines (`GET /states/ST/outlines`). Under them it can show an
optional basemap: OpenFreeMap's light "positron" style (its "dark" style if the page is ever dark),
a free public tile service built from OpenStreetMap data, with no key, no account and no cookies.
It is the one third-party request the interface makes. Place labels sit above the county fills;
road shields and points of interest are left out. The credit "OpenFreeMap © OpenMapTiles Data from
OpenStreetMap" sits behind the legend's small "i" (with the key's long words) whenever the basemap is on. The
**Basemap** check box in the left panel's "Map" section turns it off; the choice is kept in this browser. If the style or
its tiles fail, the map goes back to the plain look with no error. Builds made with
`VITE_BASEMAP=off` (the browser tests) start with it off. Each county is filled by its class from `GET /states/ST/map`: the homes the switched-on
reforms add there as a share of its own baseline (P10 / P50 / P90 of the engine's draws), put in
*Little effect* / *Adds some* / *Adds a lot* by the verdict thresholds of the Assumption Ledger.
The breaks never move with the scenario. Grey is no data; with no reform on, counties show the
"No reform on" fill. The **County table** button shows the same values as a sortable table (the
map's twin for keyboard and screen-reader users). Clicking a county, or its name in the table,
opens the county panel; its tract map is plain SVG drawn from the county reply's outlines, shaded
by `tract_results` with fixed breaks for that county. If the browser cannot draw WebGL, the page
says so and the table still works.

### The state in focus and the map's motion (`js/ui/map-motion.js`)

- **The state in focus.** The state is the map's subject: everything outside it sits under a veil
  (`--map-veil` in `css/map-motion.css`, 26 % over the basemap, 18 % on the plain background),
  which also covers the basemap's place labels there, so the places around the state stay faintly
  legible; with no basemap (`VITE_BASEMAP=off`) the plain background is veiled the same way. The
  state's outline (a soft light halo and a thin dark edge) is drawn over the counties. Both come
  from the county outlines the map already has, with no new export: the county edges that only
  one county has are the state's edge, joined into rings (corner points a few metres apart are
  one point; loops and slivers where two counties do not quite meet are cut off). Where the
  outlines do not meet edge to edge (Michigan), the outline is traced from a drawing of the
  counties instead, to within half a drawing pixel. The veil is the world with those rings cut
  out.
- **The flight.** Picking a state flies the camera (MapLibre's own fly curve, 1 to 1.8 s, longer
  for a farther state) from the old state to the new one, fitted to the free area between the
  panels (above the sheet on a phone). The old state's counties stay as a still copy that fades
  as the camera leaves; the two veils take turns, so the new state's veil fades in as the old one
  fades out. The first state pushes in the same way from a little farther out, as the map shows
  (the still drawing shown while the map library loads is drawn faint and at that farther view,
  so the map takes over from it without a jump; a basemap on its way is waited for, up to 2 s).
  The hand-off is a cross-fade: once the map has drawn it shows at once underneath and the drawing
  fades out over it. The first light-up starts at the drawing's fill level (`SIL_FILL`, 0.16), and
  the map area already uses the basemap's background when the basemap is wanted, so the hand-off
  neither dims nor changes colour. With reduced motion the drawing is not shown and the map
  appears at once.
  `data-center` on the map box says where the view will rest from the start of a flight;
  `data-county-points` is written only once the view is still.
- **The light-up**, once per state, as the camera settles (about 1.25 s): the outline draws on as
  a glowing violet stroke (`line-gradient` along each ring), then the counties fill in from the
  state's middle outwards, each with a short flash of light, and the glow fades to the outline's
  normal look.
- **The class wave.** When the classes on the map change (a reform switched on or off), each
  county that changes moves from its old class's colour to its new one, west to east. The counties that moved the most
  class steps (the classes' own order, `CLASS_RANK`) pulse: a violet ring grows and fades on their
  edge, stronger the more steps they moved. A move into or out of a class with no figure (no
  reform on, no data) is the map appearing, not a change, so it never pulses.
- Nothing here makes a number: the motion only moves the drawing. With reduced motion there is no
  flight (the view jumps), no light-up, no wave and no pulse; the veil and the outline are drawn
  at once. Every movement runs on one animation-frame loop through MapLibre feature state and
  paint properties (no layout work, no CSS filters).

## How it is tested

- `tests/test_web_package.py` (no Node needed): every pin is exact and matches the lockfile, every
  lockfile entry comes from registry.npmjs.org with a SHA-512 value, every npm package passes the
  licence audit, Node is pinned, `vercel.json` builds from `web/` and sends exactly the FastAPI
  headers, `web/public/data` is within the size budget (the two limits above), build output is git-ignored and the data is not, and
  every import is a file in `web/` or a locked package.
- `tests/test_answers.py`: the question box's gold questions (PA, VT, MA, WY over the committed
  static files, plus Testland live against its own static export) get the expected intent and
  status; every number in an answer is in the records it cites; cited records carry the
  payload's exact shown values, sources and dates; `js/lib/answers.js`, run in Node
  (`tests/js/answers_parity.mjs`), gives the same answers as the Python resolver.
  `tests/e2e/test_ask_chat.py` checks the Ask box with a scripted model (no key, no network):
  no suggested questions and no rule-based answer anywhere; off on the live server (no key)
  it shows only the "not available" line, a question sent then gets the same line and comes
  back to the text box, and no run is asked for; the static build never asks for the assistant
  and sends no question; an answer holding HTML or a link shows as plain text;
  chips link only to this page's screens; Explain more, Stop, Clear,
  the rate-limit, daily-cap and failure messages; keyboard only; reduced motion; no sideways
  scroll and no layout shift in the box from 1440 to 360 pixels wide. `tests/test_ask_chat_links.py`
  runs `js/lib/ask-links.js` in Node (`tests/js/ask_links.mjs`).
- `tests/test_export_static.py` (Testland): the saved files equal the live replies (byte for
  byte, or exactly once a packed file is unpacked), packing round-trips exactly,
  the index lists them, the tract budget and `--explain no` work, a rerun replaces the state, a
  folder that is not an earlier export is refused, and the command line works. Compact county and
  tract profiles rebuild (in Python and in `api.js`) to the live replies, the budget counts
  compressed bytes and has its ceiling, and the tract fetch resumes from its cache.
- `tests/e2e/test_shell.py`: builds `web/` with Vite into a temporary folder, serves it with the
  real FastAPI app on Testland, opens every route on desktop and phone sizes in Chromium, and fails
  on any console error or off-site request or sideways scroll on a phone. Consistency: the State
  card, the county table, the county panel's tracts, the Reform funnel, headline, drivers, limits,
  assumptions and evidence, the Compare bars, table and waterfall, the Method tables and the
  slides (titles, big ranges, fingerprints) each equal the API reply for the same scenario. It
  also checks a custom assumption ("Yours", the run changes, Reset all), the CSV and brief
  downloads, the keyboard path through the zones and the map tools (3D, the funnel's stages and Play, a
  county reached from the map; the timeline off at first, with no time bar), no overlaps, no
  sideways scroll and 44 px targets at 390 x 844, 360 x 740, 1280 x 720 and 1366 x 768, the phone
  sheet's drag, a keyboard-only path (switch a reform, open a county, go to Compare, explain a
  number), old `middle` links, the top bar by keyboard, slide keys, one-slide-per-page printing,
  Share link, the popovers, a county on the Answer (and old Place links) and the codec (run in Node). The decision view, the
  paired readouts, the fee cost row, the legend's coverage switch (with the county table's
  coverage column) and the Method screen's rule contest each equal the API reply. The 3D switch
  sets `aria-pressed` and tilts the camera (and back to flat); with reduced motion it arrives at
  once and no Play button shows; the map funnel's stage tabs change the state count to the API's
  text; and the Brief
  numbers never show a value in between (they fade in as the final text). The static tests build
  the static site, export Testland into it, serve it as plain files and check every screen (State
  for the baseline, one reform, one bill and all five; Reform; Compare; Method; Slides) against
  the exported files, and the "needs the local app" notes.
- `tests/e2e/test_districts.py`: the district view on Testland (see "The district view").
- `tests/e2e/test_comparisons_ui.py`: the policy dial and the comparison cards on their screens
  (see "Policy dials and comparisons").
- `tests/e2e/test_spine.py`: the five answers on screen (strip, Next question, grade chip,
  Methods order, Current law card, Variants, Background drawer, the phone strip).
- `tests/e2e/test_tour.py`: the guided tour on Testland (every step of `stepsFor`; the drag-edge step on wide screens only): the guide never starts by
  itself; the first-visit offer (asked for with `tour=offer`) sits just under the top bar, does
  not take the focus, Start tour opens the guide, No thanks and close are kept, so it is asked
  once; "Take the tour" opens it by keyboard; Enter and the arrows step
  through every step, each card inside the window and off its spotlight; Esc closes it,
  gives focus back and sets the seen flag; the intro's button opens the tool with the tour; on a
  phone every card fits.
- `tests/e2e/test_maps_tabs_tour_a11y.py` (static build, Pennsylvania): every tiny map is one picture
  whose name counts the counties it draws; the Results tabs are a tablist with one Tab stop and
  the keys above; Expand's `aria-expanded` / `aria-controls` and "Show less" giving the focus
  back; no time bar until the Timeline switch is on, then a slider that names its year; the tour offer (a named dialog, the next Tab stop after the
  top bar, Esc inside it or with nothing focused, the focus going back); the tucked top bar's
  Esc by pointer and by keyboard; text contrast in these parts.
- `tests/e2e/test_compare_and_map_states.py` (Testland, live): Compare's "Retry the comparison", a tiny map's
  "Did not load" and Retry, the tiny maps loading when a bill's row comes late, and "Still
  running — retrying (n of 6)"; "Open the tool" showing the state it names; "Find a county"
  opening the county on the Answer, which the Answer tab keeps; "Print / save PDF" in the
  Share and export menu; the Year by year heading naming the export's rate unit.
- `tests/e2e/test_colour_picker.py`: the "Colour by" list box (its rows, keys, greyed colours
  and their reasons).
- `tests/e2e/test_projection_map.py`: the timeline on Testland (the exporter-shaped fixture in
  `tests/e2e/fixtures/projection/`, written by `make_fixture.py` there, and the real static
  export): off at first with nothing loaded; one bar (Play, the year, the columns, the slider);
  every year reached by keyboard, 2026 not a stop; the classes, the legend and the county card
  equal the files in a past and a model year; the model follows the scenario; a missing year
  and a lean file stay tidy; Play and its stop keys; reduced motion; 3D and other layers switch
  it off while a picked county stays; saved files only, no POST /api/v1/run; the phone bar.

## Limits

- The static site holds only default-assumption results for the exported states: the baseline,
  each reform alone, each state bill alone and all five together. Custom assumptions, other mixes
  of reforms and other seeds need the local app; the screens say so.
- The county panel's tract map shades one reform alone. The 3D tract columns show the scenario's
  tract-level part (`GET /states/ST/tracts`); fees and parking stay county by county.
- The 3D view and the map funnel need WebGL like the flat map; the county table and the funnel
  tabs' counts carry the same values without it.
- Hindcasts of past reforms are not in the engine yet; Validation shows the baseline backtest.
- `make app` and the browser tests need Node 22.12 or newer (`make setup` runs `npm ci`).


## Readout accessors (`web/js/lib/api.js`)

Pure lookups on a run reply (live or saved): `readouts(run, key)`, `readoutCounties(run, key, name)`, `readoutTexts(run, key)`, `readoutSentences(run, key)`, `narrowing(run, key)`, `frequencyText(run)`, and `countyReadouts(countyReply, key)`. They return the engine's own records and cited sentences; the browser never sums, divides or rounds. `tests/test_export_static.py` checks that they read the saved files exactly as the live replies.

Outcome-contract accessors (same rule: lookups only): `asOf(run)`, `outcomeContract(run)`, `annualSeries(run, key)` (`"baseline"`, `"package"`, `"total"` or a reform key: yearly state records and the county table for 2027-2031), `grossNet(run, key)`, `netStockCounties(run, key)`, `countyAnnual(countyReply, key)`, `countyTractsAnnual(countyReply, key)`, and on a `/validation` reply `baselineBiasCorrection`, `backtestVariants`, `statewideBacktest`, `originOverlap`.


## Decision view and the map's other measures

The decision view leads the Reform screen's right panel and follows the headline on the State
screen when exactly one reform is on. It reads the run reply (headline, `readouts`,
`narrowing`, `drivers`) and the `decision` block of the map reply for the same scenario, which
the API builds in `src/visionhousing/api/decision.py` from the engine's records:

| Field of `GET /states/ST/map` | What it holds |
|---|---|
| `decision` (one reform only; otherwise `null`) | `question` (measure, window, as-of date and `as_of_tests_text`, what the date tests, shown under the date chip; settings; the reform's definition), `annual` (the engine's yearly state records with text, when the engine splits the result into years), `net` (net added homes when homes are removed), `top_county`, `binding` and `coverage` (counts by class) |
| `decision.binding` | Every funnel stage with its loss (1 − the step ÷ the step before, worked out in each draw; `lost` is the middle of the draws, `lost_p10` / `lost_p90` and `lost_range_text` the likely range, with the formula and text), who acts there, why, and the next question; the binding stage (largest loss; fees and parking name their one lever instead); the stages grouped by actor. Words and ids from `assumptions/decision.yaml` |
| `counties[].coverage` | Three checks (local data at tier 1 or richer, verified local rules read for at least the law hook's minimum share of lots, a scored back-test within `name_few_cases_beyond`) and the class they add up to: *Good* (2–3), *Partial* (1), *Thin* (0) |
| `counties[].measure_class`, `measures` | Each county's class of homes added per 1,000 existing homes and of homes added, by the fixed breaks in `assumptions/decision.yaml`, and the coverage classes; the legend lists them |

The legend's buttons set `mapMeasure`; the shell shades by `classesFor(map, measure)`, with
one palette for every class (`MAP_COLOURS` in `js/ui/map.js`), so changing the measure only
changes feature state and the fill wave plays as it does for a new scenario. Until the reader
presses a measure, the map opens on the share of the baseline unless one of its classes holds
90% or more of the counties (`ONE_CLASS_SHARE`, `openingMeasure` in `js/ui/map.js`; a display
rule that changes no number): then it opens on homes added per 1,000 homes, or homes added if
that is one colour too, and the key says why (`key-auto-note`). The reader's own pick
(`measurePicked` in `js/ui/panel.js`) is kept for the visit. An older export
has none of these fields: the buttons and the decision view's parts that need them do not show.
The measure is picked in the "Map" section (the "Show as" row under Homes added; Evidence
coverage is a layer of its own); the key no longer has buttons for it.

## The Map section (`js/ui/map-shows.js`)

One control picks what the map shades: **3 Map** in every screen's left panel, after 1 State
and 2 Reforms, a card like theirs, always open (`MapSection`, handed to the left dock through
`MapSectionSlot`). Top to bottom:

- **Colour by** (`ColourPicker`, drawn by the shared `ListBox` of `js/ui/list-box.js`, the same
  list box the panel uses elsewhere): a button naming the colour on, which opens a list
  box drawn in the panel's own look (under the button, or over it when the panel has no room
  below). Five
  rows, each the layer's legend swatch, its name and one plain line on what it shows: **Homes
  added**, **What the law changes** (Why, for the benchmarks and the two Pennsylvania ADU bills,
  `LAW_REFORMS`), **Evidence coverage**, **Funnel stage** (Why, for a reform that works tract by
  tract) and **Sunny yard** (a county open on the Answer). The colour shown has a check. A colour that does not apply
  here is greyed, cannot be picked, and its line gives the reason instead ("open Why for one
  reform", "switch a reform on first", "open a county on the Answer", "<reform> works by
  county", ...); while a
  reply is still on its way no reason is written, so none flashes and vanishes. Keys: the
  arrows, Home and End move; Enter or Space picks; Esc closes and gives the focus back to the
  button; a letter jumps to the next colour that starts with it.
- **Show as** (% of baseline, Per 1,000 homes, Number of homes), only while Homes added is on
  and the map reply has more than one unit; while a reform's map reply is on its way the row is
  held, greyed, at its size, so nothing under it moves. **Day of the sunny yard** only while
  Sunny yard is on.
- Two switches (`role="switch"`): **Districts** (greyed where there are none, "No district outlines
  for this state" its tooltip and its hidden description; no line under it, so the card keeps
  its height while the check answers) and **Timeline** (off by default; see below). Turned off,
  a switch goes back to the colour in the list.
- The **Basemap** check box. No line explains the section ("What the map shows." is gone) and
  none repeats what the map shows: the button and the legend say it.
- **Timeline** (`js/ui/projection.js`): the map year by year, 2000 to 2031, from saved files
  only (the state's `permit-years.json` and `projection/index.json` with the one model file of
  the scenario on the map), asked for only once the switch is on. One slim bar over the bottom
  of the map's free area (`TimeBar`, `data-zone="timebar"`; the state is fitted above it): Play
  / Pause, the year, one column per year (the state's homes: past years grey, model years
  purple with their likely range as a thin line; heights are drawing positions only) and a
  slider over the columns (arrows, Home, End). No notes, no year card, no model chooser: the
  model years are the scenario's (the reform alone or the five together when the export saved
  it, else today's pace, which the legend names). The counties take the year's class
  (`timelineClasses`: homes permitted per 1,000 existing homes, the export's fixed `q1`..`q4`,
  the same breaks in every year) through the map's palette and legend (`timelineKey`); a
  county-year with no value is hatched "no data", and a missing year has no column. The county
  card shows the year's homes (and the likely range in a model year, `timelineFace`). Play
  steps every 1.1 s and any key or press stops it; reduced motion has no Play. 2026 is not a
  stop (carried, not counted). A picked county stays open and outlined; the 3D view or any
  other layer switches it off (`useTimelineYields`), and layers that draw over the counties
  leave their fill out while `timelineView.on` is set (the picked county's tracts, `ui/tract-layer.js`, through its `off`). On a phone the bar takes the row above
  the sheet and the legend and the chat step up. The years are also charts in the results.

The layers are exclusive: `switchTo` turns the others off through the signals they already had
(`lawView`, `districtView`, `mapFunnel`, `mapMeasure`, `contextLayer`, `timelineView`), and
`layerOf` reads them in the shell's order of priority, so the control always shows what the map
draws. The Funnel stage layer and the left panel's stage tabs drive the same `mapFunnel`. The legend only explains: its title "Legend",
its first line (`key-layer`) names the layer, the unit and the level ("Homes added · % of
baseline · by county"), then the classes as rows (swatch, word, range) and, under a hairline,
the special classes ("No baseline", the grey "Unknown"); its long sentence, the note on the opening measure, how coverage is counted and
the basemap credit sit behind its small "i". The camera (zoom in, zoom out, fit, 2D / 3D, Show
range, North up) is one row directly under the legend, at the bottom of the right column; the county
search is in the left panel.
On a phone every option is a 44 px target. Other context indicators would join the list when a
build draws them on the map (`MORE_LATER`); none is offered now.

## Top menu bar (`js/ui/topbar.js`, `css/topbar.css`)

One glass pill, 54 px tall, 16 px from the top, on every page, with three links:
**Home**, **Tool** (the tool's screen last in view, with the scenario) and **Methods & GitHub**
(`#/method`: one page with the method, the data and the link to the project's code on GitHub).
The 16:9 Slides screen is not in the bar: it opens from the right panel's Share and export menu
("Open slides") and from the story's last page. The page in view is a dark chip and not a link
(`aria-current="page"`). The bar is the same pixel box on Home, Tool and Methods & GitHub: fixed,
centred, 16 px from the top, the labels always shown; it never moves, folds or animates when the
page changes, and pointing at a link only changes its colour (`tests/e2e/test_topbar.py`
measures it on all three). On a phone the bar is compact, with short labels always shown
(Home, Tool, Methods; 44 px targets; the full names stay for screen readers), the same on every
page. The tool's own
views are the Results panel's tabs (the reforms on, by name, then Why; ui/controls.js
`ResultTabs`; only while a reform is on) and its "Compare with other reforms" button, and the
**Tour** button sits in
the left panel's foot. `--site-bar-space` is the room the
bar takes; the pages keep clear of it (on Methods & GitHub a soft strip of the page colour sits behind the
bar, and links into the page stop below it). In the tool, on a wide screen, the panels start
at the bar's own top edge, in one row with it (`placeBar` in `shell.js`, `body.bar-in-row`);
where a panel reaches under the bar (a panel dragged wide), its header keeps its words clear of
the bar (`--bar-clear`). Only when the bar would cover most
of a panel do the panels start under it. The bar itself never moves. On the tool's three screens
it is tucked into a short dash and opens on pointing, keyboard focus or a tap (see
`js/ui/topbar.js` under Files); Esc closes it again: opened by the pointer, it stays shut
(`is-hushed`) until the pointer leaves and comes back; with the keyboard in it, the keyboard
moves on to the main content. The first-visit tour offer sits just under it and is the next Tab
stop after its links. The one web font (DM Sans) is
preloaded by `index.html`, so every page draws in it from the first paint.

## The right panel: tabs, Expand and the story

The right panel holds every result, in one column of one width (360 px; 264 px under 1100 px;
the reader may drag it wider). Under its header one row of tabs picks the result to read:
the reforms on, by name, then Why. The row shows only while at least one reform is on
(`tabsFor` in `js/ui/controls.js`); with none on there is no row, switching the last reform
off on Compare or Why opens the results, and an address that names Compare or Why with no
reform on opens the results with the same scenario (`needsReform` in `store.js`). Compare is
not a tab: "Compare with other reforms" in the header opens it for the reforms on plus the
ones picked (`js/ui/compare-menu.js`), with a boxed "Back" at its top; only when
all five are compared does it show their likely range together, how they add up, the
engine's sentence and More comparisons. The Why tab's own controls (the reform pills, the
funnel stages for the map, "Add to scenario") head that tab.

- **Results** (the State screen, the first tab): the headline, its facts and charts,
  **1 Statewide**, **2 Where**, **3 Why**, **4 How sure** (`PanelHead`; 4 How sure as small
  groups under sub-headings, `SureGroup` in `js/ui/how-sure.js`: Chances, Evidence, Checks,
  Not counted); 3 Why ends with "See every step" (the
  Why tab), and no other link repeats a tab; no "How to read it" bullets, no chart key line;
  with the short lines of `js/ui/answer-lines.js` (the chance of at
  least N homes under the headline; the current law; is the rate plausible; the data in the
  state; next to the baseline, the back-test in plain words) and a tiny map of where the top
  five counties are. A county picked heads it (`CountyAnswer` in `js/screens/place.js`): see
  below.
- **Compare** and a county on the Answer, the "Look closer" views (`css/look.css`): one plain headline
  (`.look-head`), each card one message in short points, then **Expand** (`LookMore` in
  `js/ui/preview.js`): the full detail opens under the short view in the same panel (the panel
  keeps its width; the reader scrolls); on Compare that is everything, one level, with no fold
  inside it (the county keeps its own "More detail" fold); the button then reads **Show less** (a
  second one at the end of the detail puts the keyboard back on the button). Compare draws one
  tiny map per reform on one scale; the county starts with one headline (its likely range,
  middle under it) and at most four facts, as label and value rows; "State districts", its
  tracts, its key figures and the rest are under Expand, each block a card under a short heading,
  long lists cut to their first rows with "Show all N" (districts 3, tracts 10, a section's
  facts 8, sources 10), the sections with no data one closed row each.
- **Why** (the Reform screen): short by default, Decision (the likely range once, the decision
  as a few bullets, the biggest loss) and Drivers and limits (the top drivers, the limits: their
  first three as one-line bullets and "Show all limits (N)", `js/ui/limits.js`), with
  one row of jump links on top; the same **Expand** shows Steps, Evidence and Full detail (the
  numbers with their sources, the five-step decision view, how sure, the current law, the
  variants); a jump link to a part in Expand opens it. No tabs inside.

The row is a tablist with one Tab stop (see `js/ui/dock.js` under Files for the keys). There is
no Place tab: a county clicked on the map, found with the left panel's "Find a county", picked
in a list or reached with the map's keys opens at the top of the Answer (the tab stays on
Answer), in the address (`c=`), so a reload or a shared link reopens it; the Answer tab, pressed
on Compare or Why, opens the county last opened on it in this state (`lastCounty` in
`store.js`). "Back to <state>", the close button or Esc take it off and give the keyboard back
to where it was. Compare and Why keep their own county panel, whose last line opens the county
on the Answer.

**Compare while it runs.** The five-reform run can pass the back end's time limit on a large
state. The panel says "Running all five reforms…" with its ghost cards; once the time limit has
passed and the run is asked for again (`retrying` in `js/lib/api.js`), the line becomes "Still
running — retrying (n of 6). All five reforms on a large state can take a few minutes."
(`useSlowTry`, `slowWords`), never only "Running…". A failed run says "The comparison did not
load:" with the reason (`Status` in `js/ui/bits.js`), then **Retry the comparison**
(`compare-retry`), which asks again (`useRun`'s `retry`). Each state bill is its
own run: its row keeps its place while it runs (with the same retry words), and a bill whose run
failed gets a row that says "Did not run" with its own **Retry**, never a row that quietly
disappears.

Under the State headline range a `UnitLine` says what it counts. The cards wait for the map
reply too, so nothing moves.
A sticky summary (`ResultSummary` in `js/ui/dock.js`) keeps state · scenario · likely range ·
middle at the top once the results have scrolled. The Answer adds, for a
reform whose run has homes removed above zero (missing middle and transit-oriented density),
the gross and net strip (`GrossNet`): homes permitted (the headline's own record), after homes
removed (`gross_net.net_stock`) and homes removed (`gross_net.removed`, hatched); the strip is
left out for a hidden reform. A load error ends with what to do next ("Reload the page, or
pick another state or reform on the left.", `Status` in `js/ui/bits.js`).

The header also holds the buttons that act on the results: **Story** and **Share and export**.
**Story** plays the story (`js/ui/story.js`) inside the right panel, in place of the results,
so the map stays in view beside it: thin bars at the top for progress, and the engine's own
slide deck for the scenario on screen (`deckOf`, drawn by `SlideFace` in its tall "story"
layout, set as readable text sized to the panel's width: a narrow tall page), so no number is new. The page scrolls on its own between the pinned top
(progress bars, one page counter, close) and the pinned foot (one footer line, Back and Next),
so no row runs into the next part. A click or tap on the right half, Right or Space goes on; the
left half or Left goes back; a swipe does either on a touch screen (the page follows the finger
and snaps on past 40 px, or glides back); it never moves on by itself. A page slides in from the
side of travel and its progress segment fills; the first visit to a page plays its entry
(`useEntry`), a page seen before shows its final state, and a new scenario starts the deck at
page 1. Under each page a stamp line (`stampLine`): scenario and state · "Frozen" and the as-of
date · the code, data and assumptions fingerprints · "Run" and the short run id. Esc or x
brings the results back and gives focus back to Story. The last page offers **Open the full
slides** and **Download the brief**. With reduced motion pages change with no transition. On a
phone the story is a full-height sheet under the top menu bar, set as plain 16 px text, with
Back and Next pinned at its bottom. The 16:9 Slides screen stays for printing and
the PDF.

### How we got this (`js/ui/explain.js`)

Every headline number in the right panel shows its likely range as a picture and, one press
away, how the engine got it:

- **Range bars.** Each Preview card (baseline, homes added, change vs baseline) has a slim bar:
  a band from P10 to P90 and a dot at the middle, its scale starting at zero. The five reforms
  (nothing switched on: the ranking check's ranges; two or more on: "Each reform alone") share one scale, in the benchmark order of the left panel's
  switches, so the rows compare at a glance and never jump when the state changes; the shared
  scale already shows which reaches furthest, and no rank is implied where ranges overlap. A
  reform not measured statewide keeps an empty, hatched track and its word, never a 0.
- **How we got this.** A button under each card (and an "i" at each reform row's end) opens
  a short panel. A reform shows its funnel from the run reply (`explanation.funnels.<key>`):
  each step's label, middle value and likely range, range steps drawn on one scale per unit
  (lots with lots, homes with homes); long central-value chains (fees, parking) fold to their
  first two and last three steps. Then three key assumptions: the reply's top drivers when it
  ranks them, else one uncertain input per step (`numbers[step].assumptions`, the step where
  each first enters), each with its central value, range, ledger id, evidence class (from the
  state's ledger rows or the run's `evidence` block, when the export carries them) and first
  source. The baseline shows the baseline card's recent yearly permits and rule, the window,
  the formula in plain words with the formula's own numbers (`plainFormula`: "5 years ×
  average of 2023–2025 permits (…) = total", "≈ the middle" when the column's rounded middle
  is within 1% of it), the engine's formula one press away ("Show formula", `Formula`), the
  back-tested range, its assumption ids and source; several reforms show the waterfall's four
  steps; the change shows homes added and the baseline it divides, with the engine's formula
  behind the same "Show formula" toggle. A reform not switched on (the five rows) reads its own run when
  the panel opens. One panel is open at a time; a new state or set of reforms closes it.
- **Motion.** Bands grow out of their dots and numbers rise in (`--dur-fold`, 420 ms, ease-out, rows
  60 ms apart); a panel's height glides open (`useHeightMorph`). Reduced motion: none of it.

### Sunny yard (`js/ui/context-layer.js`)

**Sunny yard** (the "Map" section, while a county is open on the Answer) shades each county by its fifth within the state for one
of four days (December 21, March 20, June 21, September 22): the share of single-family lots
where at least half the yard gets the day's hours of direct sun. It is a context layer:
background facts that the estimate never reads, and the key says so with the reply's own banner
("Background facts. Not used in the estimate."). The data is the state context reply already
used by the context panel (`GET /states/ST/context`, or `ST/context.json` on the
static site), loaded once per state while a county is open on the Answer (`useContextLayer`,
called by "Map shows", which the shell hands the view name "place" then); `sunView` turns it into `contextView` (`js/ui/map-state.js`). Nothing is computed in the
browser:

- the class is the server's `bin` (0 = lowest fifth), coloured with the context panel's ramp
  (`CONTEXT_COLOURS`, `--seq-2` to `--seq-6`); a county with no value (withheld, missing) is
  `nodata`, drawn with the "Unknown" hatch, never as a zero or as the lowest fifth;
- the hover card (the round card of `js/ui/hover-ring.js`) prints the county's `text` and
  `range_text` for the day shown, and its ring is that share of lots (the reply's `value`, with
  `low` to `high` as the inner arc) in the county's fifth colour (it replaces the homes card
  while the layer is on);
- the key's first line is "Sunny yard · " + the indicator's unit + " · county"; under it the
  banner, the day's title, the five fifths (`panel.bin_words`), the housing-mix line
  (`sun.map_note`), the basis and tile count (`sun.basis`, `sun.tiles_text`) and the gap row;
- the day row shows only while the layer is on; its words and order are the reply's
  `sun.days` (`short`, else `label`); a reply without them falls back to the sun group's
  order and each title after "sunny yard, ".

Elsewhere the item is greyed with its reason ("open a county on the Answer"), as it
is in a state whose reply has no sunny-yard records or no context at all. The 3D view is off
while it is on (the columns show homes). Closing the county switches it off. Tested in
`tests/e2e/test_sun_layer.py`.

## No number here (`js/ui/gap.js`)

One component says why a number is missing, with one word and one mark per kind, on every
surface: **Nothing picked** (dashed empty box), **Unknown** (hatched grey: no data, not measured,
withheld; never a zero), **Measured: none** (outlined box with a flat bar), **Not applicable**
(crossed box), **Not in this build** (dotted box: the local app or a later build) and **Working**
(a pulsing dot, still with reduced motion; an expected wait may follow). Older names map onto
these (`ALIASES`: missing, withheld, no_level, local, loading, ...); the element keeps the name
it was given in `data-kind` and its kind in `data-gap`. `Empty` is its block form; `Status`
puts the working mark before its loading line and the "Not in this build" gap on a local-app
note. The map draws the Unknown hatch over counties whose class is `nodata` or
`law_unresolved` (layer `gap-hatch`, a pattern drawn from the colour tokens; the canvas carries
`data-gap-counties` for the browser checks). The server-written hearing brief does not use it
yet (a request after the restatement).

**Not measured is never a zero.** A reform whose statewide range is hidden (the run's status
view has `shown: false`, for example transit-oriented density where fewer than half the bus
stops have measured service) shows no number anywhere: the left panel's reform row shows the hatched "Not measured" chip
with the server's status text as its tooltip (`useNotMeasured` in
`js/ui/controls.js`; the rows carry no figures otherwise); `ReformBars` shows "Not measured" with a hatched, empty bar; Compare puts
the unknown mark and the status view's label in a chip (`data-testid="not-measured-label"`),
gives its measured contribution only where there is one, lists it apart after the measured
reforms otherwise, and writes the label as its verdict. The shared hatched chip style is
`.not-measured` in `css/theme.css`.

A county whose baseline is 0 (its middle estimate, or at least half its draws) has no share to
show: the API puts it in the class `no_base` ("No baseline", the lightest ramp colour, listed in
the key only when some county has it), leaves its `change` empty and sends `no_base.text`
("No baseline to compare; adds N homes"), which the table, the hover card and the county panel
show instead of a percent.

## The 3D view (`js/ui/columns.js`)

2D is the default. **3D** in the key tilts the map and stands a column on every county, and,
from zoom 8.2, on every census tract. MapLibre's own `fill-extrusion` layers draw them (no
added library).

| Part | How |
|---|---|
| Footprints | A square around a point inside the place, built once per state: 8 km for a county (6 km in Vermont) around the middle of its largest part; for a tract, 0.86 x the distance to the nearest other tract point (`GET /states/ST/tract-points`), kept between 300 m and 3 km. `promoteId` is the geoid |
| Levels | County columns below zoom 7.6, tract columns from 8.2; in between the county columns sink as the tract ones rise (both in one zoom expression). Tract values come from `GET /states/ST/tracts` for the scenario's tract-level reforms; fees and parking work by county, so the tract level leaves them out (the key says so). No tract reply (no reform on, a county-only reform, or a static site without that file): the county columns stay at every zoom |
| Height | Linear in homes: homes x `k` x metres per pixel at the zoom (exponential base 0.5 between zoom stops, which is exact), so a column keeps its size on screen. `k` (pixels per home) is fitted per level so the 99th-percentile P90 stands about 32% of the map's height at a 50 degree tilt, the tallest column between 25% and 80%; a new `k` eases in over 400 ms |
| Range | Solid core from 0 to P50; glass cap from P50 to P90 at 0.25 opacity (`fill-extrusion-base`); a thin dark P10 notch on the column pointed at (a one-feature source set on hover). "Show range" hides the caps |
| Colour | The class tokens of the flat map (`COLUMN_COLOURS`: `--seq-2/4/6` for counties, the tract classes on the same ramp); no data and not modelled stand as flat grey squares. The county map below turns into a neutral floor with its county lines; light `{anchor: "map", position: [1.3, 315, 45], color: "#fff", intensity: 0.4}`; footprints carry a 0.5 px surface outline |
| Motion | Only MapLibre global state moves per frame (`vh_t`, `vh_h3d`, `vh_kc`, `vh_kt`, `vh_dim`); each column reads its own delay from its properties (`dx` west to east, `dn` north to south). A scenario change sets the data once with each column's previous and next P10 / P50 / P90 (colours switch at the start) and runs `vh_t` 0 to 1: 700 ms per column, starting 0-350 ms apart west to east. The first 3D view flies in (pitch 0 to 45, bearing -12, zoom +0.25, 1,200 ms) while the columns rise north to south (150 ms + up to 600 ms, 650 ms each). Into 3D otherwise: pitch 50, bearing -15, 900 ms ease-out. Back to 2D: the columns sink (450 ms), then the map flattens (600 ms). Reduced motion: every step is instant |
| Camera | Vertical field of view 30 degrees, maximum zoom 12.5, rotating and tilting by mouse, touch and Shift+arrows in 3D only. The tilt follows the zoom (35 degrees at the state's fit, 50 at zoom 9, 55 from 11) after each zoom by the reader, until they tilt by hand. "North up" shows when the bearing is more than 3 degrees |
| Pointing | `vh_hover` (the column's geoid) turns it accent and `vh_dim` fades the others toward the floor over 250 ms (MapLibre takes one opacity per extrusion layer, so the fade is a colour mix that looks 0.55 opaque). The card (the round hover card of `js/ui/hover-ring.js`, `ColumnRing`) sits beside the column's top: its base projected, lifted by its height on screen (height in pixels x sin of the tilt). A county column shows the same card as the flat map; a tract names the tract (and county), its middle (the API's rounded value) and one plain line, with the tract classes as its ring. Rows in lists light their county's column the same way. The county table stays the twin |
| Key | Title "Homes added per county" (or "per tract" at tract zoom); a small SVG of three columns in the class colours at the current scale, each the tallest of its class, with glass caps and ticks at the tallest one's P50 and P90, named with its text |

Measured on a desktop GPU (Apple, `--use-angle=metal`, Pennsylvania, 67 counties and 3,445
tracts): 60 fps while orbiting at county and at tract zoom, during the fly-in and during a
scenario change. Each global-state change makes MapLibre re-read the column sources' paint
values, which this size handles in a frame.

## The funnel on the map (`js/ui/map-funnel.js`)

In the county panel (and on the Reform screen, under the funnel card) a reform that works tract
by tract gets **On the map**. The map opens on **Homes added** (the first tab, `mapFunnel.step`
= -1: the run's own county map and key, so the dark counties are the most homes added, never
the most eligible lots); a stage shades the map only when the reader presses its tab, presses
Play, or points at a funnel row, and only then does the funnel's key replace the usual key
(`useFunnelShown`). The tabs step through its stages from `GET /states/ST/tract-funnel` (lots in
scope, physically fit, financially feasible, expected permits; acres for transit-oriented
density's land steps), Left / Right between them, and **Play** (1,100 ms a stage; any key or press
stops it; hidden with reduced motion). The county's likely range (the API's county values,
written with commas) and the state's (the engine's text) roll with the existing `Ticker`. The
map shades every county (`fv` feature state on the county source) and the open county's tracts
(a source set once per county from the county reply's outlines) by the stage: `fv` is the value
as a share of the largest of any stage in the same unit, so units never mix; it is tweened per
place over 560 ms, starting west to east across 240 ms. A unit change says "Scale changes: now
homes, not lots." in the panel and the key. Pointing at a tract shows a card with a bar per stage.
Pointing at a row of the Reform screen's funnel card previews that stage on the map (the land
and lot rows are the stages in order; every later homes row is the last stage) and dims the
other rows to 0.45. Fees and parking have no tract funnel: the panel shows the API's sentence
and the legend keeps the run's classes, as on the State screen.

## Census tracts on the map (`js/ui/tract-layer.js`)

A county picked on the map, in a list or by search (on the Answer, Compare or Why) shows its
census tracts inside it on the 2D map. There is no tract panel and no tract pick: the county
stays the smallest place with a page, and an older link to a tract (`c=` or `#/place/` with an
11-digit code) opens that tract's county (`parseRoute` in `js/state/codec.js`).

- **Outlines.** `scripts/gen_tract_outlines.py` writes one small file per county,
  `web/public/data/tract-outlines/ST/FIPS.json`, from the pack's tract shapes
  (`data/packs/ST/boundaries/tracts/FIPS.geojson`, the Census cartographic boundary file):
  shared borders kept once, about 5 m of extra simplification, points in 1/100,000 degree, each
  the change from the one before. `make export-static` writes them for its state and `make
  tract-outlines` for every pack (beside the state folders, which the exporter clears and
  budgets on their own). Both builds read the files directly (`tractOutlines` in
  `js/lib/api.js`, decoded by `js/lib/tract-outlines.js`), only when a county is picked, so
  the first load reads nothing for tracts. Vite lists the states that have them when it builds
  (`VITE_TRACT_OUTLINES`), so the page never asks for a file that is not there.
- **Colour.** Each tract is filled by its class in the scenario's statewide tract reply (the
  saved `data/ST/tracts/KEY.json`, or `GET /states/ST/tracts`: the same reply as the 3D tract
  columns): no added homes, then the four fixed classes of homes added (under 1, 1 to 5, 5 to
  25, 25 or more: the ledger's breaks). The colours are `TRACT_COLOURS` in `js/ui/map.js`,
  taken from `MAP_COLOURS`. The baseline has no tract values (it is projected by county only:
  `baseline.tract_split` false), so with no reform on each tract is shaded by its homes today
  per square km instead (key "Homes per km² today (Census survey)"): the outline file carries each
  tract's housing units (ACS 2020-2024), homes per square km of land (2020 blocks; three
  significant figures) and one of five fixed classes (under 50, 50-250, 250-1,000,
  1,000-2,500, 2,500 or more), all worked out by the script; a tract with no survey value is
  grey. It is a background fact and never enters an estimate. A reform that works by county
  alone (fees, parking) has no tract values: its tracts are outlined with no fill.
- **Key and hover.** A one-line "Tracts" key sits at the top of the legend column while tracts
  are drawn: each class's swatch and short words, the full label as its tooltip. Pointing at a
  tract shows it in the one hover card (`tractHover`): its name, its middle value and its likely
  range (no reform on: its homes per square km and its homes today). A press on a tract lands on its county, which stays open. Closing the county, another
  state, the 3D view, the district layer, a dial level, a funnel stage, "What this law changes"
  and the sunny-yard layer take the tracts away.

## The district view (`js/ui/districts-layer.js`, `js/ui/district-panel.js`)

For a legislator's question, "what does this mean where my voters live?".

- **Districts** (the "Map" section) turns the layer on (in the live app only when the state has
  district outlines; on the static site always, see below). The legend then holds a **House /
  Senate** switch (lower / upper chamber), the district classes and the caveat swatch.
  The live app's check for outlines (`useDistrictsAvailable`, which asks for the lower
  chamber's outlines, a large file) is put off on a first load until the main map has loaded
  (`mainMap`), so it never competes with the county outlines and the map library the first map
  paints from; until it answers, the Districts switch stays greyed.
- **2D:** each district is filled by its `class` from `GET /states/ST/districts`: homes added per
  1,000 of its 2020 homes (middle estimate) by the fixed per-1,000 breaks of
  `assumptions/decision.yaml`, `none` (grey) with no reform on. Districts the server flags with
  `caveat` (split share above `districts.split_caveat_share`) are hatched.
- **3D:** one column per district at the middle of its largest part: the core to P50, a glass
  cap to P90 (the 3D view's pattern); the county and tract columns step aside meanwhile.
- **Pointer:** the hover card names the district, its class and the server's range text, and the
  split caveat when flagged. A click opens the district panel; while the layer is on, the counties
  do not answer the pointer.
- **Find my district** replaces "Find a county" while the layer is on (press **/**). It is a
  combobox: a number ("91" finds 091), a name, or a county name, which lists every district
  holding some of the county's 2020 homes with the share (the server's county weights). Up / Down
  move, Enter opens, Esc closes the list.
- **The district panel** takes the right panel (the mode's own panel stays mounted, hidden):
  the headline (the package with two or more reforms, else the one reform; also per 1,000 of its
  2020 homes), the baseline, each reform and the package as a table with range bars, each
  reform's statewide top driver (`explanation.drivers.<key>.items[0].text.text` of `POST /run`
  with drivers, loaded on request when two or more reforms are on, because each reruns the
  reform's sensitivity), the limits (districts, then each reform; short by default, `js/ui/limits.js`:
  the first three as one-line bullets and "Show all limits (N)" for every group in full), the split
  caveat, the counties touched and the plans' vintage. Esc or Close gives the right panel back.
- **Print / PDF** prints the panel alone as a one-page US Letter brief: the page is marked
  (`data-print="district"`), `css/district-print-page.css` is added for that print only (so the
  slides keep their landscape page), every folded part is opened and every limit prints in full
  (`css/limits.css`), and all is undone after.

Every value is the server's text (`shown`); the browser only places P10 / P50 / P90 (bars and
column heights). The static site reads `data/ST/districts/...` only when its index says
`districts: true`; otherwise the legend says "The district view needs the local app (make
app)." Tested in `tests/e2e/test_districts.py` (Testland's made-up districts: toggle, chamber,
hover card, click, panel equals the API, caveat, drivers, one printed page also with all five
reforms, keyboard search by number and county, 3D columns, the static note).

## Explanation cards (confidence, plausibility, lever, implementation)

Four small cards answer "how sure", "is it plausible", "what would move it" and "is the rule in
force". Each has one heading, one headline line, one visual and its details behind "(i)". Each
takes plain props, loads its own reply through `js/lib/api.js`, and shows the shared loading and
"needs the local app" lines while it waits or when the static site lacks its file. Every number
is the API's value or text; a bar or point only places it.

| File | Component | Reads | Shows |
|---|---|---|---|
| `js/ui/confidence.js` | `ConfidencePanel({state, reform?, h?})` | `confidenceSignals(st)`: `GET /confidence/ST` · `ST/confidence.json` | Two signals side by side, never merged: baseline performance (grade word, the back-test sentence) and reform evidence per reform type (grade word, verified records, records with an observed result, records in this state). Three pips stand for the grade word's step |
| `js/ui/plausibility.js` | `PlausibilityCard({state, reform, h?})` | `plausibilityCard(st, r)`: `GET /plausibility/ST?r=` · `ST/plausibility.json` | The rule-written sentence, then a strip: our P10–P90 rate as a bar with the P50 mark, the observed band shaded and each observed rate as a point (a button: pointing at or focusing it shows its place, period, design and caveat). A log scale when values span more than twenty-fold. "No observed rate in this unit yet" when there is none |
| `js/ui/lever.js` | `LeverCard({state, county?, reform, h?})` | `leverCard(st, r, county)`: `GET /lever/ST?r=&county=` · `ST/lever/KEY.json` (state only) | The binding factor and who can act, each named variant's effect as a range around zero (variant minus benchmark, paired draw by draw; the county's when `county` is given), the evidence grade and one "Check next" step |
| `js/ui/implementation.js` | `ImplementationRows({state, geoid?, reform, h?})` | `implementationRows(st, r, geoid)`: `GET /implementation/ST?r=&geoid=` · `ST/implementation.json` (rows picked by reform and place) | One row per provision: "Legally effective · local guidance issued · permit results not yet published" as three pills; a pending bill shows as pending; "Sources and dates" folds open every step's dates (took effect, verified on) and sources, and earlier versions; each row names the day its record was last checked (`checked_on`), and provisions with nothing in force on the day shown (`ended`) fold under "Earlier rules" |
| `js/ui/cards-common.js` | `useCard`, `CardFrame`, `GradeChip`, `SourceLink` | | The shared loader, the card frame (heading level `h`, default 2) and small parts; imports `css/cards.css` |

The server side is `src/visionhousing/api/cards.py` (confidence, lever, implementation; the
plausibility card reads the existing `GET /plausibility/ST`). Its words and choices (which named
variants ground the lever's range, the next check per reform, the reform-type names, the
implementation-row words) are in `assumptions/cards.yaml`. Accessibility: each card is a section
labelled by its heading; every drawing is `role="img"` with a text summary; points and folds are
reachable by keyboard; the bars' grow-in stops with reduced motion. Tests:
`tests/test_api_cards.py` (server views) and `tests/e2e/test_shell.py`
(`test_explanation_cards_equal_the_api`: each card's line equals its API reply).

Where they are mounted: the Reform screen's Decision tab (`LeverCard`, `PlausibilityCard`,
`ImplementationRows` for a benchmark reform; a bill shows only `ImplementationRows` with
`reform="adu"`), Methods & GitHub under the validation card (`ConfidencePanel`, the one reform on
highlighted), the county panel when exactly one benchmark reform is on (`LeverCard` and
`ImplementationRows` for that county; live only), and a county open on the Answer
(`ImplementationRows` for the one benchmark reform on in its short view; under its profile,
`ImplementationRows` per other reform on, or all five, and `ConfidencePanel`). On the static site a
card asks for its file only when the state's `index.json` lists it (`confidence`,
`plausibility`, `lever`, `implementation`), so an export made before them shows the card's
local-app note and no failed request.

## Policy dials and comparisons (`js/ui/dials.js`, `js/ui/comparisons.js`)

Five more cards, built like the explanation cards (one heading, one headline line, one visual,
details behind "(i)", a "Table" twin for every drawing). Each reads one part of
`GET /api/v1/states/ST/comparisons?part=...` through `api.comparisons(st, part)`; one request per
state and part per page load is shared by every card that needs it (`comparisonPart`). Every
number shown is the server's text (`shown`, `likely`, `headline`, `sentence`, `*_text`, written by
`src/visionhousing/api/comparison_text.py`); the browser only places values in a drawing.

| Component | Part | Shows | Mounted |
|---|---|---|---|
| `PolicyDial({state, reform, h?})` | `dials` | "How much reform?": a slider that snaps to the levels the engine ran (benchmark marked), the middle estimate and likely range at that level, "each step adds about ..." and the diminishing-return note, the dose-response line and band, the target seeker ("What would it take to add N homes?", "out of reach" where the curve tops out), and for ADUs a switch between its two dials and the take-up sentence. Arrow keys, Home and End move one level | Reform screen, Decision tab, after the lever and plausibility cards, in the folded "How much reform?" section (benchmark reforms only) |
| `InteractionWaterfall({state, h?})` | `interactions` | The reforms alone added up, each named overlap or saving, the package (a waterfall). The bars chain each step's mean over the draws (means add up; middles do not); the title and column name are the server's (`waterfall.title`, `bar_column`, from `api/comparison_text.py`), and a reply saved before the means chains the middles and says so. Last in vs alone behind "(i)" | Compare, right panel, folded "More comparisons" in "More detail" |
| `RankingStability({state, h?})` | `ranking` | The reforms in order with their likely ranges, where the order changed when an input moved to its low or high end, and the paired win shares | Compare, same folded section |
| `PairLine` (in `js/screens/compare.js`) | `ranking` | One line under the Compare bars on the first view: the leading pair's paired win share as the server's `pairs[].text` ("in X% of the modeled draws", with its Monte Carlo standard error), scope buttons that swap it to `pairs[].by_scope.<scope>.text`, "Their likely ranges overlap" when they do, and the inputs that would reverse it with a link to the ranking card | Compare, right panel, under the bars |
| `AblationCard({state, h?})` | `ablation` | The sparse-data test: tiers 2 / 1 / 0 as likely-range bars per reform, the four measures and which missing dataset hurts most | Methods & GitHub, folded "Sparse-data test and ADU sensitivity" under the confidence card (also in the left panel's list; jumping there opens it) |
| `TakeupCostMatrix({state, h?})` | `matrix` | ADU take-up x construction cost: a 5 x 5 heat grid with the middle estimate in each cell, the likely range on hover or focus, the benchmark cell marked. The focused cell and the pointed-at cell are kept apart, so the live line names the focused cell even if the pointer sits over the grid or the page shifts under it | Methods & GitHub, same folded section |

Loading. A part runs the engine many times, so on a large state the first ask after a server
restart takes about a minute (Pennsylvania: one to four minutes per part; the API's 504 is asked
again by `api.js`). The screens therefore mount the cards inside `ComparisonFold`, a native
`<details>` whose cards are drawn, and so ask for their part, only once it is first opened; a
screen never fires every part at once. While a part computes, the card shows the shared skeleton
with "Computing… the first time after a server restart this takes about a minute."
(`COMPARISONS_WAIT`, passed to `CardFrame` as `wait`).

Static site. `api.comparisons` reads `ST/comparisons/<part>.json` only when the state's
`index.json` says `comparisons: true` (`comparisonsSaved` in `api.js`, next to `cardSaved`);
otherwise every card shows "These comparisons need the local app (make app)." and no file is
asked for. The exporter sets the flag once it saves the five parts.

Map hook. Each time the dial's level changes, `PolicyDial` sends `vh:dial-level`
(`DIAL_EVENT`) on `window` with `{state, reform, dial, level, label, benchmark, record,
counties, levels, moved}`, where `counties` is that level's county table (`{columns: [county,
p10, p50, p90], rows}`), `levels` every level of the dial and `moved` true once the reader has
picked a level; when the dial unmounts it sends `{state, reform, off: true}`. The map listens
(see "Dial levels on the map" below).

### Dial levels on the map (`js/ui/columns.js`, `dialView` in `js/ui/map-state.js`)

| Part | How |
|---|---|
| When | Only once the reader moves the dial (the dial drawing alone leaves the map on the scenario). `dialView` holds the level: its county values, each county's highest P90 over the dial's levels and the highest county P50 over the levels |
| 3D | The county columns grow or sink to the level's P50 (glass cap to P90) with the usual `vh_t` motion (data set once with previous and next values). One height scale for every level of the dial (fitted on each county's highest P90), so the columns visibly rise as the dial goes up. Colour `--seq-5`. Tract columns step aside (the dial is county-level) |
| 2D | The county fill shades by the level's P50 on the `--seq-1` to `--seq-6` ramp, square-root spaced, on one scale for the whole dial. Each county's previous and next P50 are feature state (`da`, `db`), set once per level; `vh_dt` (global state) runs 0 to 1 over 700 ms; no data is set per frame. The map funnel layer steps aside meanwhile; the scenario's fill colour is put back afterwards |
| Chip | Over the map's free area: "Showing: <reform> at <level label> (dial)" and "Back to the scenario". A polite live region says once that the map shows the dial level |
| Key and cards | The legend shows the ramp and what it means; the hover card (2D) and the column card (3D) give the level's "likely P10 to P90, middle P50" |
| Back to the scenario | The button; leaving the Reform screen (the dial unmounts); a new scenario or state; turning on the district view |
| Numbers | The county table's values are the engine's own floats; the browser writes them with `plain` (three significant figures, as for tract values) and compares them only to pick the scale. Reduced motion: every change is instant |

Test: `tests/e2e/test_comparisons_ui.py::test_dial_level_shows_on_the_map_and_back` (Testland):
moving the dial shows the chip and the key; the hover card gives the level's county values; the
3D column card names the level; "Back to the scenario" and leaving the Reform screen go back.

Tests: `tests/e2e/test_comparisons_ui.py` (Testland): an arrow key on the dial changes the shown
middle estimate to the API's text for the next level, and nothing is asked before the section
opens; Compare draws the waterfall (rows, headline, step texts) and the ranking (order and
middles) from the API; Method draws the ablation tiers and the 25-cell grid (focus shows the
cell's likely range); the static site shows the local-app note on all five cards and asks for no
comparison file.

## What this law changes (`js/ui/law-changes.js`)

On the Reform screen, for the five benchmarks and the two Pennsylvania ADU bills, **What the law changes** in the "Map" section turns on a map mode (`lawView.on`). The shell then shades each county by the share of its denominator that has an answer, a verified local reading or a state statute in force (`lawClasses` reads the server's bin `resolved.class`: nothing answered `law_unresolved` `--no-data`; under 25%, 25-50%, 50-75%, 75% or more the ramp `q1`..`q4` in `MEASURE_COLOURS`; outside the bill `law_outside`; a reply without bins falls back to its answer, `law_<answer>`), and the legend's body becomes `LawKey`: the bins with how many counties fall in each, the state statute when one answers (citation, date, the share it answers, the official text), the evidence card's "local rules read" share named beside the answers' own, the four answers (their swatches, `--seq-2`/`--seq-4`/`--seq-6`/`--no-data`, mark the answers in the key, table and card) with the statewide share of each (the server's `shown` text, with its P10 to P90 range where the share rests on a drawn ledger entry; formula and ids in the title), the share of added homes in unresolved places, and a two-way switch, **Units authorized** / **Legal capacity**, that changes the values in the key, the table and the card. The switch, the table and the card show only server values; nothing is added up in the browser.

- **Card.** With the mode on, a picked county (map click, "Find a county", the table) opens `LawCard` in the right panel instead of the county panel: its answer and what it means, the proposal's citation and sections, the effective date (a benchmark has none and says so), the state law today, the denominator, the chosen value, the share answered (and the part state law answers), observed, state law or fallback, whether the engine uses the county's readings (the 50% bar; under it, what the county's already-legal share would be if they were used), a table of the four answers' shares and the model stage each changes, and the municipal rows read (rule, why, section, document, dates, weight). Esc closes it.
- **Table twin.** "County table" in the right panel's header opens `LawTable`: every county with its answer, the four shares, the denominator and the chosen value; sortable by name or by most unresolved; a county name opens its card. Keyboard and screen reader users get every value the map shows.
- **Read next.** Under the toggle, `ReadNext` asks for the bounding runs only when pressed (they take about 20 seconds the first time on Pennsylvania): for each top unread ordinance the unread lots, the review effort, the change in statewide added homes if read as permissive and as restrictive, and whether the preferred option would switch.
- **This rule changed here.** The county card has a button **This rule changed here**, and each municipal row one for its municipality. It opens `RuleChanged`, a small form (municipality, provision cited, effective date, what the rule says now, a quote; the choices come from `GET /states/ST/law-changes/correction`). Submitting posts it; the reply shows the what-if (a named sensitivity; the benchmark is unchanged), the county's coverage before and after, the server's notes, and a link to save the draft row as YAML for review (the server's text, saved unchanged). The browser works nothing out. On the static site the button says "Proposing a correction needs the local app (make app)".
- **Static site.** It reads `data/ST/law_changes/KEY.json`; when the export holds no such file the key and card say "What this law changes needs the local app (make app)."
- **Motion.** Only a colour fade on the key rows and list items, and only without reduced motion.

The mode turns off when the Reform screen closes; it stays on when another reform is picked.


## Budget and target (`js/ui/budget-target.js`, `js/lib/budget.js`)

The Compare screen's folded **Budget and target (ADUs)** section (`BudgetFold`; the ADU
Decision tab's link sets `budgetOpen` so it opens at once) holds `BudgetTarget` and, in its own
fold, `BudgetDemo`.

- **Data.** `lib/api.js` `budgetGrid(st)`: live `GET /states/ST/adu-budget-grid` (the grid and
  its `view`, written by `src/visionhousing/api/budget_view.py`); static `ST/adu-budget-grid.json`
  only when the index says `adu_budget_grid: true`, else the card says it needs the local app.
  The exporter call is `budget_view.write_static(grid_payload(ctx), out/ST)`.
- **Lookup.** `gridLookup` (`js/lib/budget.js`) is the twin of the server's `grid_lookup`
  (`scenarios/adu_budget.py`): it only picks tested cells and compares them with the inputs.
  `tests/test_budget_target.py` runs both over every combination of tested, bracketed, outside
  and missing inputs and checks they agree. The allowed-options choice filters the cells before
  the lookup; the Pareto flags are the server's, over every tested option.
- **Text.** Every number shown is the view's text, found by `cellKey` (`arm|appropriation|award`):
  added homes, share of modeled draws with its Monte Carlo standard error, net public cost,
  upfront appropriation, award, taken from later years (with the sign's meaning), owners funded,
  key lever. The chart only places points (cost across, share up).
- **Flags.** `input_missing`, `outside_tested_range`, `between_tested_values` (with the bracket's
  tested values), `budget_exceeded`, `no_tested_option_meets_both`; words from
  `assumptions/cards.yaml` (`budget_target`), each with its own mark shape. A target between two
  tested ones shows two blocks, one per tested target; no block for the typed value.
- **Covered share.** The law reading behind the law change, from `GET /states/ST/law-changes?r=adu`.
- **Demo path.** The ADU run's headline with its outcome scope; the lever card's
  `adu_timing_reliable`, `adu_timing_conserved`, `adu_financing_access` (labelled "old uncapped
  variant: no appropriation limit") and `adu_finance_budget` effects; the grid's cell at the
  capped variant's settings; and "does the ranking hold": the order of two server middle values
  (the only browser judgement, no number written).
- **Accessibility.** Native inputs with labels, a polite live result line, a table twin for the
  chart, a scrollable table region with a label, distinct flag marks, motion only without reduced
  motion.

## Alternatives at a glance (`js/ui/alternatives.js`)

- **Where.** One "Alternatives" button under the Reform headline numbers, for the five benchmark
  reforms (also under a hidden transit range). Nothing else on the screen changes: the table
  opens in a modal side sheet and closes back to the button.
- **What.** The benchmark's middle and likely range with its scope, then one row per named
  alternative: title and one-line reason (or why it is not built), homes added (middle, likely
  range), the paired change from the benchmark, draws below / above, and the status (Built / Not
  built / Needs the local app). The caption holds the counts and the widest swing; the formula
  line closes the sheet.
- **Data.** Live `GET /api/v1/states/ST/alternatives?r=KEY` (asked again on 504 while the server
  works the table out); static `ST/alternatives.json` only when `ST/index.json` says
  `alternatives: true`, else "needs the local app". Every number is server text
  (`src/visionhousing/api/alternatives.py`); the browser does no arithmetic.
- **Accessibility.** Native button and `<dialog>` (focus moves in, Escape closes, focus returns),
  a real table with caption and row/column headers inside a labelled, focusable scroll region,
  a polite loading line, motion only without reduced motion, colour tokens only.

## Baseline card, headline scope, hearing brief and profile coverage (`js/ui/baseline-card.js`)

- **Baseline card.** `BaselineCard` shows the rows of the state's `baseline_card.view`
  (written by `src/visionhousing/api/baseline_view.py` from the B1 card): historical years,
  permit columns (the Building Permits Survey's estimated-units columns), the data release and
  its date, the information cutoff, the projected years with the 2026 gap, the 2026 nowcast
  (diagnostic only), Pennsylvania's window sensitivity `baseline_pa_window_2022_2025` (a
  disclosed sensitivity, never subtracted) and the state reconciliation ("matched" only when
  the server found the rule's state total equal to the baseline middle value). The rows sit in
  two groups, "Data" (kind `fact`) and "Checks" (the rest); a tag that only repeats the row's
  label is left out. The rule-table row shows its lead and closing sentences with its list of
  rules as a small table from its own `table` records (`ruleRows`: the rule, the state total's
  middle over its P10 to P90, the past county totals caught; the shipped rule marked). Each row
  opens to its formula, source ids and assumption ids. The State screen's Results tab folds it under
  the key figures (its summary shows the reconciliation status); the Method screen shows it
  open (section "Baseline card"). Data: `lib/api.js` `baselineCard(st)`: live from
  `GET /states/ST/summary`, static from `ST/baseline-card.json`.
- **Headline scope.** `ScopeNote` says what a reform's headline counts in the server's words
  (`reform_results.<k>.accounting.headline.scope_label`, e.g. ADU "counted by the permit survey
  (detached ADUs)"; `headline.scope` is the id) with each other scope's range beside it
  (`headline.companions[]`, each read from `accounting.records.<record>`). An export written
  before the scope switch has words in `scope` and only the Census-comparable range
  (`accounting.records.comparable`); the note then shows those. The Alternatives sheet's
  benchmark line uses the same `scope_label`.
- **Hearing brief.** `HearingButton` (State screen, Results panel foot) and the Share and export
  menu's "Hearing brief (PDF)" open the two-page brief of the scenario in a new tab to print:
  `GET /export/hearing` live, `ST/exports/<key>.hearing.html` static. When this build cannot
  give it (custom assumptions on the static site, an export without briefs) the button is
  disabled and the reason is written beside it.
- **Static index version.** Every `ST/index.json` carries `schema_version` (2 since the
  baseline card file and the hearing briefs; none means 1). `lib/api.js` reads up to
  `STATIC_SCHEMA`; newer files switch the controls that need them off, with the reason
  (`staticSupport`), rather than showing something else.
- **Empty profile sections.** A county's profile on the Answer does not draw a section with no data as an
  empty block: such sections are listed under "Not measured here", each a closed row (its
  name) that opens to the coverage sentence from `js/content/coverage.json` (which source it is built from, the levels and
  states that source covers, and the counties of a local-only source). The file is generated by `python -m visionhousing.profile.coverage` and checked by
  `tests/test_profile_coverage.py`.

Tests: `tests/e2e/test_hearing_links.py` (card rows equal the API, scope note, share-link round
trip and dropped parts, static custom-scenario status, coverage text, the hearing brief's run id
and numbers, live and static, printed on two pages), `tests/test_hearing_brief.py`,
`tests/test_profile_coverage.py`.

## Transit status (`js/ui/tod-status.js`)

Every `POST /run` reply carries `status_views` (`src/visionhousing/api/status_view.py`): one
view per reform whose engine result has a transit status (today only transit-oriented density
on a state with a stop table; Testland has none, so the key is `{}`). The view is all text:
`shown` (may the statewide range be shown), `partial`, `label` (the completeness label),
`measured` (`text`: "Measured contribution only: middle …", from the explanation's own shown
middle), `text` (the sentence the hearing brief prints), `package_note`
(when the run holds the package), `walk_note` (the engine's note when the state's pack has no
walkshed table: land near stops measured in a straight line, the street-network alternatives not
in this build), `rule`, `stages`, `legend`, and the `state` and `counties` rows (cells with
`word` and display `kind`). `WalkNote` shows `walk_note` once on the status card and on each
county page's ladder (`Ladder` with `walk`), and the funnel's first step passes it to its
"Explain" panel (a "Note" row); it arrives with the run, so it moves nothing after load.

Where a view says `shown: false`, no screen shows a statewide range for that reform: the Reform
headline, its chip and the decision view show `HiddenRange`; "How sure", the lever,
plausibility and dial cards and the drivers give way to the rule; the State screen's lead, key
figures, verdict and "Each reform alone" bars use the measured text; Compare's bar has no range
bar and its table row says "Not measured" (with the measured middle); the "How the reforms add up"
table marks the row; the slides (`content/slides.js` `deckOf`) replace the reform slide's big
number and drop its bar from interval charts; package totals keep the server's package record
and add `PackageNotes`. The funnel keeps its steps (they count land near measured stops) with
the label above them. A shown but partial view adds `PartialLabel` beside the range. "Unknown"
(dashed border, hatched notice fill, mark "?") and "measured: none" (solid dark outline, plain
surface, mark "∅") never share a style, and each chip carries its word (in the compact county
table the word is visually hidden and in the title). The Ask assistant's result tool gives a
hidden reform's mark to the model as a rule ("not measured statewide: … Do not give it as a
statewide number."). The hearing brief (`report/hearing.py`) prints the same text and rows. An older static export
without `status_views` shows the screens as before until it is exported again.

Tests: `tests/test_status_view.py` (the view, the hearing brief, the question box in Python
and Node), `tests/e2e/test_tod_status_ui.py` (not measured, on Testland with a route override
that gives every run reply a status built by the server's own functions from a small made-up
stop table: no range on Reform and Compare, the status table and county
ladder; Pennsylvania: range with the partial label, skipped without the built PA pack).

## Pending runs and package grades

`useRun` keeps the last reply while a new one loads only when the state and the set of
reforms are the same (`runKeep`), so moving a dial rolls the numbers but switching ADU to
"All five" blanks them and shows "Running all five reforms together…" (`runningText`). A
scenario with several reforms has no one evidence grade; its chip reads "Evidence grade: see
each reform" and opens Methods. The folded Compare panel shows the leading pair's verdict and
the first input that would reverse it (`PairLine` with `compact`).
