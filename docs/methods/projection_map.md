# How the projection map is made (draft)

The Projection layer shows, county by county and year by year from 2027 to 2031, how many
homes would be permitted under a model, how many a reform adds, and how sure we are.

## Where the numbers come from

- Every number is the engine's. A run makes 2,000 seeded draws of every uncertain input.
  Each draw's five-year county total is split into years by the reform's start delay and
  ramp (the baseline by each county's own yearly projection), so the years of a draw add up
  to its five-year total.
- **This year**: the P10, P50 and P90 of the draws for that county and year. These are the
  run's own yearly table (`annual` in the saved run), copied, not recomputed.
- **Since 2027**: the P10, P50 and P90 of each draw's running total. Adding the yearly P50s
  (or P90s) would give a different, wrong number; the file never does that.
- **Per 1,000 existing homes**: 1,000 x the P50 / the county's housing units, the same
  denominator as the observed years (`permit-years.json`). The colours use the same fixed
  classes as the observed years, so a change of colour from 2025 to 2027 is real.
- **% of baseline**: the P50 over the draws of 100 x added / baseline, both from the same draw.

## Model A vs Model B

The five benchmark reforms run on the same draws (same seed, same baseline position), so
they can be compared draw by draw. For each pair and county the file gives the share of
draws in which A adds more homes than B over 2027-2031, the share of ties, and the P10, P50
and P90 of A minus B. A statewide near tie can hide a clear split by county.

## Limits

- The baseline keeps today's pace, so it is flat by year; only reforms and law dates move.
- 2026 is carried at today's pace and not counted.
- In the back-test, county ranges caught the real result less often than 8 times in 10
  (the How sure card gives the figure), so they are not 80% ranges.
- Tracts are five-year totals only.
- A state short of room on the static site may save the benchmark reforms only; the local
  app has every scenario.
