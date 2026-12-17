# Module: the Ask assistant (`src/visionhousing/ask/`)

**What it does.** The chat box "Ask about this run" (the page's only way to ask; no suggested questions, no rule-based answers). A language model (an Anthropic Claude model) answers a plain question, but it may read the tool's results only through a fixed set of *tools*, and every number and source in its answer must come from a tool result in the same chat. The whole loop runs on the server. How it was built, checked and limited, and what is sent to the model provider: [the method page](../methods/ask_assistant.md).

**Why.** The screens hold many numbers and many caveats. A reader can ask in their own words and still get the engine's own numbers, with the run id and the sources to check them.

**What it never does.** It never feeds the estimate. Nothing that makes a number imports this package, and this package and `assumptions/ask/` are left out of every run fingerprint and cache key (`engine/hashes.py`, class `ask`; tested in `tests/test_hashes.py`). Adding it, or changing its words, moves no run id and no cache.

**What it answers.** Any question about the tool: what it is, how to use each screen and control, the five reforms, the method and assumptions, the data sources, the limits, how to run it, what a number means, and the run's own numbers. The standing instructions (`assumptions/ask/prompt.yaml`) send how-to, method and word questions to the document search, which reads the README, the disclosures, the data provenance file and every page under `docs/` (the user guide, the model and assumptions overview, the scenario comparison, the method pages), with the pages written for readers ranked first. A question about anything else gets one polite line.

**Off without a key.** It runs only when the server's environment holds `ANTHROPIC_API_KEY`. Otherwise, and whenever it cannot be reached, the box says "The assistant is not available right now." and keeps the question in its text box to try again; it gives no other answer.

## Terms

- **Tool**: a Python function the model may ask the server to run. Its words (name, description, input) live in `assumptions/ask/tools.yaml`; its code is an *executor* in one of the modules of `ask/tools/`.
- **Envelope**: the one shape of every tool result: `status` (`ok`, `not_found`, `unavailable`, `busy`), `facts`, `run`, `sources`, `notes`, `say_exactly`, `how_to_answer`. A fact copies one engine record: a label, the engine's own rounded text (`shown`), either P10 / P50 / P90 or one `value` (never both, never a lone middle value), unit, period, formula, assumption ids, source ids, data tier.
- **Round**: one request to the model. One ask has a few rounds at most; the last may not call a tool.
- **Dry run**: the question set asked with a scripted model instead of the real one: no key, no network.

## The parts

| Module | What it does, in plain words |
|---|---|
| `settings.py` | Reads every limit, the model id, the model service's address and every sentence the assistant is given from `assumptions/ask/settings.yaml` and `prompt.yaml`. The `VISIONHOUSING_ASK_MODEL` variable can replace the model id. The key is not a setting |
| `client.py` | Talks to the model service. One method, `create`, sends the system text, the tools, the messages, which tools may be used and the token cap, and returns the reply. The real client posts JSON with Python's own `urllib` and the operating system's trust store, so it adds no dependency (the vendor's Python kit pulls in packages under licences the project does not accept). It reads the key from the environment at each call, never stores or logs it, and strips it from every error. One retry on a busy or failed service. Only an `https://` address; a redirect is never followed |
| `fake.py` | A scripted stand-in for the model, for tests and dry runs. It records every request, so a test can check what was sent |
| `limits.py` | Counters in memory: asks per client address in a time window, model requests per day for the whole server (a retry counts too), and asks running at once (one more gets 429 `busy`). Over a limit: a 429 reply with the wait. They keep no question |
| `prompt.py` | Builds what each request carries: the standing instructions (marked for prompt caching), a short uncached note of what is on screen (state, thin-data flag, reforms, setting, screen, county) and the tool list. On the last round it adds "Tool limit reached. Answer now with the facts you have." |
| `loop.py` | `run_ask`: ask the model, run the tools it asks for, send the results back, repeat until it answers or the round limit; return the answer, one step per tool call (tool, input, status, sources, run id), the run ids, the model id, the rounds, the token counts and why it stopped. Logs counts only |
| `request.py` | The request checks both servers share: the turns (`check_messages`), the screen context (`check_context`) and the state's name and thin-data flag (`state_row`). No web framework is imported, so the hosted function runs exactly the same checks |
| `routes.py` | The two web addresses (below), added to the app by the short shim `src/visionhousing/api/ask.py`. Same context checks as `POST /answer`, plus a shape check: the screen from a fixed list, a five-digit county code, override keys that are ledger ids |
| `saved_site.py` | The tools' reader on the hosted site: it answers each app address the tools use from the files the static site serves (`web/public/data/`, the back end's own replies saved by `visionhousing export-static`), the same file for the same address as the static page (`web/js/lib/api.js`). Anything not saved (changed assumptions, a mix of reforms, a trace) is a 404 with the page's local-app line, so the tool says it is not in the tool's data. Copies values; works out none |
| `hosted.py` | The hosted site's assistant (`/api/ask`, below): the same instructions, tools, checks, loop and model client as the server, over `saved_site.py`, with the `hosted:` settings, the kill switch and its own counters |
| `tools/envelope.py` | Builds, checks and trims the envelope. A tool result longer than the limit loses rows from the end and says how many |
| `tools/registry.py` | Pairs each `tools.yaml` entry with its executor; fills `state` from the screen when the model leaves it out; catches a failing tool (the model gets `unavailable`, only the error's kind is logged) |
| `tools/_common.py` | Shared steps of the engine tools: copy records into facts, name the run, list the sources. Where an address gives only numbers, `shown` is written by the engine's own formatter (`explain.numbers.show`), so the digits match the screens |
| `tools/catalogue.py` | States and reforms, one ledger entry, the data sources (provenance, report card, "reproduce this number") |
| `tools/results.py` | A reform's result, a comparison of reforms (with paired win shares), the baseline |
| `tools/why.py` | Drivers (falls back to the precomputed switch when the drivers run is busy), limits and grades, the two confidence signals |
| `tools/options.py` | Alternatives, the lever card, the ADU budget grid (tested cells only, never interpolated), the take-up fit (always "upper reference", benchmark first) |
| `tools/law.py` | Law status per provision (a bill is labelled "bill, not law"; status, dates, check date and read link come from the record), and the cross-state evidence records |
| `tools/places.py` | A place profile (by name or code; two places of one name: ask which), the context layer (background, never in the estimate), the county model (always "a check beside the baseline, never the estimate") |
| `tools/screen.py` | `ping_context`: what is on screen, as the server checked it. The smallest tool, and the worked example of the contract |
| `docs_search.py`, `tools/search_docs.py` | `search_docs`: plain word-match search (BM25, written in Python; no model, no saved index) over the README, the disclosures, the data provenance file and every page under `docs/`. The passages are cut at headings (at most `passages.max_chars` characters each; a table of terms gives one passage per term) and built in memory at first use, then rebuilt when a document changes (looked at again at most every `recheck_seconds`). Local paths, e-mail addresses and key-like strings are replaced before cutting. It never reads private or hidden folders, `.env` files, anything `.gitignore` leaves out, or links that lead outside the repository. Pages written for readers (the user guide, README, glossary, model and method pages, disclosures, data provenance) carry a weight above 1 (`ranking.weights`), so they come before a module note that matches as well. Each passage comes back with a `path#anchor` source id and the line "quote, do not extend"; no hit gives "Not found in the project documents." Settings in `assumptions/ask/docs_search.yaml` |
| `eval/` | The question set and the strict scorer: `spec.py` (question format and checks), `resolve.py` (runs a question's truth calls and fills in the expected values), `score.py` (the scorer), `fake_model.py` (the dry run's scripted model, which answers only from real tool results), `run.py` and `__main__.py` (dry and live runs, saved transcripts, rescoring). See [the method page](../methods/ask_assistant.md#how-it-was-trained) |
| `bill/settings.py` | "Score a bill": reads `assumptions/ask/bill_score.yaml` (limits, the official legislature sites with their robots verdicts, the levers, the model's words, plain messages) and checks its shape |
| `bill/text.py` | Turns an official bill page into plain text (struck-out words, scripts, line numbers and page footers left out) and finds a quote word for word: only white space and typing marks are evened out, and the reader is shown the bill's own characters |
| `bill/fetch.py` | Reads one bill page from an official legislature site only (listed hosts and paths, https, no redirect, HTML or text, size cap), at least one second apart per host, with a generic user agent; keeps the text in memory under its fingerprint |
| `bill/propose.py` | The one model request: the standing instructions, one reply form whose schema is the strict JSON the checks expect (forced with `tool_choice`), the lever list and the bill text between fixed markers |
| `bill/check.py` | The script checks: the reply's shape, every quote word for word, every number (written in the quote and within the lever's bounds); then the confirmed levers, checked again, as the engine's reforms and assumption settings, with any two reforms that reach the same lots named |
| `bill/routes.py` | The four "Score a bill" addresses (below), added by `routes.register`; they share the assistant's model, key rule and limits |
| `brief/draft.py` | The AI draft of the hearing brief and story: reads `assumptions/ask/ai_brief.yaml`, builds the facts from one engine run (the fixed-rule hearing brief's own words and numbers), sends ONE model request with a forced reply form, and replays recorded replies (`VISIONHOUSING_AI_BRIEF_REPLAY`) for tests and demonstrations |
| `brief/check.py` | The number check: every number in the draft (digits and number words) must appear in the facts' own text; a sentence with any other number is removed whole and listed with the numbers that failed |
| `brief/routes.py` | The two AI-draft addresses (below), added by `routes.register`; they share the assistant's model, key rule and limits |
| `tools/scenarios.py` | Analyst tools: `run_scenario` (reforms, changed assumptions and cycle of the analyst's choice, run by `POST /run`) and `compare_scenarios` (two to four named scenarios through `POST /compare`). The engine checks every changed assumption; the tools copy its records and never subtract ranges |

## The tools

<!-- generated: ask_tools -->
*Generated from `assumptions/ask/tools.yaml` (the words the model sees) and the `EXECUTORS` of each module in `src/visionhousing/ask/tools/`.*

| Tool | Module | What it returns |
|---|---|---|
| `list_states_and_reforms` | `catalogue.py` | List the states this build holds (with a tag for thin-data states and made-up test states) and every scenario the tool can run: the five benchmark reforms, state bills and extra scenarios, each with its id and kind. |
| `get_reform_result` | `results.py` | The likely range (P10 to P90, with the middle P50) of homes a reform adds over the five-year period (each fact's "period"), authorized by building permits, on top of the baseline; the change from the baseline in percent; the headline sentence; the effect word. |
| `get_baseline` | `results.py` | The baseline: its likely range of homes permitted over the five-year period (each fact's "period"; state, or one county), homes permitted in the last three years, which projection rule it uses and its typical miss on past years. |
| `compare_reforms` | `results.py` | Two to six reforms side by side: each one's likely range alone, the range of all of them together, and, for benchmark reforms, the share of modeled draws in which one adds more homes than another (worked out draw by draw). |
| `get_drivers` | `why.py` | Why a reform's result is what it is: the inputs that move it most, each moved alone from its low to its high value (the engine's own sentences), and the result they move. |
| `get_alternatives` | `options.py` | "What if" for a benchmark reform: each named alternative (other financing, timing, counting rules, capacity screen, market choice, a fitted take-up row), its own likely range and its change against the benchmark worked out draw by draw, with the share of draws below and above. |
| `get_lever_card` | `options.py` | The lever card of a reform: the stage where most of the potential is lost, who acts there, the question to ask locally, and the paired effect of each lever (financing, timing, cost). |
| `get_adu_budget` | `options.py` | The illustrative ADU program grid: for a target number of added ADUs and a budget, the tested options (law change, program, both) that meet it, the share of draws meeting the target, the added homes and the net public cost. |
| `get_limits` | `why.py` | What the estimate for a reform cannot tell: the general limits, the baseline's limits, the reform's own limits and notes, whether it is measured statewide, and the evidence grade (A to D) of the headline numbers. |
| `get_confidence` | `why.py` | Two separate signals for a state: how the baseline's past ranges did against what was really permitted, and how much outside evidence exists for each reform type. |
| `get_law_status` | `law.py` | Law and bill records for a reform or a named bill in a state (or one county or town): whether each is law or a bill, its status, start and end dates, the date it was checked, its citation and link. |
| `get_state_evidence` | `law.py` | Cross-state records: verified laws and studies of one state, its row of the state-by-policy-type matrix, and (with policy_type) the evidence library of places that made a change and what was measured after. |
| `get_place_profile` | `places.py` | A county or tract profile: one line per section (people, homes, jobs, permits, cost, zoning, transit, hazards, ...), or one section's facts with period and source. |
| `get_place_context` | `places.py` | Background measures of a state or one county (homes per resident, rents against home values, migration, jobs at large firms, investor loans, sun on yards), each with period, formula and source. |
| `get_county_model` | `places.py` | The national county model: a second, separate likely range of homes permitted over the five-year period (each fact's "period") for the state (and the rate for one county), beside the shipped baseline. |
| `get_takeup_fit` | `options.py` | The take-up fit: how the team-judgement take-up rates compare with what real places did (ADU permits in California cities; 2-4 unit permits in six cities), and the fitted ADU row of the alternatives. |
| `get_assumption` | `catalogue.py` | One Assumption Ledger entry by its id (such as adu.loan_share), or the entries matching some words: low, central and high value, unit, kind, source, rationale and status. |
| `get_data_sources` | `catalogue.py` | Where the data come from (publisher, version, read date, licence, limits), which inputs the state has, assumes or misses, and, for one record id, the command that rebuilds it. |
| `search_docs` | `search_docs.py` | Search the project's own public documents (the user guide, README, glossary, model and assumptions overview, policy scenario comparison, method pages, disclosures, data provenance and module pages) by plain word match; the pages written for readers come first. |
| `run_scenario` | `scenarios.py` | Run one scenario of your own through the engine: reforms (ids from list_states_and_reforms, or "package", or "baseline"), changed assumptions (ledger ids, each set to "l" low, "c" central, "h" high or a number inside its bounds; find ids with get_assumption) and the housing cycle (low, central or high). |
| `compare_scenarios` | `scenarios.py` | Two to four scenarios of your own side by side, each with a short label, its reforms, changed assumptions and housing cycle, run by the engine on the same state, seed and draws. |
| `ping_context` | `screen.py` | Return the state, reforms and screen the person is looking at now, as the server checked them. |
<!-- /generated: ask_tools -->

Every tool reads the app's own address in memory (`ToolContext.get` / `post`, through `api.answers.app_caller`), so a fact is the JSON a screen reads. No tool adds, subtracts or divides a number. Runs use the screen's overrides and setting, seed 0 and the default draws: the same run the screen shows.

## Web addresses

| Address | What it does |
|---|---|
| `GET /api/v1/ask/status` | `{available, model, reason}`: `available` is true only when the server's environment holds the key (`reason: "no_key"` otherwise). The key is never in a reply |
| `POST /api/v1/ask` | Body `{messages, context}`; runs the loop; replies `{answer, steps, runs, model, rounds, usage, stop}`. Errors: 400 `invalid_request`, 429 `rate_limited` / `daily_cap` (with `Retry-After`), 503 `ask_unavailable` (no key) / `ask_failed` (the model service failed) |
| `GET /api/v1/bill/status` | "Score a bill": whether the AI part is on, the official sites (with robots verdicts and example bills), the levers, the text limits and the footer words. Answers with or without a key |
| `POST /api/v1/bill/fetch` | Body `{url}`; reads one bill page from an official legislature site; replies its title, text, size and `text_id` (fingerprint). No AI. Errors: 400 `not_official` / `no_fetch`, 429 `fetch_limited`, 502 `failed` |
| `POST /api/v1/bill/propose` | Body `{state, text}` or `{state, text_id}`; one model request, then the script checks; replies `{proposals, not_checked, not_mapped, rejected, over_limit, duplicates, text_id, model, usage, footer}`. Errors: 400 `too_short` / `too_long`, 409 `gone` (fetch again), 429 as the assistant, 503 `bill_unavailable` (no key) / `bill_failed` / `bad_reply` |
| `GET /api/v1/ai-brief/status` | AI draft: `{available, model, reason, words}`; available with the key, a test model, or recorded replies (`reason: "recorded"`) |
| `POST /api/v1/ai-brief` | Body: the scenario `{state, reforms, overrides, preset}`. Runs it through `POST /run`, asks the model once, checks every number; replies `{brief, story, removed, counts, mode, model, run_id, scenario}`. Errors: 400 `invalid_request`, 429 as the assistant, 502 `run_failed` / `bad_reply`, 503 `ai_brief_unavailable` (no key) / `ai_brief_failed` |
| `POST /api/v1/bill/scenario` | Body `{state, text or text_id, picks}`; the confirmed levers checked again; replies `{reforms, overrides, picks, dropped, conflicts}`. No AI. The page then runs the scenario through `POST /run` and the map, as for any scenario |

Details in [api.md](api.md#the-ask-assistant).

## The hosted site (`/api/ask`)

The public site is the static build: no Python server and no engine. The host (Vercel) runs one
small function beside it, `api/ask.py` at the repository root, so the Ask box there can be the
AI assistant too. It is the same assistant: `api/ask.py` only reads the request and hands it to
`hosted.handle`, which uses the standing instructions, the tool words, the tools, the request
checks, the loop and the model client above, unchanged. The tools read the run files the site
already serves (`saved_site.py`), so every number and run id it can cite is one a reader can open
on the site.

| Address | What it does |
|---|---|
| `GET /api/ask` | `{available, model, reason}`; `reason` is `off` (switched off), `no_key`, `no_data` (no address for the run files) or none |
| `POST /api/ask` | As `POST /api/v1/ask`. Errors: 400 `invalid_request`, 413 (request too large), 429 `rate_limited` / `daily_cap` / `busy` (with `Retry-After`), 503 `ask_unavailable` (off, no key) / `ask_failed` (the model service or anything else failed) |

- **Settings.** `hosted:` in `assumptions/ask/settings.yaml`: the model id (`claude-sonnet-5-5`),
  4 rounds, 1,024 output tokens per reply, a 20-second wait per reply and no retry, 10 questions
  per visitor address in 10 minutes, 300 model requests per day, 4 asks at once, a 64 KB request
  limit. The question limit (500 characters) and the earlier-turn limits are the server's.
- **How far the limits reach.** The counters live in the memory of one running copy of the
  function. The host can run several copies and starts fresh ones, so each limit holds per copy,
  not for the whole site. The hard limit on cost is the monthly spending limit set in the model
  provider's console.
- **The key.** `ANTHROPIC_API_KEY` is a server-side variable of the host. It is read by the model
  client at each call; it is never a `VITE_` variable, so it never reaches the page, and it is
  never in a reply or a log line. Only counts and error kinds are logged, never a question, an
  answer or an address.
- **Where the run files come from.** `ASK_DATA_ORIGIN` (an `https://` address) when set, else the
  site's production address the host provides (`VERCEL_PROJECT_PRODUCTION_URL`), plus `/data/`.
  A preview build therefore reads the production site's files. `ASK_DATA_DIR` (a folder) is for a
  local check. Files read are kept in memory (`data_cache_mb`).
- **Turning it off.** `ASK_LIVE=off` in the host's environment (no new build; it takes effect on
  the next request once the host picks up the change), or `VISIONHOUSING_ASSISTANT=off`, or no
  key. The box then says in one line that the assistant is not available.
  `hosted_ask: "off"` in `assumptions/static_site.yaml` (or `VISIONHOUSING_HOSTED_ASK=off`) builds
  a static page that never asks; `assistant: "off"` builds one with no model-backed part at all.
- **When an ask fails.** Off or out of reach (switched off, no function, no network): the one
  "not available" line, and the question goes back to the text box. A limit, the daily cap or a
  service failure: its plain words, with "Try again" where it helps. No other answer.
- **The documents.** The function's bundle keeps `README.md`, `DISCLOSURES.md`,
  `DATA_PROVENANCE.md` and `docs/` (`vercel.json` leaves out only web, tests, deck, sbom, scripts
  and data), so its document search reads the same pages as the local server.
- **Same address.** The function answers on the page's own address, so the page's content rules
  keep `connect-src 'self'`.

## Settings files (`assumptions/ask/`)

`settings.yaml` (model and limits), `prompt.yaml` (the standing instructions and plain messages; words only), `tools.yaml` (each tool's words and input schema; the sentences the tools add), `docs_search.yaml` (the search's file list and settings), `eval.yaml` (scoring words, tolerances, targets), `questions/` (the question set). `ai_brief.yaml` (the AI draft: limits, the model's instructions, the reply form, the page's words). `bill_score.yaml` ("Score a bill": limits, official sites and their robots verdicts, levers with their reforms, fixed settings and number bounds, the model's words, plain messages). None holds a number about housing. All are outside every run fingerprint.

## Tests

`tests/test_ask_loop.py`, `test_ask_envelope.py`, `test_ask_tools.py`, `test_ask_docs_search.py`, `test_ask_eval.py`, `test_ask_questions.py`, `test_hashes.py` (fingerprints), and in the browser `tests/e2e/test_ask_chat.py`. The hosted site: `tests/test_ask_hosted.py` (the saved-file reader on a small folder and on the committed site files, every tool over them, the status, kill switch, rate limit, daily cap, busy, bad requests, the real client with a mocked service that never echoes the key, and `api/ask.py` itself) and the hosted cases in `tests/e2e/test_ask_chat.py` (the answer comes from `/api/ask` and says it is an AI answer; off, missing or unreachable, the box shows its one "not available" line and no other answer). "Score a bill": `tests/test_bill_score.py` (hand-written replies in the service's shape and a made-up bill in `tests/fixtures/bill_score/`) and `tests/e2e/test_bill_score_ui.py`. AI draft: `tests/test_ai_brief.py` (a hand-written reply in `tests/fixtures/ai_brief/` with two invented numbers the check must remove) and `tests/e2e/test_ai_brief_ui.py`. Analyst tools: `tests/test_ask_scenarios.py`. The live question set runs with one command once the key is in `.env`: `make ask-live` (real states also need `LOCK=<lock folder>`). All run offline with the scripted model; none needs a key.
