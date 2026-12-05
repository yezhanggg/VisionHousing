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
| `screens/` | Six pictures of the tool (1920 x 1080 JPEG, each under 400 KB) for the Usability slide |

The words live in `scripts/build_deck.py`, one block per slide, in order. The slides follow the tool's five answers (1 The question, 2 The answer, 3 Where and why,
4 How sure, 5 Use it); each slide's kicker names its answer.

Numbers on the slides follow the tool's one display rule: three significant figures for homes,
dollars and percents of the baseline, homes written whole (the same writer the screens and the
brief use, in `src/visionhousing/explain/numbers.py`). Shares of draws and of back-test cases
keep whole percents.

One slide sets the first edition against this one, row by row, with the named causes. It reads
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
`--app`) with headless Chromium, along the path a first-time reader takes: the State screen with
nothing on (the five proposals), the Reform decision view, its law map ("Map shows: What the law
changes"), its "Why and limits" tab, the Philadelphia County profile (`--county` picks another)
and Compare. Compare runs every reform, so on the live tool it can take minutes. The pictures are the tool's own
screens, so every number in them is the tool's own text, as of the run the tool was serving.
Take them again after the final export:

```
uv run python scripts/build_deck.py --screens --api http://127.0.0.1:8000
```

Without all six pictures the Usability slide falls back to short text cards.

A slide whose numbers come from a saved run made before the final export says so in its
footer. The build stops if the deck has more than 30 slides or the PDF more than 30 pages.
The test `tests/test_deck.py` builds the deck from Testland, offline.
