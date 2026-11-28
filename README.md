# VisionHousing

**See what a housing reform would build — and what is already on the ground.**

VisionHousing is an open-source map tool for state housing policy. Pennsylvania is the main state. Vermont, Massachusetts and Wyoming run on the same code, to show how it works where data is thinner. A small made-up state, Testland, lets anyone try it with no download. It answers two questions:

1. **What if the state changed the rules?** Allow backyard homes, small apartment buildings, more homes near transit, fewer parking minimums, or lower development fees: how many more homes would be permitted over the next five years, and where?
2. **What is this place like today?** For any county or census tract: who lives there, the homes and what they cost, jobs, what is being built, zoning and plans, water and sewer, flood risk, tax-credit areas, safety and who is buying. (Some sections need local data and cover Pennsylvania only.)

Every answer is a likely range, not a single guess. Every number shows where it came from.

**Online demo:** link added at release. Until then, `make setup && make site` shows the same site on your computer (see [Run it](#run-it)).
<!-- Owner item: put the hosted static-site address on the line above at release. -->

```mermaid
flowchart LR
    A[Public data<br/>Census, HUD, state, city] --> B[Place profile<br/>what is here today]
    A --> C[Reform model<br/>baseline + five reforms]
    B --> D[Map, one-page brief,<br/>share link, CSV]
    C --> D
```

## Who it is for

| You are | You come with | You leave with |
|---|---|---|
| A legislator or staffer | "If we pass this, how many homes, and where?" | A range, the main reasons, and the limits, on one screen |
| A planner | "What does this mean for my county?" | County results and a printable place profile |
| A developer or investor | "What is going on in this market?" | Demographics, jobs, pipeline, zoning and incentives in one page |
| A reporter or advocate | "Which reform does the most?" | A side-by-side comparison and a short brief |

## Run it

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.12, pinned in `.python-version`), Node 22.12 or later, and `make`. No key is required. An optional `CENSUS_API_KEY` only makes the survey download faster; the numbers are the same. An optional `API_DATA_GOV_KEY` adds FBI crime counts to the place profile.

`make setup` installs everything once: the Python packages, the test browser and the web build tools. On a fresh machine that is a few minutes of downloads; after that it takes seconds.

**1. See it in about a minute, no data download (start here).**

```
make setup && make site    # then open http://127.0.0.1:4173
```

This builds the no-server site from the results saved in the repository (`web/public/data/`) for all four states: Pennsylvania, Vermont, Massachusetts and Wyoming. Every screen, export and brief works. Changing an assumption or a mix of reforms the site did not save needs the full app below.

**2. The full local app, with no data download.**

```
make setup && make app     # then open http://localhost:8000
```

This runs the engine on your computer. Before any state pack is built it opens Testland, the small synthetic state, and says so in one line at the top of the screen. Every control works on Testland, including changing assumptions.

**3. The full local app on a real state.**

```
make data STATE=PA    # download public data and build the Pennsylvania pack
make warm STATE=PA    # optional: work out the slower cards in advance
make app              # open http://localhost:8000
```

Use `STATE=VT`, `STATE=MA` or `STATE=WY` for the other states. `make all` chains setup, data, every check and the app in one command.

**How long it takes (approximate, on a laptop).**

| Command | Time | Notes |
|---|---|---|
| `make site` | under a minute | after `make setup`; no download |
| `make data STATE=PA` | tens of minutes the first time | depends on your connection and the publishers' servers; files already downloaded are reused, so a second run works offline |
| `make warm STATE=PA` | 30–40 minutes (Massachusetts about 10, Vermont and Wyoming a few) | without it, the first visit to each comparison, switch-range, alternatives, read-next and budget card in `make app` waits for that card to be worked out (one to three minutes each for Pennsylvania); the card waits and asks again by itself. Any later change to the code or to `assumptions/` makes the kept results stale |
| `make test` | about 20–30 minutes | offline, on the synthetic states; the unit tests run first, then the browser checks (`make test-unit` and `make test-browser` run one half) |
| `make verify` | a little longer than `make test` | every check, listed below |

**Disk.** For Pennsylvania the downloads kept on disk come to about 100 MB, and the finished pack in `data/packs/PA/` to about 10 MB. Some national files are downloaded whole and deleted once the state's rows are taken, so leave at least 2 GB free. The installed tools take about 400 MB more (`.venv/` and `web/node_modules/`). <!-- TODO(Ye): time one first run on a fresh clone and put the minutes here. -->

**Massachusetts only (optional).** A few Massachusetts files on www.mass.gov (the MBTA Communities status lists and the state's ADU survey) refuse scripted downloads, and the build respects that. To include them, open each address listed in `assumptions/ma_intake.yaml` in a browser and save the file under the name given there (for example `data/raw/local/ma/mbta3a_compliance_status.csv`). Without them `make data STATE=MA` still finishes, with those tables left out or thinner, and its build notes say which. Pennsylvania and Vermont need no manual step. Details: [`docs/modules/ma_intake.md`](docs/modules/ma_intake.md).

Working on the interface? `make dev` gives live reload at http://127.0.0.1:5173.
To refresh the no-server copy (for example on Vercel) after a change, run `make warm` and `make export-static` for each state, then commit `web/public/data/`.

Run the tests: `make test` (offline, on small built-in synthetic states; no download needed).

`make verify` runs every check: lint, the tests, the licence audit, the secret scan, `make docs` (the generated tables in the documents match their records) and `make sbom-check` (the software bill of materials in `sbom/` matches the lockfiles). `make help` lists everything else.

## How to trust it

- **Ranges, not forecasts.** Results come from thousands of simulated runs. The spread is shown.
- **Nothing typed by hand.** Every number on screen is computed from fetched public data and the assumptions in [`assumptions/`](assumptions/).
- **Every number can be traced.** Each one links to its formula, its inputs and its sources.
- **No AI inside the tool.** The tool calls no AI model. An AI coding assistant wrote the code under review; see [`DISCLOSURES.md`](DISCLOSURES.md).
- **Limits are stated.** The outcome is homes authorized by building permits, not homes finished. Five years only. No parcel-level predictions.

## Learn more

| Read | For |
|---|---|
| [User guide](docs/USER_GUIDE.md) | Using the screens, sharing and exporting |
| [Model and assumptions](docs/MODEL_AND_ASSUMPTIONS.md) | How the numbers are made, and what the model cannot tell you |
| [Technical appendix](docs/TECHNICAL_APPENDIX.md) | The full assumption tables, validation work and notes for each state |
| [Reform comparison](docs/POLICY_SCENARIO_COMPARISON.md) | A short, non-technical comparison of the five reforms |
| [Data provenance](DATA_PROVENANCE.md) | Every dataset, its publisher and licence |
| [Challenge checklist](docs/COMPLIANCE.md) | Each requirement and where it is met |
| [Code notes](docs/modules/README.md) | One plain-language note per module |
| [Architecture](docs/ARCHITECTURE.md) | How the code fits together, its rules, and how to add a state, a data source, a variant or a card |

## Licence

Apache 2.0 — see [`LICENSE`](LICENSE). We chose it because it is permissive and carries an explicit patent grant, so public agencies, researchers and companies can reuse and adapt the code on clear terms. Data keeps its publishers' terms, listed in [`DATA_PROVENANCE.md`](DATA_PROVENANCE.md).
