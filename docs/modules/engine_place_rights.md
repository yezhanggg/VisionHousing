# Place-by-place state rights: the engine side (`engine/place_rights.py`)

[`law/place_rights.py`](law_place_rights.md) says where and when Oregon's, Washington's and
Maine's state rights reach. This module turns that into the inputs the benchmark funnels already
take, so each benchmark counts only what goes beyond state law. A state without a block, or a
right in force in no window year, leaves the benchmark exactly as it was.

| Benchmark | Input | Formula (each draw) |
|---|---|---|
| ADU | per-tract already-legal rule (`adu_rule`) | `s + c x d x r x (1 - s)`: `s` the statewide range (`adu.already_legal_share`), `c` the tract's reached share (window-year mean), `d` the share of reached lots holding the homes the statute names, `r` the reach entry (Oregon, Washington: `adu.state_right_reach_share`; Maine: `1 - adu.me_cap_below_benchmark_share`) |
| Missing middle | dated floor (`middle_floor`) | Oregon, Washington: on reached lots the homes the statute allows (read from its terms, year by year) are already allowed; elsewhere one home. Maine: two service classes (in a growth area or served, or not), `urban x missing_middle.me_growth_share_census_urban + (1 - urban) x missing_middle.me_growth_share_rural`, with the 2024 text as the rights the permits since mid-2024 already hold |
| Parking | county factor (`parking_reach`) | `1 - q x (homes-weighted reached share)`, `q` a fixed delivered-share entry (`parking.or_state_law_delivered_share`, `parking.wa_state_law_delivered_share`, `parking.me_state_law_delivered_share`), multiplied into the county reach factor |
| TOD | land factor (`tod_land`) | `1 - c x q` on each tract's developable land near stops, `q` drawn (`tod.or_cfa_land_share`, `tod.wa_station_area_land_share`); record `state_law_land_share` |

The parking share is fixed because the parking benchmark applies county reach factors before its
draws; the run note names it. The missing-middle floor uses the dated-floor method built for
Vermont (`scenarios.missing_middle.MiddleFloor`): Oregon and Washington pass their reached places
as levels (`LocalLevel`) with one service class; their record words say "places where the state
law sets the homes already allowed" instead of Vermont's town bylaws.

Every note starts with what the law does and what the benchmark then counts (the ADU and parking
notes begin like North Carolina's, so the decision view repeats them), then cites the law by the
timeline record's own citation, says in which window years it is in force, names the places
reached (found by script from the count the block names: Washington's city sizes are the Office
of Financial Management estimates its statutes name, other sizes the 2020 counts), states every
stand-in, and says that homes built
under the state law itself are in the baseline and not counted again.

A part in force whose areas name place groups, in a pack without `tract_places` and
`places_2020`, stops with `StateRightsTablesMissingError` (run `visionhousing tract-crosswalks`
first; `law.state_rights.application_states` includes these states, so the step builds the
tables for them).

Tests: `tests/test_place_rights.py`.
