# VisionHousing — one-command workflow. Run `make help` for the list.

UV ?= $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)
STATE ?= PA
RUN := $(UV) run --locked
NPM ?= npm
DATA_OUT ?= web/public/data
# Tract profiles per state saved whole up to this many MB (before packing); over it they are saved
# compact. The folder's own budget (12 MB compressed, 60 MB ceiling) is in export_static.py.
TRACT_BUDGET_MB ?= 4

.DEFAULT_GOAL := help
.PHONY: help setup data test test-realdata lint format licence secrets verify app all clean-clone \
	web web-static dev export-static site warm context context-sun county-model tract-outlines

help:  ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-12s %s\n", $$1, $$2}'

setup:  ## Install Python deps (uv.lock, all groups), the test browser and the web build tools (npm ci)
	$(UV) sync --locked --all-groups
	$(RUN) playwright install chromium
	cd web && $(NPM) ci

data:  ## Fetch sources and build the state data pack (STATE=PA)
	$(RUN) visionhousing fetch --state $(STATE)
	$(RUN) visionhousing build --state $(STATE)

# The state context layer: background facts beside the estimate, never in it
# (docs/modules/context.md). The ACS fetch needs a free Census key in CENSUS_API_KEY,
# loaded from .env by uv; nothing is stored in git (data/context/ is ignored).
# The American Community Survey facts need a free CENSUS_API_KEY, read from .env when the file
# exists. Without a key those two lines say so and the build goes on without those facts.
ENV_FILE := $(if $(wildcard .env),--env-file .env,)

context:  ## Fetch and build the state context layer (STATE=PA; needs make data first; ACS facts need CENSUS_API_KEY)
	$(RUN) python -m visionhousing.context.indicators.migration fetch
	$(RUN) python -m visionhousing.context.indicators.employers fetch
	$(RUN) python -m visionhousing.context.indicators.screen fetch
	$(RUN) python -m visionhousing.context.indicators.hmda fetch --state $(STATE)
	-$(RUN) $(ENV_FILE) python -m visionhousing.context.indicators.acs fetch --state $(STATE)
	-$(RUN) $(ENV_FILE) python -m visionhousing.context.indicators.acs fetch --state US
	$(RUN) visionhousing context-sun-geometry --state $(STATE)
	$(RUN) visionhousing context build --state $(STATE)
	$(RUN) visionhousing context build --state US

# The sunny-yard sample reads elevation, canopy and building tiles one by one, so it takes
# hours per state; it resumes where it stopped (docs/modules/sun.md, "Sunny yards").
context-sun:  ## Measure the sunny-yard sample and rebuild the context layer (STATE=PA; long, resumable)
	$(RUN) visionhousing context-sun-yard sample --state $(STATE)
	$(RUN) visionhousing context-sun-yard aggregate --state $(STATE)
	$(RUN) visionhousing context build --state $(STATE)
	$(RUN) visionhousing context build --state US

# The national county model: a check beside the baseline, never in the estimate
# (docs/methods/county_model.md). It reads the national permit files, the county population
# file and the county outlines' centres (scripts/gen_county_shapes.py); `check` stops if the
# pre-registered rules or an input are missing. `score` is the long step (about 6 minutes with
# 4 processes; WORKERS changes the time, never a number). Run it after the last export-static,
# because `static` reads each state's saved baseline.
WORKERS ?= 4

county-model:  ## Test and fit the national county model, write US/county_model.json, refresh the docs
	$(RUN) visionhousing context county-model check
	$(RUN) visionhousing context county-model score --workers $(WORKERS)
	$(RUN) visionhousing context county-model fit
	$(RUN) visionhousing context county-model static --data $(DATA_OUT)
	$(RUN) python scripts/gen_docs_tables.py

test:  ## Run the test suite (offline; real-data checks excluded)
	@# Unit tests first (fast, the core logic), then the browser checks.
	$(RUN) pytest -m "not realdata" --ignore=tests/e2e
	$(RUN) pytest -m "not realdata" tests/e2e

test-realdata:  ## Check parsers against the live published files (downloads to data/raw)
	$(RUN) pytest -m realdata

lint:  ## Lint (with security and docstring rules) and check formatting
	$(RUN) ruff check .
	$(RUN) ruff format --check .

format:  ## Apply ruff formatting and safe fixes
	$(RUN) ruff check --fix .
	$(RUN) ruff format .

licence:  ## Fail if any dependency has a licence outside the allow-list
	$(RUN) python scripts/licence_audit.py

secrets:  ## Fail if a key, private key or home-folder path is in a published file
	$(RUN) python scripts/secret_scan.py

