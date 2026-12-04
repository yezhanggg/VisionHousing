"""Research checks for a pre-registered study of the no-change baseline (never part of an estimate).

Plain-language summary
----------------------
The tool's baseline repeats recent permit levels for five years. A planned
study asks whether a richer forecast would do better on past years, tested
fairly. Before any model is fitted, the study needs its ground rules checked:
which data a forecast made in a past year could really have seen, which permit
offices match which towns, and whether every draw still adds up. This
sub-package holds those checks as small pure functions, so they can be tested
on made-up data:

- :mod:`.permits` keeps a missing permit report, a reported zero and a
  Census-filled (imputed) figure apart, matches permit offices to towns, lists
  every office or town that does not match, and checks that office records plus
  a county remainder add back to the county total.
- :mod:`.splits` writes the rolling-origin plan: for each past start year (the
  "origin") the date a forecast would have been made, the years it may learn
  from, the five years it forecasts, and checks that nothing from after that
  date leaks in.
- :mod:`.accounting` spreads county totals to smaller places draw by draw and
  checks that, in every draw, counties add to the state and years add to the
  five-year total.
- :mod:`.prereg` fingerprints the registration file, so a changed rule is seen.

It lives in the state context layer, outside the engine's code fingerprint, and
the engine never imports it. Method note: ``docs/methods/robust_forecast_study.md``.
"""
