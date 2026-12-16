# Home-purchase and home-improvement loans (HMDA context)

Code: `src/visionhousing/context/indicators/hmda.py`. Registry entries: the
`hmda_` ids in `assumptions/context/indicators.yaml`. Source: `cfpb_hmda_lar`
in `src/visionhousing/data/sources.yaml` (public domain, no key). Tests:
`tests/test_context_hmda.py`. Part of the [state context layer](context.md):
shown beside the estimate, never used in it.

## What it shows

Under the Home Mortgage Disclosure Act (HMDA), most mortgage lenders report
every loan application: where the home is, what the loan was for, what
happened to it, and whether the home is the borrower's main home, a second
home or an investment property. The Consumer Financial Protection Bureau
publishes the records each year, one row per application, with names removed.

| Id | Title | Formula |
|---|---|---|
| `hmda_purchase_loans` | Home-purchase loans made | Originated (action 1), first-lien (lien 1) home-purchase (purpose 1) loans on one to four units, latest year |
| `hmda_investment_purchase_share` | Share of home-purchase loans for investment properties | Those loans with occupancy type 3 ÷ all of them. Label `floor` |
| `hmda_second_home_purchase_share` | Share of home-purchase loans for second homes | Occupancy type 2 ÷ all of them. Label `floor` |
| `hmda_entity_borrower_purchase_share` | Share of home-purchase loans made to borrowers who are not people | Applicant sex 4 and age 8888 (both "not applicable") ÷ all of them. Label `proxy` |
| `hmda_home_improvement_loans_per_1000_owner_homes` | Home-improvement loans per 1,000 owner-occupied homes | 1,000 × originated home-improvement loans (purpose 2, main home, one to four units) ÷ years pooled ÷ owner-occupied homes (ACS B25003, 2020-2024) |
| `hmda_home_improvement_denial_rate` | Denial rate of home-improvement loan applications | Denied ÷ (originated + approved but not accepted + denied), same filters |

Levels: state (in the every-state table, for the states fetched), county and
tract. County and state values reach the static site; tract values stay in
the local app.

## What it cannot say

- **Investor-financed purchases are a floor.** A purchase paid in cash has no
  loan and never appears. Large investors mostly pay cash, so the share of
  purchases made by investors is likely higher than the share of loans. The
  values describe financed purchases, not who owns the homes; titles name
  loans, never owners.
- **Borrower type is inferred.** The public records carry no borrower type.
  Lenders report sex and age as "not applicable" when the applicant is not a
  natural person, so the entity share uses both codes together and is labelled
  `proxy`.
- **Occupancy is as declared** by the borrower.
- **Small lenders** below the reporting thresholds are missing.
- **Home improvement** counts loans, not projects: most improvements are paid
  from savings, credit cards or refinancing, none of which is counted here.

## How the counts are made

For each state and year, one extract is read from the HMDA Data Browser
(`ffiec.cfpb.gov/v2/data-browser-api/view/csv?states=ST&years=Y&actions_taken=1,2,3`):
every application that reached a decision, all loan purposes. The publisher
keeps this extract pre-built for every state and year; narrower extracts
(for example home improvement only) are built on request and were often cut
off by the host's one-minute limit when checked. The Data Browser serves the
three-year datasets for 2018-2022, the one-year datasets for 2023-2024 and the
snapshot for 2025, so earlier years include lenders' later corrections. The
extract is streamed and counted row by row, home purchases and home
improvement in one pass, with columns read by name; the rows are never written
to disk. Only a table of counts per census tract is kept, in
`data/context/_raw/hmda/<year>/<ST>_counts.csv` (git-ignored), with
`fetch_log.json` (bytes, checksum, rows, the shares of rows with a county
and a tract code, and the transport used).

**How the requests are sent.** Through the project's HTTP client (Python's
`urllib`), with the client name `visionhousing (open-source research tool)`, an
`Accept` header and a 2-second pause after each request. The robots file of
`ffiec.cfpb.gov` allows every client, but the host's network edge judges each
request by the client program and its headers together. On 2026-12-07 it
answered HTTP 403 to the Python client and let the same request through from
the `curl` program; on 2026-12-15 it let both through, and refused curl only
when an `Accept-Encoding: identity` header was added (so none is sent). After a
403, the fetch therefore sends the same request again with curl
(`CurlOpener` in `src/visionhousing/data/http.py`) and keeps curl for the rest
of that state: same client name, same headers, same pause, same checks. If curl
is refused too, or is not installed, the fetch stops with the 403.
`--transport urllib` turns the fallback off; `--transport curl` uses curl from
the start. curl is a system program (curl licence, MIT-style); the project does
not install it.

**The check.** Before a year is saved, the rows read are compared with the
publisher's own count for the same filters (the Data Browser's aggregation
reply for the same filter). Any difference stops the fetch. A row with no county code counts toward the state
only, so county values add up to the state minus the unlocated rows.

**Tract vintages.** Records for 2018-2021 use 2010 census tracts; 2022 onward
use 2020 tracts. Tract values pool 2022 onward only; county and state values
may pool every year from 2018.

**Pooling and withholding.** Shares and rates use the latest year and add
earlier years with the layer's thin-data rule (`pool_years`, windows and count
in `assumptions/context/settings.yaml`); the period and window are shown, and
a value that never reaches the count is flagged `thin`. The build withholds a
value built from fewer than `suppress_below` loans or applications.

**Basis.** Every value is `observed`: a count of published rows or a ratio of
two counts. HMDA is a census of reporting lenders, not a survey, so no margin
of error is given.

## Commands

```
uv run python -m visionhousing.context.indicators.hmda fetch --state PA   # 2018-2025; also VT, MA, WY
uv run python -m visionhousing.context.indicators.hmda check --state PA   # totals and located shares by year
visionhousing context build --state PA
visionhousing context build --state US                                  # state rows for the states fetched
```

The fetch pauses two seconds between requests and refuses to start below 15 GB
of free disk. A year already saved is skipped unless `--refresh`.

## Tests

`tests/test_context_hmda.py`: real rows for two small Vermont counties in 2025
(`tests/fixtures/context_hmda/`, 471 rows, needed columns only, recorded with
`record-fixture`) checked against the publisher's per-county totals and
against a plain reading of the filters; made-up rows for every rule (lien,
units, occupancy, unlocated rows, a tract outside its county); pooling,
tract vintages, withholding and the size limit on made-up count tables; the
fetch with a fake client (gzip, the publisher check, the disk floor, no
second fetch); and the words of every entry.