verify: lint test licence secrets docs sbom-check  ## Lint, tests, licence audit, secret scan, generated-docs check, SBOM check
	@echo "verify: all checks passed"

app: web  ## Build the interface, then serve the tool at http://localhost:8000
	$(RUN) visionhousing serve --host 127.0.0.1 --port 8000

web:  ## Build the interface into web/dist (Vite)
	cd web && $(NPM) run build

dev:  ## Live-reload interface at http://127.0.0.1:5173 plus the engine on :8000 (Ctrl-C stops both)
	@trap 'kill 0' EXIT INT TERM; \
	$(RUN) visionhousing serve --host 127.0.0.1 --port 8000 & \
	cd web && $(NPM) run dev

export-static:  ## Save a state's default results as JSON for the static site (STATE=PA; tract profiles kept under TRACT_BUDGET_MB)
	$(RUN) visionhousing export-static --state $(STATE) --out $(DATA_OUT) --tract-budget-mb $(TRACT_BUDGET_MB)
	$(RUN) python scripts/gen_tract_outlines.py --state $(STATE) --out $(DATA_OUT)

# The census tract outlines the map draws inside a picked county, one small file per county
# (web/public/data/tract-outlines/ST/), made from the pack's tract shapes (make data first).
tract-outlines:  ## Write the map's census tract outlines for every state pack (needs make data)
	$(RUN) python scripts/gen_tract_outlines.py --out $(DATA_OUT)

# The live app works out its slower cards (comparisons, switch ranges, alternatives, read next,
# budget grid) the first time each is asked for. `make warm` does that work in advance and keeps
# it in data/cache, so the first visit answers at once. Usual times on a laptop: Pennsylvania
# 30-40 minutes, Massachusetts about 10, Vermont and Wyoming a few, Testland about 1. Any
# change to the code or to assumptions/ makes the kept results stale; warm again after it.
warm:  ## Pre-compute the live app's slow cards for a state (STATE=PA; PA 30-40 min, VT/WY about 3 min)
	$(RUN) visionhousing comparisons --warm --state $(STATE)
	$(RUN) visionhousing switch-ranges --state $(STATE)
	$(RUN) python -m visionhousing.api.alternatives --state $(STATE)
	$(RUN) python -m visionhousing.api.law_changes --state $(STATE) --read-next
	$(RUN) visionhousing adu-budget-grid --state $(STATE)
	$(RUN) python -m visionhousing.api.cards --state $(STATE)

web-static:  ## Build the no-server site (reads web/public/data) into web/dist
	cd web && $(NPM) run build:static

site: web-static  ## Build and preview the static site at http://127.0.0.1:4173 (no engine)
	cd web && $(NPM) run preview

all: setup data verify app  ## setup -> data -> verify -> app

clean-clone:  ## Copy published files to a temp folder and run setup + verify there
	$(RUN) python scripts/clean_clone_check.py

.PHONY: docs
docs:  ## Fail if a generated document table is stale or a retired word is on screen
	$(RUN) python scripts/gen_docs_tables.py --check
	node web/scripts/word-check.mjs

.PHONY: ask-eval
ask-eval:  ## Ask the assistant's test questions with the scripted model on Testland (no key, no network)
	$(RUN) python -m visionhousing.ask.eval --dry-run

.PHONY: ask-live
ask-live:  ## Ask the question set with the real model (needs ANTHROPIC_API_KEY in .env; STATES=PA,NC; real states need LOCK=<lock folder>)
	$(RUN) $(ENV_FILE) python -m visionhousing.ask.eval --live $(if $(STATES),--states $(STATES),) $(if $(LOCK),--lock $(LOCK),)

.PHONY: test-unit test-browser sbom sbom-check
test-unit:  ## Run the offline tests without the browser checks (CI job "tests")
	$(RUN) pytest -m "not realdata" --ignore=tests/e2e

# CI sets BROWSER_MARK="not realdata and not perf_budget": the timing and layout-shift budgets
# (marker perf_budget) depend on the machine, so they run here, on a laptop, not on GitHub's runner.
BROWSER_MARK ?= not realdata
test-browser:  ## Run only the browser checks (needs npm ci and the Playwright browser)
	$(RUN) pytest -m "$(BROWSER_MARK)" tests/e2e

sbom:  ## Write the CycloneDX SBOM from uv.lock and web/package-lock.json to sbom/
	$(RUN) python scripts/sbom.py

sbom-check:  ## Fail if sbom/visionhousing.cdx.json is stale against the lockfiles
	$(RUN) python scripts/sbom.py --check
