# State rights in the no-reform case: the law side (`law/state_rights.py`)

## What it does

Some state laws already do part of what a benchmark reform asks, and start inside the
five-year window. Then the law holds in the no-reform baseline as well as under the reform
(the tool's current-law rule: an enacted law with a later start date applies from that date in
both). The benchmark must count only what goes beyond it.

North Carolina is the one case in this edition:

- **ADUs.** G.S. 160D-917 (Session Law 2026-59, section 44): every city of 50,000 people or
  more outside the coastal area must allow at least one ADU for each single-family detached
  home, attached or detached, with no minimum parking. It applies to ADU applications from
  January 15, 2027.
- **Parking.** G.S. 160D-702(c)(2a) (Session Law 2026-39): from January 1, 2027 no zoning
  rule may require a minimum number of parking spaces, except in the coastal area.

This module answers three questions, from files only. It holds no legal number.

1. **Does the state have rights in the no-reform case?** `application(state)` returns the
   state's block in `assumptions/law/statutory_rights.yaml` (`nc_application`), or nothing.
   `application_states()` lists every state with a block; the pack's crosswalk step builds
   the place tables only for them.
2. **Is the right in force?** `right_in_force` reads the dated records of the provision
   (`state_records`: `assumptions/law/timeline.yaml` and the state's own law file, one per
   id). A right counts only when a verified record has it in force on the block's read day
   (July 1) of the window's first year, and only records verified by the run's as-of date.
3. **Where does it reach?** `covered_places` keeps incorporated places (a city, town or
   village; a census-designated place is not a city) whose count is at least the statute's
   minimum. The count is the rule's: North Carolina's `city_population_rule` names the
   State-certified estimate, which the engine joins in from the pack table
   `places_state_estimate` (`engine.state_rights.city_rule`). `coastal_counties` joins the coastal-area county names, quoted from
   G.S. 113A-103, to the pack's county table by name. A name that does not match stops the
   run with an error. `covered_share` gives each tract's share of its 2020 homes inside a
   covered city and outside the coastal area.

G.S. 160D-917 names no count of its own; Chapter 160D's general rule, G.S. 160D-202(a), lets a
city use "the most recent annual estimate of population as certified" by the State, so the
certified estimate is the benchmark's count. The 2020 decennial count (the count the same
session law names for its other rule) is the named variant `nc_adu_census_2020_population`.
A pack without the estimate table falls back to the 2020 count. The choice is printed with
every run.

## Where it is used

`engine/state_rights.py` turns the answers into the two inputs the ADU and parking funnels
take ([engine_state_rights.md](engine_state_rights.md)). The scenario modules never import the
law package.

## Inputs

- `assumptions/law/statutory_rights.yaml` (`nc_application`: provisions, read day, city
  population rule, coastal-area names, exclusions).
- `assumptions/law/timeline.yaml` (the five dated North Carolina records) and
  `assumptions/law/states/nc.yaml`.
- Pack tables from `visionhousing tract-crosswalks`: `places_2020` (each Census place's 2020
  population, kind and counties, sums of its blocks) and `tract_places` (each tract's 2020
  homes split by place). Sources: `census_place_codes_2020`, `census_baf_2020_place`,
  `tiger_2020_tabblock`.

## Limits

- The coastal-area list in the statute is dated 2012 and illustrative; no later designation
  was read.
- Historic preservation districts, National Historic Landmarks and lots without water and
  sewer are not mapped. The ledger entry `adu.state_right_reach_share` (team judgement) stands
  for the share of covered lots the right fully reaches.
- How many cities comply, and how fast, is not measured.
- The parking rule reads the law's words "off-street parking lot" as barring every parking
  minimum outside the coastal area. That reading is the tool's own and was not tested
  against state guidance or a court; North Carolina's small parking result rests on it.
- The ADU law's section (b)(1) is read as barring a rule that the owner live on the lot; that
  reading is the tool's own too.
- City size is the State-certified estimate (G.S. 160D-202(a)); the 2025 estimate stands in
  for every window year. Areas outside city limits that a covered city zones are not
  counted, so the ADU benchmark still counts some lots the law reaches: the ADU result leans
  a little high there.
- Homes built under the state laws themselves are in neither the baseline number (it follows
  past permits) nor the benchmark.

Tests: `tests/test_state_rights.py`.
