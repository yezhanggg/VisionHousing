# Migration context

Code: `src/visionhousing/context/indicators/migration.py`. Registry entries:
the `mig_` ids in `assumptions/context/indicators.yaml`. Sources:
`census_popest_county_components`, `irs_soi_county_inflow` and
`irs_soi_county_outflow` in `src/visionhousing/data/sources.yaml`. Tests:
`tests/test_context_migration.py`. Part of the [state context layer](context.md):
shown beside the estimate, never used in it.

## What it shows

Who moves into and out of each county, from two public-domain federal files.
It says how many people moved, not why.

| Source | What is read | Values |
|---|---|---|
| Census Bureau population estimates, county components of change (Vintage 2025, `co-est2025-alldata.csv`, one national file) | Births, deaths, natural change, net international and net domestic migration for each year from July 2020 to July 2025, for every state and county | Per 1,000 residents: the five-year sum (÷ population on July 1, 2020) and the latest year (÷ the average of the two July populations, the publisher's own rate). States get the same values in the every-state table |
| IRS Statistics of Income county-to-county migration (inflow and outflow files, filing-year pairs 2019-2020 to 2023-2024) | Returns, people and adjusted gross income (AGI) of tax filers whose address moved between two filing seasons | Latest pair: returns and people moving in and out; returns in for each return out; net people per 1,000 people on the county's first-year returns; share from or to another state or abroad; AGI per return of arrivals and leavers; share of arrivals reported only in pooled rows. Five pairs: net people per 1,000. Flows table: every named county-to-county pair (local app only) |

Every IRS value says "tax filers" or "tax returns" in its title: people who do
not file a return are missing.

## Withheld cells

The IRS removes any cell under 20 returns (`-1` in the file) and does not name
a county-to-county pair under 20 returns; those moves are pooled into its
"Other flows" rows (same state, other states, abroad).

- A removed cell is written as `suppressed`, never as zero.
- When any part of a county's arrivals or leavers was removed, the county's
  arrival or leaver count carries the label `floor` ("at least this much").
- When the IRS dropped the whole "other states" total, the share from other
  states is `suppressed`; when it dropped only the "abroad" total, the share
  counts other states and is labelled `floor`.
- The pooled share says how much of the arrivals the named origins leave out.

The ratios use the latest pair and add earlier pairs only when the count
stays under the thin-data rule (`pool_years` in [the context layer](context.md));
the window and period are shown.

## Checks

- The latest-year Census rates equal the publisher's own rate columns.
- County components add up to the state's row (`county_sum_gap`; the files
  add up exactly, the acceptance bound is 1%).
- The tests use small made-up files in the publishers' exact layouts
  (column names, special codes, `-1`, a byte-order mark, Latin-1 names), so
  every expected value is worked out by hand. No real data is stored in the
  repository.

## Fetching

`python -m visionhousing.context.indicators.migration fetch [--raw DIR]`
downloads the 11 files through the project fetcher from the registry
addresses into `<DIR>/migration/` (default `data/context/_raw/`, not in git).
`visionhousing context build` reads them from `<raw>/migration/`, then from
`data/context/_raw/migration/`. With only the Census file present, the Census
values are built and the IRS values are listed as not built.

`top_flows(rows, county, direction=, k=)` lists a county's largest named
origins or destinations by count from the flows table; withheld flows are
left out, never ranked as zero.

## Limits

- Census components are model-based estimates; each vintage revises earlier
  years, the latest year most.
- IRS addresses are mailing addresses; a move is dated by the filing season,
  not the day. The IRS changed its matching from the 2022-2023 pair (about 5%
  more returns matched), so pairs are not fully comparable.
- County IRS totals do not add up to state totals (cells are removed at the
  county level only), so no IRS state value is shown.
- One value per county and indicator: the yearly Census series is read but
  only the latest year and the five-year sum are written.
