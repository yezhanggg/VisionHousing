# Take-up fitted to real places (`validation/takeup_fit.py`)

## What it does

`visionhousing validate-takeup` turns two public records into evidence about the two
take-up rates that are team judgement:

| Fit | Record | What it writes | Used by |
|---|---|---|---|
| ADU | California's Annual Progress Reports (Table A2): ADU permits per one-unit detached home, years 3 to 6 after the state's 2020 ADU laws, over a feasible share that is bounded, not measured | a new ledger entry, `adu.takeup_feasible_annual_ca_fit` | one named alternative, `adu_takeup_ca_fit`, an upper reference |
| Missing middle | the six-city panel's pooled change in 2-4 unit permits per 1,000 homes a year, over feasible lots per home that are bounded, not measured | the bridge and the record in the study file only | nothing: evidence only, printed on the method page |

The benchmark entries `adu.takeup_feasible_annual` and
`missing_middle.redevelopment_hazard_annual` are never edited. Why the missing-middle fit is
evidence only, and how to read both: [`docs/methods/takeup_fit.md`](../methods/takeup_fit.md).

## Steps

1. `check_preregistration`: both rule blocks of `assumptions/validation_takeup.yaml`
   (`takeup_fit_adu`, `takeup_fit_mm`) must match their fingerprints in
   `assumptions/preregistration.yaml`, or nothing is read or fitted. The file's `use:` block
   (which fit feeds a variant) sits outside both fingerprinted blocks.
2. `read_adu_rows`: one pass over Table A2, in chunks: ADU rows, and the
   jurisdiction-years that filed any row.
3. `jurisdiction_rates`: the California study's own count rule; cities with at least 5,000
   detached homes and a report in every study year; rate = mean yearly permits per detached
   home. `statewide_rates` repeats the state's yearly rate as a check against the published
   plausibility table.
4. `engine_bounds`: one benchmark run of the Pennsylvania ADU and missing-middle reforms
   (seed 0, 2,000 draws; a heavy step, run it under the lock). Per draw: the state's feasible
   ADU lots / eligible lots (`adu_share_draws`), and feasible missing-middle lots in urban
   tracts / all homes there (`mm_lots_per_home_draws`). The 10th percentile of each is the
   bottom bound. A ratio is taken inside each draw, then summarised, never as a ratio of two
   percentiles. `outcome_space` also puts the benchmark in the records' own units.
5. `adu_entry`, `mm_entry`: the bridges (`weighted_quantile`, the bounds, a zero floor, four
   significant digits, PERT shape).
6. `build_document`, `write_results`: `assumptions/calibration/takeup_fit.yaml`.
7. `ledger_entries`, `ledger_block_text`, `write_ledger_block`: the fitted ADU entry between
   the `generated: takeup_fit` marker lines at the end of `assumptions/parameters.yaml`.
   `--check` compares the ledger with the saved file (`ledger_mismatches`) and writes nothing.

The price-adjusted functions (`ridge_fit`, `grouped_folds`, `cv_ridge`, `price_adjusted_fit`,
`price_adjusted_entry`) are written and tested on a fixture, but not used: the place-level
home values they need are not in this build. numpy only.

## Files

- Settings (words class): `assumptions/validation_takeup.yaml`.
- Output (engine class): `assumptions/calibration/takeup_fit.yaml` and the generated block of
  `assumptions/parameters.yaml`.
- Inputs: `data/raw/hcd_apr/` (from `visionhousing validate-california`), the Pennsylvania
  pack, and `assumptions/evidence/retro_audit_results.yaml`,
  `retro_current_pool_results.yaml`, `retro_design.yaml`.
- Variant: `adu_takeup_ca_fit` in `assumptions/variants.yaml`; its Alternatives row is marked
  `basis: fitted` in `assumptions/alternatives.yaml`, so the server tags it "fitted to real
  places" and never names it the widest swing (`api/alternatives.py`).
- Tests: `tests/test_takeup_fit.py`.
