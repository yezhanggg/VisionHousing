# State rights in the no-reform case: the engine side (`engine/state_rights.py`)

## What it does

[`law/state_rights.py`](law_state_rights.md) says which state rights hold in the window and
where. This module turns them into the two inputs the benchmark funnels already take, so the
ADU and parking benchmarks count only what goes beyond state law.

- **ADU** (`adu_rule`): a per-tract already-legal share. In each draw, with the statewide
  already-legal share `s` (`adu.already_legal_share`) and the reach `r`
  (`adu.state_right_reach_share`), a tract whose covered share is `c` and whose reached lots
  are a share `d` single-family detached (the only homes the statute names) gets

  `legal = s + c x d x r x (1 - s)`

  Outside covered cities (`c = 0`) this is the benchmark's own `s`, so nothing changes there.
  The rule goes to the ADU funnel in place of the statewide range.
- **Parking** (`parking_reach`): one factor per county, 0 where state law already bars parking
  minimums for the whole window, 1 in the coastal-area counties that keep them. It multiplies
  the county reach factor the parking benchmark already has for read local law.

Each adds one plain note to the run, in short sentences: what the law does and what the
benchmark then counts (this first sentence is also repeated in the decision view's "Where and
why"), the law by its own citation, the covered cities and their share of the state's
single-family detached homes or the counties left, the reading the tool takes where the words
leave room, and that homes built under the state law itself are counted in neither the
baseline number nor the benchmark. The formula stays in the trace record. The note is listed
first among the reform's notes and printed in the technical appendix.

A state with no rights block, or a right not in force on its read day, leaves the benchmark
exactly as it was. So the four states shipped before this edition give the same numbers,
draw for draw. A state whose ADU right is in force but whose pack lacks the place tables
(`tract_places`, `places_2020`) stops with an error that names the step to run
(`visionhousing tract-crosswalks --state NC`), so it never ships a benchmark that counts homes
the state law already allows.

## Called from

`engine/adapters.py` (the ADU and parking adapters). `place_inputs` reads the pack tables
once per context. `SOURCE_IDS` lists the session law and the 2020 place and block files.

## Limits

- The reach entry is judgement (0.85 to 1.0): historic districts, landmarks and lots without
  water and sewer are not mapped.
- The parking factor rests on the tool's reading that the law's "off-street parking lot"
  words bar every minimum (not tested against guidance or a court).
- Historic properties in the coastal area, where the parking ban also applies, are not mapped
  and keep the benchmark.
- The "What this law changes" view does not read North Carolina's ADU right as a statewide
  share (that would count every lot as reached from 2027); it keeps the statewide range.

Tests: `tests/test_state_rights.py`, `tests/test_law_changes.py`.
