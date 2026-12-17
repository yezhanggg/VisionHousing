# Place-by-place state rights: the law side (`law/place_rights.py`)

Oregon, Washington and Maine already have state laws that give part of what the ADU,
missing-middle, parking and transit-oriented density benchmarks ask. Their rights hold in the
no-reform case and under the reform alike, so the benchmarks count only what goes beyond them
(the already-legal method). This module says **where** and **in which window years** each right
reaches. [`engine/place_rights.py`](engine_place_rights.md) turns that into benchmark inputs.

## Settings

`or_application`, `wa_application` and `me_application` in
`assumptions/law/statutory_rights.yaml`. Each block has:

- `read_on`: the day of each window year the rights are read on (`07-01`);
- `place_groups`: rules for kinds of places, tested by script on the pack's counts
  (`places_2020` for places, `counties` for counties; a city's size is the state estimate the
  block's `population_count` names, where it names one): `kind` (incorporated or unincorporated),
  `more_than`, `at_least`, `less_than`, `at_most` (the place's count),
  `county_population_at_least` / `_less_than` / `_more_than`, `county_has_place_at_least`,
  `in_counties` / `not_in_counties` (county names). Any other key stops with an error;
- `county_groups` (Washington): RCW 36.70A.130(5)'s county groups with their dates;
- one block per part (`adu`, `missing_middle`, `parking`, `tod`): the provision, its `areas`
  (place groups, each with a `start`: none, a date, or a county group's date), and the part's
  own settings (the ADU reach entry, the missing-middle levels read from the provision's terms,
  the parking and TOD delivered-share entries) and note words;
- `stand_ins`: the plain sentences that say what stands in for what the packs do not map
  (urban growth boundaries, Oregon's Metro district and metropolitan areas, Washington's Growth
  Management Act counties, Maine's designated growth areas).

No list of places is typed: every group is a rule applied to the counts. Washington's statutes
size cities by Office of Financial Management estimates (RCW 36.70A.635(1), RCW
35.21.994(6)(a)), so `wa_application.population_count` names OFM's April 1 estimates (pack
table `places_state_estimate`); the 2020 Census is the named variant `census_2020`, and a pack
without the table falls back to it with a note. County sizes keep the 2020 counts. A
middle-housing level may say `count: census_2020` (sized on the 2020 count whatever the
block names), and a `start` may add `after_months` to a county group's date: Washington's
levels bind from the county group's plan update for cities that met a line on the 2020 data,
and 72 months later (the next progress report five years on, plus 12 months) for cities that
passed it on a later estimate (RCW 36.70A.635(11)). Oregon's statutes name certified Portland
State University estimates, which are not a registered source, so the 2020 decennial count
stands in there and the notes say so.

## What it computes

- `part_years`: for each window year, the timeline record of the part's provision in force on
  that year's read day, known by the run's knowledge date (`law.state_rights.right_in_force`),
  and that version's terms.
- `place_rows`: one row per tract piece (`tract_places`) with the counts the rules test.
- `group_mask`, `area_masks`: which pieces a group holds, and in which years an area is reached
  (its start date passed on the read day).
- `tract_shares`: each tract's homes-weighted share of reached pieces, year by year.
- `term`: a value of a provision version's terms by dotted path, following `inherits`.

Two groups need no place table: `statewide` (every tract) and `growth_area_stand_in` (Maine;
worked out per tract by the engine). Unknown stays unknown: a county name that matches no county
of the pack, a county in no county group, or an unknown group key stops with an error.

Tests: `tests/test_place_rights.py`, `tests/test_state_law_or_wa_me.py`.
