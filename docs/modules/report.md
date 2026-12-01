# Module: Report writer (`src/visionhousing/report/`)

**What it does.** Writes one run as a brief a legislator can read (Markdown, or a print-ready HTML page), as CSV tables an analyst can check, or as the full JSON explanation.

**Why.** The Handbook asks for results people can take away. The brief and the screens must say the same thing, so the brief is drawn from the same explanation the interface reads (`visionhousing.explain`), and every number in it is cited to the engine.

## Command

```
visionhousing report --state PA [--reforms adu,fees,parking] [--format md|html|csv|json]
                     [--out PATH] [--seed 0] [--draws 2000] [--date YYYY-MM-DD|today|none]
```

- `--reforms`: comma-separated reform keys, or `none` for the baseline only. Default `adu,fees,parking`.
- `--out`: the file to write; for `csv`, the folder. Default `outputs/reports/<STATE>-<reforms>.<format>` (git-ignored).
- `--date`: the run date printed in the stamp. Default today; `none` leaves it out.

The same arguments give byte-identical files. Only the run date can differ, and `--date` fixes it.

## What the brief holds

1. Title and the banner "Decision support, not a forecast. Not an official state document."
2. **In one sentence**: the summary sentence and the three numbers (baseline, homes added, percent change) as likely ranges with the middle estimate.
3. **Each reform on its own**: verdict word, homes added, percent change and why the verdict, plus interval bars (HTML).
4. **All reforms together**: the waterfall (sum of parts, overlap removed, interaction added, combined).
5. One section per reform: verdict, the funnel table with what each step means, the top drivers, and what it cannot tell you.
6. **Where the added homes would be**: the ten counties with the most added homes (every county is in the CSV).
7. **What these estimates cannot tell you**, **How the ranges are made**, **Assumptions used** (every ledger entry behind the numbers, with low, central, high, kind and status), **Sources**, **How the headline numbers are worked out** (the engine's formulas), **Technical notes from the model**.
8. The stamp: code, data and assumption hashes, seed, draws, run date, the command that rebuilds it, and the disclaimer.

## Files

| File | What it does |
|---|---|
| `brief.py` | `brief_blocks(result, explanation, run_date)`: the brief as data, a list of blocks (title, banner, heading, paragraph, list, table, chart, stamp). Every text is a cited `Text` |
| `render.py` | `to_markdown(blocks)`, `to_html(blocks)`. The page has inline CSS, system fonts, no scripts and no outside requests; charts are inline SVG with an `aria-label` listing every value; print rules set US Letter pages and keep rows and charts whole |
| `tables.py` | `csv_tables(result, explanation, run_date)`: `summary`, `counties`, `funnels`, `drivers`, `assumptions`, `numbers`, `run`, at full precision. RFC 4180 quoting, CRLF line ends, UTF-8 byte-order mark |
| `writer.py` | `render(result, format, run_date)` and `write_report(result, format, out, run_date)` |

## Example

```python
from visionhousing.engine import run
from visionhousing.report import write_report

result = run("PA", ["adu", "fees", "parking"], seed=0)
write_report(result, "html", run_date="2026-11-22")  # outputs/reports/PA-adu-fees-parking.html
```

Open the HTML file in a browser and print it to PDF.

## How it is tested (`tests/test_report.py`)

- Golden opening of the Testland brief, and every expected section.
- The stamp holds the three hashes, seed, draws and date; with `--date none` there is no date.
- The must-cite check over every text in the brief; no number in the Markdown or the visible HTML text is outside the cited numbers (chart labels are checked against their records too).
- Every format is byte-identical for the same run; only the date line changes with the date.
- The HTML parses with the standard library's `html.parser` with every tag closed in order, one title, no scripts, links, images, imports or web fonts, and labelled SVG charts.
- The CSV tables are RFC 4180 with the byte-order mark and full-precision values equal to the engine's.
- The command line writes each format, writes all seven CSV tables, handles `--reforms none`, and fails cleanly on an unknown reform or a bad date.

## The two-page hearing brief (`hearing.py`)

For an analyst preparing a hearing memo: one state and one reform (or the package) on two US
Letter pages, written from the same run records the screens read, with the detail on a
labelled appendix page after them.

```
uv run visionhousing hearing-brief --state PA --reforms adu --static web/public/data
uv run visionhousing hearing-brief --state PA --reforms adu [--format html|md] [--out PATH]
                                   [--seed 0] [--draws 2000] [--date YYYY-MM-DD]
uv run visionhousing hearing-brief --state PA,MA,VT,WY --refresh-static web/public/data
```

`--reforms` takes reform ids, `package` (all five benchmarks) or `none`. The first form reads the
saved static export (its run file, `baseline-card.json`, `alternatives.json` and, for ADUs,
`adu-budget-grid.json`), so it works on a fresh copy of the repository after `make setup`, in
about a second; it holds the default runs only (no overrides, seed 0, 2,000 draws). The second
runs the engine and needs the state's data pack (`make data STATE=PA`); without the pack it
stops with a plain message that names the first form, not a traceback. The third writes every
saved run's brief and the baseline card into an export and records `schema_version`,
`baseline_card` and `hearing_briefs` in its `index.json`. The API serves the same page at
`GET /export/hearing?s=PA&r=adu`. The file the CLI writes keeps its style rules inline
(self-contained, opened from disk); the web copies (the API and the static site) link them
instead (`GET /export/hearing.css`, static `data/hearing.css`), because the site's Content
Security Policy allows styles only from the site itself.

The brief (at most two printed pages):

1. **The question**: how many more homes the state would likely authorize by building permit
   over the five projected years.
2. **The answer**: the engine's sentence and the likely ranges of the baseline, homes added and
   change (the headline's `shown` text), with **what the headline counts** (outcome accounting:
   the scope words, e.g. ADU "detached ADUs, which the permit survey counts", and the other
   scopes' ranges beside it).
3. **What it costs, and who bears it**, for every reform. The fee cut: fee revenue with no cut
   and with the cut, the change before any backfill, the part waived on homes that would be built
   anyway, fees still paid by the added homes, replacement funding (none by default), the net
   change, the public cost and net revenue lost per added home, and the share that reaches the
   added homes, all from the fiscal records (`fiscal_*`, `revenue_given_up`,
   `cost_per_added_home`); then who pays (the places that charge the fees, unless replacement
   funding is set), what the records cannot split (by recipient), and the backfill options run
   as named alternatives. Parking: the builders' private saving. ADU, missing middle and
   transit-oriented density: the engine's "No direct public cost" sentence. The ADU brief adds
   the budget-capped finance program tested on the same draws (the budget grid cell of the
   illustrative appropriation and award in the ledger, law change plus program): the
   appropriation, the net public cost paid by the state budget, the ADUs the program adds and the
   awards to owners who would have built anyway. In a package brief the reforms with no public
   cost share one list and the fee table keeps its key rows; the full table is in the appendix.
   Every cost field the brief reads is named once in `COST_ROWS` (the adapter), so a change in
   the engine's field names is one edit.
4. **What the law changes** (only when the "what this law changes" payload exists for the
   reform: the statewide share in each answer, the provision with its effective-date sentence,
   the unresolved share).
5. **Main drivers** (the top inputs moved one at a time; for a package, the waterfall),
   **what is unknown** (the first five) and **what the model cannot tell you** (the first six).
6. **Reproduce**: the run id; the quick check on a fresh copy (`--static web/public/data`, offered
   for the default runs of a real state); the full rerun after `make setup && make data
   STATE=..`; and the link that reopens the view.

The appendix starts on its own page and says so: **A. the baseline** card rows
(`api/baseline_view.py`), **B. alternatives at a glance** (the reform's named alternatives with
their likely range, the paired change from the benchmark and the status; added only when the
table is on disk or in the export; the old uncapped financing variants carry "old uncapped
variant: no appropriation limit" and the warning from `assumptions/cards.yaml`; a footnote,
`api.alternatives.DIFF_NOTE`, says the change is the middle of the draw-by-draw differences, so it
need not equal the gap between the two middles), **C. run
fingerprints** (the three hashes, seed, draws, cycle, the card's source), **D.** any further
unknowns and limits, **E.** the full money tables of a package, and, in the ADU and
missing-middle briefs only, **F. homes with a sunny yard**: one small chart of the four
sunny-yard days (a band for the range, a tick for the middle value), with the printed middle
value and range beside each day, the context badge ("not used in the estimate"), the basis
sentence with the tile count, and the largest limit. It reads the state's context records only
(`context.store.payload` for the API and the CLI; the saved `ST/context.json` for `--static`
and `--refresh-static`): the day order, labels, tests, basis and limits from the reply's `sun`
block, the texts from the state row's `text` and `range_text`, and the raw `value`, `low` and
`high` only to place the marks. The chart is background, so it never appears on pages one and
two. A state without sunny-yard records gets one "Not in this build" line instead.

**Gap words.** A value the brief cannot show is never a blank cell or a zero. It prints with
the same six words as the screens (`web/js/ui/gap.js`: "Nothing picked", "Unknown",
"Measured: none", "Not applicable", "Not in this build", "Working"; `hearing.GAP_WORDS`, and a
test keeps the two lists equal) and the same mark, drawn in the brief's own style rules (the
"Unknown" hatch, the dotted "Not in this build" box, the crossed "Not applicable" box). Where
it is used: a headline, cost or law cell with no shown text ("Unknown"); the middle of a
single value ("Not applicable"); an alternative with no saved run ("Not in this build"); no
baseline card ("Not applicable" for the synthetic test state, else "Not in this build"); a
missing cycle; the transit status's "Not measured" (its own words, with the "Unknown" mark).

Nothing is typed by hand: every number is a `shown` text, a card row, a table row or a budget-grid
cell. `tests/test_hearing_brief.py` checks that every number in the brief is a number of the run
reply (and, for every saved Pennsylvania run, of the run, card, table or grid), that the answer
table, scope and fee money rows equal the records, that every brief has its cost section, that
the provision line reads as sentences, that the quick reproduce command runs as printed, that a
missing pack gives a plain message, that `GET /export/hearing` equals the CLI, and that the
committed static briefs hold their run's id; that missing values print with the gap words and
their mark; and that the sunny-yard chart equals the context records, sits only in the ADU and
missing-middle appendix, falls back to one gap line, and adds under 4 KB to a brief.
`tests/e2e/test_hearing_links.py` prints the live briefs and every saved Pennsylvania brief
(the ADU and missing-middle ones with their chart) and counts at most two pages before the
appendix.
