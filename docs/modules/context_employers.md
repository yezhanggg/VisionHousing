# Jobs at large firms

Code: `src/visionhousing/context/indicators/employers.py`. Registry entries:
the `emp_` ids in `assumptions/context/indicators.yaml`. Sources:
`bds_county_firm_size`, `bds_county` and `cbp_county_size_classes` in
`src/visionhousing/data/sources.yaml`. Tests: `tests/test_context_employers.py`.
Part of the [state context layer](context.md): shown beside the estimate, never
used in it.

## What it shows

How many jobs in each county are at large firms, how many were created and
destroyed there over five years, and how many large establishments there are.
No public file names employers, so these are counts, not names. State layoff
notices are linked from the screens, not read by script.

Two words matter:

- A **firm** is a whole company, counted with all its locations in the
  country. A firm "with 500 or more employees" may have a small branch in the
  county.
- An **establishment** is one location (a plant, a store, an office).

| Source | What is read | Values (county) |
|---|---|---|
| Census Bureau Business Dynamics Statistics (BDS), county by firm size (release 2023, `bds2023_st_cty_fzc.csv`), and the all-firms county file (`bds2023_st_cty.csv`) | Firms with 500 or more employees: jobs and establishments on March 12; job creation and destruction, establishment openings (entry) and closings (exit) from one March to the next | Jobs at large firms (2023) and their share of all the county's jobs; establishments of large firms; jobs created and jobs destroyed in the latest year (2022-2023) and summed over 2018-2023; net jobs created over 2018-2023 (shown with the two counts); openings and closings over 2018-2023; the latest year's opening and closing rates |
| Census Bureau County Business Patterns (CBP), county files 2023 and 2018 | Each county's all-sector row: total establishments and the nine establishment-size columns (up to 1,000 or more employees) | Establishments with 250, 500 and 1,000 or more employees in 2023, and the change since 2018 |

Created and destroyed are always two numbers. Net jobs created is a third
indicator with its own formula, never shown in place of the two. It is not the
change in jobs at large firms: a firm that grows past 500 employees moves its
jobs into the class without creating any.

Each indicator holds one period per county, because the layer ranks values
by place code; the builder reads every year (the five-year sums use them), so
the yearly series can be written once the layer ranks per period.

Rates are the publisher's (in percent), divided by 100 to make a share. They
carry the count of large-firm establishments as `n`, so the layer's minimum
count (`suppress_below` in `assumptions/context/settings.yaml`) withholds a
rate built on very few establishments.

## Withheld cells

- The BDS writes `D` for a cell withheld to protect a firm's data and `N` for
  a cell it does not publish. They become `suppressed` and `missing`, never
  zero. A five-year sum with any withheld year is withheld. The share is
  withheld when either of its cells is.
- CBP writes `N` in an establishment-size class it withholds. The county's
  total establishment count still includes those establishments, so the
  number hidden is known: total minus every published class. `large_count`
  then decides:
  - nothing hidden, or every withheld class below the size asked for: the
    published classes are the exact count;
  - every withheld class at or above the size: the hidden establishments all
    count, and the count is exact;
  - withheld classes on both sides: the count is a range, written as the
    published classes with the label `floor` ("at least this much") and
    `low`/`high` from the published classes to the published classes plus the
    hidden ones.
- A change between 2018 and 2023 is shown only when both counts are exact;
  otherwise it is `suppressed`.
- A count of exactly zero is `true_zero`; a floor of zero keeps its range.

## Checks

- Every row passes the context row rules (`schema.check_row`).
- The test fixture (`tests/fixtures/context_employers/`) is a recorded excerpt
  of the publishers' own files for five counties (Allegheny PA, Addison and
  Bennington VT, Albany and Converse WY): public-domain rows, about 20 KB. It is
  written by `python -m visionhousing.context.indicators.employers
  record-fixture --raw data/context/_raw --out tests/fixtures/context_employers
  --counties 42003,50001,50003,56001,56009` (the zips carry a fixed time stamp,
  so recording again gives the same bytes). Expected values in the tests are
  the published cells or sums of them worked out by hand.
- The wall: no model package imports the layer; the builder imports nothing
  from the engine.

## Fetching

`python -m visionhousing.context.indicators.employers fetch [--raw DIR]`
downloads the four files (about 100 MB) through the project fetcher from the
registry addresses into `<DIR>/employers/` (default `data/context/_raw/`, not
in git). `visionhousing context build` reads them from `<raw>/employers/`, then
from `data/context/_raw/employers/`. With only one source present, its values
are built and the other's are listed as not built. The every-state table has
no employer rows (county values only).

## Limits

- Private employer firms and establishments only: government, the
  self-employed and most farm work are left out.
- BDS is built from business registers; it lags about two years (the 2023
  release came out in September 2025). CBP 2024 was not published when this
  was written.
- Firms and establishments move between size classes from year to year, so
  a change in a count is not the same as openings minus closings.
- BDS counts a firm's size across the whole country; CBP counts each
  location's own size. The two answer different questions and are shown side
  by side, never combined.
- Nothing here says why jobs came or went.
