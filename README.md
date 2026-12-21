# VisionHousing

**[Try the tool](https://visionhousing.vercel.app)** · **[Watch the demo video](https://youtu.be/1mFJZAAsyh4)** · **[Open the slides (PDF)](https://visionhousing.vercel.app/VisionHousing_deck.pdf)** · **[Model & Assumptions Overview (PDF)](https://visionhousing.vercel.app/VisionHousing_Model_and_Assumptions_Overview.pdf)** · **[Policy Scenario Comparison (PDF)](https://visionhousing.vercel.app/VisionHousing_Policy_Scenario_Comparison.pdf)**

**VisionHousing tells a state housing analyst how many more homes a rule change would likely get permitted over five years, where, why, how sure we are, and what would change that answer.**

Every screen, export and document gives the same five answers, in this order:

| # | Answer | What you learn | Where it lives in the tool |
|---|---|---|---|
| 1 | **The question** | Which rule, which state, what is counted (homes authorized by building permits, 2027–2031), what current law already allows, and the date the law and data were frozen | The left panel: **1 State**, **2 Reforms**, and the run line at its foot |
| 2 | **The answer** | Homes added: the likely range, the middle, the share of the baseline, and each year | The right panel's **1 Statewide**, first on every screen |
| 3 | **Where and why** | Which counties gain, the step that stops most homes, and the input that moves the answer most | The right panel's **2 Where** and **3 Why**; the map, and a county clicked on it, which opens at the top of the results (where); the **Why** tab's steps and drivers (why) |
| 4 | **How sure** | The evidence grade, how often past ranges caught the real result, what is team judgement, and which input could flip the order of the reforms | The right panel's **4 How sure**; the grade chip beside each headline range; the Methods & GitHub page |
| 5 | **Use it** | A brief, a hearing brief, a CSV table, slides and a share link, all from the same dated run | **Share and export**, on every screen; **Story** plays the answer as short pages in the right panel |

**Compare** puts answers 2 and 4 side by side for all five reforms: "brief this one first", or "too close to call, and here is the input that decides it".

VisionHousing is open source. Pennsylvania is the main state. The other states run on the same code, to show how it works where data is thinner. A small made-up state, Testland, lets anyone try it with no download.

<!-- generated: states_list -->
*Generated from `web/public/data/states.json` and `assumptions/law/`.* The static site holds 10 states: Massachusetts, Maine, Michigan, North Carolina, Ohio, Oregon, Pennsylvania, Vermont, Washington and Wyoming. Michigan, Ohio and Wyoming run on national data and the ledger's national default ranges: no state reform law was found there and no local zoning rule enters a headline, so their results rest on the least state-specific information in the tool.
<!-- /generated: states_list -->

Background facts about a place (who lives there, homes and costs, jobs, zoning, water and sewer, flood risk, migration, sun and shade) sit in a separate Background drawer: at the end of the state's results, and in a county's full profile once a county is open. They never feed the estimate. `make context STATE=PA` builds them.

Every answer is a likely range, not a single guess. Every number shows where it came from, and each headline range carries its evidence grade.

**Try it online, no account:** <https://visionhousing.vercel.app>. `make setup && make site` shows the same site on your computer (see [Run it](#run-it)).

```mermaid
flowchart LR
    A[Public data and current law] --> B[One engine run<br/>baseline + reforms, dated]
    B --> C[1 The question]
    B --> D[2 The answer]
    B --> E[3 Where and why]
    B --> F[4 How sure]
    B --> G[5 Use it<br/>brief, CSV, slides, link]
```

## Who it is for

| You are | You come with | You leave with |
|---|---|---|
| A state housing or fiscal analyst | "A bill is in committee. What would this provision add, and what would change the answer?" | A range, the provision to amend, who bears the cost, and the evidence to check next |
| A legislator or staffer | "If we pass this, how many homes, and where?" | A range, the main reasons, and the limits, on one screen |
| A planner | "What does this mean for my county?" | County results and a printable place profile |
| A reporter or advocate | "Which reform does the most?" | A side-by-side comparison and a short brief |

## The answer (Pennsylvania)

<!-- generated: results_pa -->
*Generated from the default runs saved in `web/public/data/PA/runs/` (seed 0, 2,000 draws). Range = P10 to P90 of the draws: eight in ten simulated futures fall inside it. A reform's range is its likely range. The baseline's range is not called likely: its row says how often ranges like it caught the real total in the past. Frozen as of 2026-12-15.*

| Run | Added homes permitted, 2027-2031: range (P10-P90) | Change against the baseline | Net added homes (after homes torn down) |
|---|---|---|---|
| Baseline (no reform): homes permitted | 55,900 to 154,000 (middle 126,000); past ranges like it caught the real total: state ranges 8 of 8 (100%), county ranges 614 of 996 (62%) | - | - |
| Accessory dwelling units | 1,970 to 9,030 (middle 4,570) | 1.69% to 10.4% (middle 4.18%) | 1,970 to 9,030 (middle 4,570) |
| Missing middle | 119 to 1,890 (middle 560) | 0.101% to 1.97% (middle 0.525%) | 88 to 1,410 (middle 415) |
| Transit-oriented density | 2 to 1,300 (middle 314) | 0.00192% to 1.28% (middle 0.299%) | 2 to 1,200 (middle 293) |
| Parking requirement reduction | 486 to 2,040 (middle 1,080) | 0.578% to 1.59% (middle 0.986%) | 486 to 2,040 (middle 1,080) |
| Development fee reduction | 1,870 to 9,310 (middle 4,640) | 2.07% to 7.58% (middle 4.37%) | 1,870 to 9,310 (middle 4,640) |
| All five together | 7,600 to 19,500 (middle 12,700) | 7.25% to 19.3% (middle 11.8%) | - |

*The baseline row counts all homes permitted with no reform. Every other row counts the homes a reform adds to that, in the same simulated futures. The change against the baseline is worked out in each future, so its middle need not equal the middle homes divided by the middle baseline. Net added homes are shown where the saved run carries them (missing middle and transit-oriented density replace some existing homes); `-` means not in the saved run.*

*Accessory dwelling units: the headline counts detached ADUs, which the permit survey counts. By permit scope: 4,570 (1,970-9,030) counted by the permit survey; up to 6,330 if attached ADUs are reported as new units; 8,010 counting every locally authorized ADU.*

*What changed since the first results: [the restatement](docs/restatement_2026-12.md) lists each old and new value with its cause.*
<!-- /generated: results_pa -->

**How sure, and what it cannot tell you.** Pennsylvania's two ADU bills, HB 2186 and SB 1346, did not pass (session ended 30 Nov 2026); the tool keeps them as what-ifs. Permits, not finished homes. Five years only. No answer for one parcel. Not who lives in the homes or what they pay. Not whether towns comply. [Full list](docs/MODEL_AND_ASSUMPTIONS.md#5-limitations-and-known-edge-cases).

## Run it

**You need:** [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you, the version pinned in `.python-version`), Node 22.12 or later, and `make`, on macOS or Linux. On Windows, use WSL (Linux inside Windows). The checks run on Ubuntu on every push. The estimate and `make data` need no key or account.

**Install once.**

```
make setup
```

This installs the Python packages, the test browser and the web build tools. The first time takes a few minutes; after that, seconds.

Then pick one of three ways to run it.

**Way 1. Look around in about a minute (start here).** No download.

```
make site     # then open http://127.0.0.1:4173
```

This shows the results saved in the repository (`web/public/data/`) for every state listed at the top of this page. Every screen, export and brief works. To change an assumption, or to try a mix of reforms the site did not save, use way 2 or 3.

**Way 2. The full app on a small made-up state.** No download.

```
make app      # then open http://localhost:8000
```

The engine runs on your computer. Until a real state is built, the app opens Testland, a small made-up state, and says so at the top of the screen. Every control works, including changing assumptions.

**Way 3. The full app on a real state.**

```
make data STATE=PA    # download the public data and build the Pennsylvania pack
make warm STATE=PA    # optional: work out the slow cards in advance
make app              # then open http://localhost:8000
```

For another state, use its two-letter code: `VT`, `MA`, `WY`, `OH`, `NC`, `MI`, `OR`, `WA` or `ME`.

**How long it takes** (rough times on a laptop):

| Command | Time |
|---|---|
| `make setup` | a few minutes the first time, then seconds |
| `make site` | under a minute |
| `make data STATE=PA` | tens of minutes the first time, depending on your connection. A second run reuses the downloaded files and works offline |
| `make warm STATE=PA` | about 45 minutes (Massachusetts about 25, Vermont and Wyoming about 5). Without it, each slow card waits one to three minutes the first time it opens. A change to the code or to `assumptions/` makes the kept results stale |
| `make test` | about 2½ hours (unit tests about 50 minutes, browser checks about 1½ hours) |
| `make verify` | a little longer than `make test` |

`make all` runs setup, data, every check and the app in one go. Because it runs every check, it takes hours; start with way 1 or 2.

**Disk.** Leave at least 2 GB free. For Pennsylvania the downloads kept on disk take about 100 MB and the finished pack in `data/packs/PA/` about 10 MB; some national files are downloaded whole and deleted once the state's rows are taken. The installed tools take about 400 MB (`.venv/` and `web/node_modules/`).

### Optional extras

**Keys.** Copy `.env.example` to `.env` and fill in only what you want; the file explains each key. A free `CENSUS_API_KEY` makes the survey download of `make data` faster (the numbers are the same). An `API_DATA_GOV_KEY` adds FBI crime counts to the place profile.

**Background facts.** The facts in the Background drawer never feed the estimate. `make context STATE=PA` builds them; it needs `make data` for that state first. Its American Community Survey facts need a free `CENSUS_API_KEY` in `.env`; without it those facts show as "not in this build" and the rest still runs. `make context-sun STATE=PA` adds the sunny-yard facts; it takes hours per state and resumes where it stopped.

**Files saved by hand (Massachusetts, North Carolina).** A few state files refuse scripted downloads, and the build respects that. Pennsylvania and Vermont need none. Without them `make data` still finishes and its build notes say what is missing.

- Massachusetts: four files (the MBTA Communities status lists and the state's ADU survey). Open each address listed in `assumptions/ma_intake.yaml` in a browser and save the file under the name given there. Without them some Massachusetts tables are left out or thinner. Details: [`docs/modules/ma_intake.md`](docs/modules/ma_intake.md).
- North Carolina: the state's certified city population file. The North Carolina ADU benchmark uses it to find the cities the state law covers. Without it the 2020 Census stands in and the run notes say so. Save it under `data/raw/local/state_estimates/` with the name given in `src/visionhousing/data/sources/state_estimates.py` (`SAVED_FILES`); the build checks its SHA-256 before reading it. Washington's population file is downloaded by the build and checked the same way ([`DATA_PROVENANCE.md`](DATA_PROVENANCE.md)).

**Changing the code.** `make dev` gives live reload at http://127.0.0.1:5173. To refresh the no-server site (for example on Vercel) after a change, run `make warm` and `make export-static` for each state, then commit `web/public/data/`. `make export-static` also writes the state's census tract outlines (the map draws them inside a picked county) from its pack; `make tract-outlines` writes them for every pack.

## Check it

Run the tests: `make test` (offline, on small built-in synthetic states; no download needed). `make test-unit` runs the half without a browser.

`make verify` runs every check: lint, the tests, the licence audit, the secret scan, `make docs` (the generated tables in the documents match their records) and `make sbom-check` (the software bill of materials in `sbom/` matches the lockfiles). `make help` lists everything else.

## How to trust it

- **Ranges, not single numbers.** Results come from thousands of simulated runs. The spread is shown.
- **Nothing typed by hand.** Every number on screen is computed from fetched public data and the assumptions in [`assumptions/`](assumptions/).
- **Every number can be traced.** Each one links to its formula, its inputs and the assumptions behind it, with their sources where one exists (most assumptions are team judgement, and the ledger says so).
- **No AI in the estimate.** No AI model makes or changes any number, and every explanation on screen is written by fixed rules, except the optional AI features below, which are labelled. An optional Ask assistant (an Anthropic Claude model, off without a key) is told to answer questions only from the engine's own results and to cite them; there is no live quality score yet. It is the "Ask about this run" chat box and answers any question about the tool: how to use it, the reforms, the method, the data and the run's numbers. It runs in the live app, and on the public site when whoever runs the site switches it on: there it reads only the saved runs, has limits on questions and labels every answer "AI answer" (`ASK_LIVE=off` turns it off). When it is off or cannot be reached, the box says so in one line ([method](docs/methods/ask_assistant.md)). "Score a bill" (live app, same key) lets the AI propose which engine levers a real bill matches; a script checks every quote word for word, the reader confirms, and the engine makes every number ([method](docs/methods/bill_score.md)). An AI draft of the hearing brief and story (live app, same key) sits beside the fixed-rule brief, never in its place; a script removes any sentence with a number the engine did not write ([method](docs/methods/ai_brief.md)). Every tool, model and service the project uses is listed in [`DISCLOSURES.md`](DISCLOSURES.md).
- **Judgement beside the record.** ADU take-up is team judgement. Beside it, the tool shows take-up fitted to California's ADU permits as an upper reference, never as the headline. For missing middle, six cities that allowed 2 to 4 homes saw no measurable rise in five years; the method page shows that record beside the benchmark ([method](docs/methods/takeup_fit.md)).
- **Limits are stated.** The outcome is homes authorized by building permits, not homes finished. Five years only. No parcel-level predictions.

## Learn more

| Read | For |
|---|---|
| [User guide](docs/USER_GUIDE.md) | Using the screens, sharing and exporting |
| Model and Assumptions Overview: [PDF](docs/VisionHousing_Model_and_Assumptions_Overview.pdf) · [Word](docs/VisionHousing_Model_and_Assumptions_Overview.docx) | The model in plain words: purpose, assumptions, data, method with its equations, limits, sensitivity and who it is for |
| Policy Scenario Comparison: [PDF](docs/VisionHousing_Policy_Scenario_Comparison.pdf) · [Word](docs/VisionHousing_Policy_Scenario_Comparison.docx) | The five reforms compared, for readers who are not modellers |
| [Model and assumptions (full)](docs/MODEL_AND_ASSUMPTIONS.md) | How the numbers are made, and what the model cannot tell you, in full |
| [Technical appendix](docs/TECHNICAL_APPENDIX.md) | The full assumption tables, validation work and notes for each state |
| [Reform comparison (full)](docs/POLICY_SCENARIO_COMPARISON.md) | The same comparison with every table |
| [Restatement](docs/restatement_2026-12.md) | What changed since the first published results, and why |
| [Data provenance](DATA_PROVENANCE.md) | Every dataset, its publisher and licence |
| [Disclosures](DISCLOSURES.md) | Every tool, model, service, dependency and dataset used, with its licence |
| [Slide deck (PDF)](deck/VisionHousing_deck.pdf) | The approach, the findings and what they mean for policy, as slides (also on the site: <https://visionhousing.vercel.app/VisionHousing_deck.pdf>) |
| [Demo video](https://youtu.be/1mFJZAAsyh4) | A walk through the tool, under 5 minutes |
| [Software bill of materials](sbom/visionhousing.cdx.json) | Every dependency and its licence (CycloneDX) |
| [Challenge checklist](docs/COMPLIANCE.md) | Each requirement and where it is met |
| [Code notes](docs/modules/README.md) | One plain-language note per module |
| [Architecture](docs/ARCHITECTURE.md) | How the code fits together, its rules, and how to add a state, a data source, a variant or a card |

## Licence

Apache 2.0 — see [`LICENSE`](LICENSE). We chose it because it is permissive and carries an explicit patent grant, so public agencies, researchers and companies can reuse and adapt the code on clear terms. Data keeps its publishers' terms, listed in [`DATA_PROVENANCE.md`](DATA_PROVENANCE.md).
