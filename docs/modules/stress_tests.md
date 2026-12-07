# Stress tests

Code: `tests/test_stress_conservation.py`, `tests/test_stress_monotone.py`,
`tests/test_stress_extremes.py`, `tests/test_stress_saved_outputs.py` and
`scripts/stress_sweep.py`.

## What they are for

The other engine tests check the method at its usual settings. The stress tests push it:
every mix of the five benchmark reforms, every input moved from one end of its range to
the other, every input at its extremes, a state with no frequent transit, and the saved
files the static site shows. They show that the code does what the method says, in every
Monte Carlo draw (one run of the model with one plausible value of every uncertain input),
not only at the middle value.

The engine tests run on the two made-up states only: Testland (`TL`) and the demo state
(`DM`, see [Demo state](demo_state.md)). They need no download. The saved-output test
reads the committed static export in `web/public/data`.

## The four families

| File | What it proves, in plain words |
|---|---|
| `test_stress_conservation.py` | For all 31 mixes of the five benchmark reforms, on both made-up states: the five yearly values (2027-2031) add up to the five-year total; tracts add up to counties and counties to the state; the package equals the sum of the reforms run alone, minus the lots counted twice, plus the stated interactions, and is never more than the parts plus the interactions; the lots counted twice are never more than missing middle's own homes; with the "TOD wins over missing middle" rule switched off, the package is the old double-counted total. The same seed gives byte-identical draws, a new seed gives new draws, and changing one ledger entry leaves every other entry's draws unchanged. |
| `test_stress_monotone.py` | One input at a time is moved over five points from its low end to its high end, with the same seed. The reform it feeds moves the documented way in every draw: up with take-up, the non-financial share, the redevelopment rate, the new-unit rent premium, the supply elasticity, the parking site gain, the two pass-through shares and the fee cut share; down with construction costs, the already-legal share, cap rates for the 2-6 unit and mid-rise pro formas, the mid-rise unit size and the shares of parking still built. A higher mid-rise cap rate raises the fee cut's homes, as the fee formula says (a lower building value makes the same saving a larger share of it). Inputs that a made-up state leaves flat are listed in the file with the reason. |
| `test_stress_extremes.py` | Zero cases give exact zeros: no fee cut, every parking space still built, no take-up, every lot already legal (Testland; read local rules replace that share in the demo state), no redevelopment. No reform gives the baseline exactly. One or two draws run. Every ranged ledger entry at its low end together, then at its high end, and 40 single entries at one end (a seeded choice): all values finite, no reform removes homes, every range ordered (P10 <= P50 <= P90) and the package still adds up. A stop table with no major stop gives transit-oriented density exactly zero with a note saying why, never an error. |
| `test_stress_saved_outputs.py` | In the saved export of all ten states: each run's headline (the package total, or the baseline) equals the state row of its CSV export (70 headline ranges, plus Pennsylvania's two bill runs); every saved range is ordered; each state's run files carry one set of fingerprints (code, data, assumptions) and a seed, draw count and as-of date; a reform that is not measured statewide is left out of the ranking and listed as not measured; every CSV has `as_of` and `limitations` columns; every saved brief states the as-of date the run is frozen at. |

## The full sweep for a real state

The tests pick 40 single extremes. `scripts/stress_sweep.py` runs all of them for one
state: each ledger entry at its low end and at its high end (two runs per entry), with the
five benchmark reforms together, at one seed and draw count. It writes one JSON line per
run (the entry, the end, the package's P10 / P50 / P90 and each check) to a file outside
the repository, and changes nothing else. A real state needs its built pack (`make data`).

## Commands

```
uv run pytest -q tests/test_stress_conservation.py tests/test_stress_monotone.py \
    tests/test_stress_extremes.py tests/test_stress_saved_outputs.py
uv run python scripts/stress_sweep.py --state PA --draws 200 --out /tmp/stress/pa.jsonl
```

The four test files run in `make test` with the rest of the suite. They use 200 draws
per run and finish in about two minutes together.
