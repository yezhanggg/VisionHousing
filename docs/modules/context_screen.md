# County screen

Code: `src/visionhousing/context/indicators/screen.py`. Registry entries: the
`scr_` ids in `assumptions/context/indicators.yaml`. Settings (periods,
weights, alternative weights, columns, colours, reference lines):
`assumptions/context/screen.yaml`. Tests: `tests/test_context_screen.py`. Part
of the [state context layer](context.md): shown beside the estimate, never used
in it.

## What it shows

A few background measures of every county, side by side, each placed within
its state. It describes places. It does not say a county is a good or a bad
place to build, and it does not say why a county changed.

| Column | Id | What it is | How it is calculated |
|---|---|---|---|
| Home value to family income | `acs_home_value_to_family_income` | Years of the middle family income the middle home value equals | ACS B25077 ÷ B19113, the county's own cells (built by [the ACS reader](context.md#acs-cells)) |
| Rent to household income | `acs_rent_to_household_income` | A year of the middle rent as a share of the middle household income | 12 × B25064 ÷ B19013 |
| Gross rent yield | `acs_gross_rent_yield` | A year of the middle rent as a share of the middle home value (labelled a stand-in) | 12 × B25064 ÷ B25077 |
| Two-bedroom Fair Market Rent to home value | `scr_fmr_two_bedroom_yield` | A cross-check on the gross rent yield | 12 × HUD's FY2027 two-bedroom Fair Market Rent ÷ B25077; where HUD sets rents by town (New England), the median of the county's town rents |
| Growth rank within the state | `scr_growth_rank` | Where the county's growth composite sits among the state's counties (1 = highest), always shown with its three parts and its rank band | see below |
| Population change per year | `scr_population_change_rate` | Compound yearly change, July 2020 to July 2025 | (P2025 ÷ P2020)^(1/5) − 1, Census population estimates (Vintage 2025) |
| Paid private jobs change per year | `scr_jobs_change_rate` | Compound yearly change, mid-March 2018 to mid-March 2023 | (jobs 2023 ÷ jobs 2018)^(1/5) − 1, County Business Patterns all-sector county rows |
| Units authorized per 1,000 homes, 2021-2025 | `scr_permits_per_1000_homes` | Five years of permits for every 1,000 homes in 2020 | 1,000 × units authorized 2021-2025 (the pack's permit table, read-only) ÷ 2020 Census homes |
| Net migration, five years | `scr_net_migration_rate_5y` | Net domestic plus net international migration per 1,000 residents | equals the two five-year rates in [the migration section](context_migration.md) added |
| Jobs at large firms (optional) | `emp_bds_large_firm_jobs_share`, `..._jobs_created_5y`, `..._jobs_destroyed_5y` | Shown once [that builder](context_employers.md) has written them; created and destroyed stay two numbers | see that note |

The words for every column (title, what, formula, denominator, caveat) come
from one place, the indicator registry, so the screen, the CSV and the API say
the same thing.

"Gross rent yield" is the title everywhere. The words "cap rate" appear only in
its caveat, as a denial: "Not a cap rate: no vacancy, taxes or upkeep, and
rented homes differ from owned homes." No net yield is built: an assumed
expense share would read as a claim.

## Growth rank

Three measured changes, each with its own period because the publishers
release on different calendars: population 2020-2025, paid private jobs
2018-2023, permits 2021-2025.

1. **Standardise.** Each part becomes a percentile rank among the state's
   counties that have all three parts: `(counties below + (ties − 1) / 2) /
   (counties ranked − 1)`, so 0 is the lowest county and 1 the highest. Raw
   rates differ in spread (permits per 1,000 homes range far wider than
   population change); after this step none counts for more just because its
   values are more spread out.
2. **Combine.** The growth composite (`scr_growth_composite`) is the weighted
   mean of the three percentile ranks. Weights are a judgement and live in
   `screen.yaml` (equal by default).
3. **Rank.** The growth rank is the composite's place within the state, 1 =
   highest; ties share the higher place.
4. **Band.** The rank is shown as "rank a-b of N": the lowest and highest rank
   over the equal weights and the three sets that leave one part out. The
   composite's range is built the same way.

A county missing any part is not ranked; the screen says which part is
missing. A missing rank is grey, never last.

### Sensitivity to the weights

`python -m visionhousing.context.indicators.screen sensitivity --state ST`
re-ranks the counties under each alternative in `screen.yaml` (each part
counted twice in turn; each part left out in turn) and reports, for each: every
county's rank, the Spearman rank correlation with the default ranks, the mean
and largest move in places, and how many counties move by more than
`shift_places` (3). Per county it also gives the lowest and highest rank over
every weight tried.

The report is generated from the built context folder each time it is run;
no figure from it is typed into this note. Read the band, not the single rank:
in a state with many counties a county's place can move by many places when
the weights change, even when the overall order changes little.

## Reference lines

Each line in `screen.yaml` says whether a county is at or below a stated value:
**yes**, **no** or **n/a**. A value whose 90% range (or rank band) crosses the
line, a value marked "this much or more" that could lie on either side, and a
missing or withheld value are all n/a; **n/a is never counted as yes**. Each
line carries its reason (for example "30% of income is the share HUD uses to
define a rent burden"; "three years of income is a long-used lending rule of
thumb, not a standard"). The screen also counts yes, no and n/a per line, and
how many counties are "yes" on every line so far, line by line.

## Colours and thin data

Each cell carries its rank within the state (1 = highest), its percentile (0
lowest, 1 highest) and a colour bin from the cut points in `screen.yaml`
(0.2, 0.4, 0.6, 0.8). For the growth rank the scale runs the other way (rank 1
is the highest county). A county with no value is grey. Every cell keeps the
record's `thin` flag (the count behind it stayed under the thin-data rule) and
its label (`proxy`, `at_least`).

## Rules

- Ratios come from the county's own cells, never from averaged tract medians.
- Withheld cells stay withheld: a jobs count the publisher withholds (`D`,
  `S`) is `suppressed`; a year missing from the permit table leaves the
  county's permit rate blank.
- The permit table is read from the state pack, read-only. Here it is a
  background fact, not an input to any reform; the context folder is outside
  every run fingerprint.
- A rank is not a count: the composite and rank rows carry no `n`, so a state
  with few counties is not withheld by the privacy rule.

## Commands

```
python -m visionhousing.context.indicators.screen fetch                     # County Business Patterns 2018 and 2023
make context STATE=PA                                                       # fetch ACS, migration, screen files; build PA and US
python -m visionhousing.context.indicators.screen table --state PA --out screen_PA.csv
python -m visionhousing.context.indicators.screen sensitivity --state PA --out screen_PA_weights.json
```

The two County Business Patterns files are the same ones the jobs-at-large-firms
builder reads (`data/context/_raw/employers/`), so nothing is fetched twice.
The Fair Market Rents are read from the pack download folder
(`data/raw/afford/`), written by `make data`.

## Limits

- The three growth parts cover different years; the screen prints each period.
- Population and migration are Census estimates, revised with each vintage.
- County Business Patterns counts private jobs where people work, adds noise
  to small counts, and leaves out government, self-employed and most farm jobs.
- Permit counts are partly estimated by the Census Bureau for offices that did
  not report.
- Fair Market Rents are set for vouchers (40th percentile of recent movers'
  rents) and cover a different period from the home values.
- The screen orders counties by measured changes. It does not explain them and
  says nothing about what comes next.
