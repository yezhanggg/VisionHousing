# Take-up card: judgement beside the record

Code: `src/visionhousing/api/takeup_card.py`. Words: `assumptions/validation_takeup.yaml`, block `words.card` (outside both pre-registered blocks). Numbers: `assumptions/calibration/takeup_fit.yaml` (written by `uv run visionhousing validate-takeup`) and the state's Assumption Ledger. API: `GET /api/v1/validation?state=XX` returns the card in `takeup_fit`; the static site holds it in `XX/validation.json`. Screen: `web/js/ui/takeup-card.js` on Methods & GitHub and in the home page's "Validation (back-test)" part. Tests: `tests/test_takeup_card.py`, `tests/e2e/test_alternatives_fitted.py`.

## What it is for

Two of the tool's most important numbers are team judgement: the share of feasible lots that add an ADU each year, and the share redeveloped as small apartment buildings each year. The take-up study compares them with what real places did (ADU permits in California cities, 2022 to 2025; 2-4 unit permits in six cities that allowed them). The card shows that comparison in plain words, so a reader can see how far judgement and the record are apart.

## What it shows

- A lead that says this is a comparison with the record, not a test the benchmark passed.
- One block per fit with three lines: **what was measured**, **what was bounded** (the feasible share is not measured, so it is given as a range of bounds, and the card says the bottom bound is the tool's own Pennsylvania model) and **the result**.
- ADUs: the fitted take-up range beside the benchmark's, tagged "upper reference, fitted to California" (the same words as the Alternatives sheet). It appears with the ADU alternatives as an upper reference; it never replaces the benchmark and is never named the "widest swing".
- Missing middle: the measured change is about zero and its interval is wide; no rate from it is used. It is kept as evidence only, with no alternative row. The interval is printed with the same rounding as the study's own line. Under the blocks: what a pooled effect of about zero means (the study's own sentences) and one line that puts the benchmark's pace in the record's own units.
- The two fingerprints of the rules fixed before the fit, the study file and the ledger ids.

## How it works

Nothing is fitted or sampled here. The module reads the study file and the ledger, writes each value as text with two significant digits (shares as percents; a tiny share as "about 1 in N") and fills the words. If the study file or its words are missing, the card is left out of the reply and the screen shows nothing.

## Limits

The card describes the study; the study's own limits apply (a bounded, not measured, feasible share; one period of homes; six cities and at most five years). See `docs/methods/takeup_fit.md`.
