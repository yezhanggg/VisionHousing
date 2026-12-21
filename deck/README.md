# Slide deck

The submission slide deck (at most 30 slides, PDF). It is generated, not typed: every number
on a slide is read from the tool's own results and listed, with the file or address it came
from, in `numbers.json`.

| File | What it is |
|---|---|
| `VisionHousing_deck.pdf` | The deck to submit: one 16:9 slide per page |
| `VisionHousing_deck.html` | The same slides as one web page (open it to review) |
| `numbers.json` | Every number on every slide, and its source file or address |
| `deck.css` | The slide styles; colours and type come from `web/css/tokens.css` |
| `screens/` | Pictures of the tool: the redesigned desktop panels and the phone layout for the interface slide, and six 1920 x 1080 views (JPEG, each under 400 KB) it falls back to |

The words live in `scripts/build_deck.py`, one block per slide, in order. The slides follow the tool's five answers (1 The question, 2 The answer, 3 Where and why,
4 How sure, 5 Use it); each slide's kicker names its answer.

Each slide makes one point. Its headline says the point in plain words; on the answer slides
the headline carries the run's own likely range (the baseline, all five together, each reform,
the county that gains most, the fee money per extra home), written from the record like every
other number. Under the headline sits one visual or a few short lines, in large type. The detail
behind a slide (tables, the longer sentences, the other drivers, the variants) is in its speaker
notes: hidden in the HTML and listed in `numbers.json` (`notes` and `detail`), every number in
them read from a record like the rest. Numbers are shown as a likely range with the middle
estimate. "What this means for a state" puts the main findings in one place, each line read
from a record an earlier slide shows; then come the next steps and a closing slide with the
links to the live tool and the code.

Numbers on the slides follow the tool's one display rule: three significant figures for homes,
dollars and percents of the baseline, homes written whole (the same writer the screens and the
brief use, in `src/visionhousing/explain/numbers.py`). Shares of draws and of back-test cases
keep whole percents.

Two slides read published documents. The evidence slide ("Two reviewers confirmed ...") counts
the rows of the public evidence register (`docs/evidence/register.csv`): facts confirmed by two
independent reviewers on the slide and, in its notes, the corrected readings, what is not yet confirmed and what could not be
read, and the confirmed rows by kind of source, each kind kept apart. The model-comparison slide
reads the second study's section of `docs/methods/robust_forecast_study.md`: the pass test, the
test origins and permit years, the number of independent periods, the county and state n, the
outcome and decision on the slide with a chart of the county table's typical error and coverage
(as a whole percent); the pass test, origins and n are in its notes.
R² is not shown; the page's own statement that it says nothing about calibration is quoted
instead. Without either document the slide shows a pending note.

The slides that say which of ADUs and fees adds more carry a speaker note (hidden in the
HTML, listed in `numbers.json` as `notes`): the line follows the saved runs and changes if a
correction to the ADU construction cost under review is adopted.

Each reform slide's footer carries the date the run's law and data were frozen (the run's
`as_of`), its seed and draws, and the first eight characters of its code, data and
assumptions hashes. A reform the run marks as not shown (for example transit-oriented density
in a state where too few stops have measured service) prints "Not measured", never a range of
zeros. The back-test lines say which check they are: the state range or the county ranges.

One slide sets the first edition against this one: the baseline and all five together, with the
three causes the table names most often (the others are counted and named in the table); every
row is in its notes. It reads
`docs/restatement_2026-12.json`. The new column is taken from the export's own records and
checked against the table: if the two differ, the slide says which rows and its footer says the
numbers are not final. A state the table does not hold gets a short note instead.

## Rebuild it

```
make export-static STATE=PA      # refresh the saved results first, when numbers change
uv run python scripts/build_deck.py --api http://127.0.0.1:8000
```

`--api` is optional. Without it the deck uses only the saved files in `web/public/data/`;
cards those files do not hold yet (evidence grades, the plausibility card, districts, the law
timeline) show a short "appears here once exported" note instead of a number. With it, the
running tool (`make app`) answers them. `--comparisons` also asks for the policy dials and the
data-ablation test, which is a long job on a large state.

`--screens` first photographs the tool (`make app`, the static site, or the address in
`--app`) with headless Chromium, along the path a first-time reader takes: all five reforms
on, the Why tab's decision view, its law map (the Map section's "Colour by: What the law
changes"), its "Drivers and limits" part (the jump link at the top of the Why tab), Philadelphia
County with its census tracts on the map and its full detail open ("Expand"; `--county` picks
another) and the comparison of all five (`#/compare/<ids>`). Compare runs every reform, so on the live tool it can take minutes. The pictures are the tool's own
screens, so every number in them is the tool's own text, as of the run the tool was serving.
Take them again after the final export:

```
uv run python scripts/build_deck.py --screens --api http://127.0.0.1:8000
```

The interface slide shows `screens/interface-desktop.png` and `screens/interface-phone.png`
(all five reforms on: at a laptop width with Allegheny County picked, its census tracts
coloured on the map, `--ui-county` picks another; and at a phone width); `--screens` takes
them too. Without both it shows the six views, and without those short text cards.

A slide whose numbers come from a saved run made before the final export says so in its
footer. The build stops if the deck has more than 30 slides or the PDF more than 30 pages.
The test `tests/test_deck.py` builds the deck from Testland, offline, and also from the saved
Pennsylvania files in `web/public/data/` (skipped when they are absent).
