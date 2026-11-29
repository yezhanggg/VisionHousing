"""Testland's made-up context values, generated so the context tests and screens run offline.

Plain-language summary
----------------------
Nothing here is real. This builder makes one example of every kind of value
the contract allows, from Testland's own tables (``tests/fixtures/testland/``)
and one seeded random generator (standard library ``random.Random``, using only
``random()``, whose output the Python documentation fixes):

- ratios read from the pack: homes per 100 residents (state, county, tract);
  gross rent yield (county, tract), labelled a proxy, with its caveat;
- pooled counts: a share of home-purchase loans, pooling years until the loan
  count reaches the indicator's thin-data rule; small tracts end "thin" or
  withheld;
- a count with a withheld part (label ``floor``) and a fully withheld county;
- a modeled share with a range (``basis: modeled``) and a coverage share;
- migration per 1,000 residents (state and county) and county-to-county flows,
  with small flows withheld;
- sunny-yard shares on the four sun days (state and county, modeled, with
  ranges), one county left without a value.

It is used only with the synthetic registry in ``tests/fixtures/context/``
(the real registry may not name it). ``scripts/make_context_fixture.py`` runs it.
"""

from __future__ import annotations

import csv
import random
import statistics
from pathlib import Path
from typing import Any

from visionhousing.context.build import BuildInputs, Rows, pool_years, thin_rule
from visionhousing.ledger.loader import ROOT

__all__ = ["SEED", "build"]

SEED = 20261127
"""Seed of the generator (a setting, not a measured value)."""
PACK = ROOT / "tests" / "fixtures" / "testland"
SOURCE = "testland_context"
LOAN_YEARS = range(2018, 2026)


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _row(ident: str, geoid: str, period: str, value: float | None, **extra: Any) -> dict:
    state = extra.pop("value_state", "observed" if value is not None else "missing")
    return {
        "indicator": ident,
        "geoid": geoid,
        "period": period,
        "value": value,
        "value_state": state,
        "source_ids": SOURCE,
        **extra,
    }


def _homes(counties, tracts, want):
    ident = "tl_homes_per_100"
    out = Rows()
    if ident not in want:
        return out
    for t in tracts:
        pop = int(t["population"])
        out.tract.append(
            _row(ident, t["geoid"], "2020-2024", 100 * int(t["housing_units"]) / pop, n=pop)
        )
    for c in counties:
        pop = int(c["population"])
        out.county.append(
            _row(ident, c["geoid"], "2020-2024", 100 * int(c["housing_units"]) / pop, n=pop)
        )
    pop = sum(int(c["population"]) for c in counties)
    units = sum(int(c["housing_units"]) for c in counties)
    out.state.append(_row(ident, counties[0]["geoid"][:2], "2020-2024", 100 * units / pop, n=pop))
    return out


def _yield(counties, tracts, want):
    ident = "tl_gross_rent_yield"
    out = Rows()
    if ident not in want:
        return out
    for t in tracts:
        rent, value = float(t["median_gross_rent"]), float(t["median_home_value"])
        out.tract.append(_row(ident, t["geoid"], "2020-2024", 12 * rent / value))
    for c in counties:
        mine = [t for t in tracts if t["county"] == c["geoid"]]
        rent = statistics.median(float(t["median_gross_rent"]) for t in mine)
        value = statistics.median(float(t["median_home_value"]) for t in mine)
        out.county.append(_row(ident, c["geoid"], "2020-2024", 12 * rent / value))
    return out


def _loans(inputs, counties, tracts, want, rng):
    ident = "tl_investment_loan_share"
    out = Rows()
    if ident not in want:
        return out
    rule = thin_rule(inputs.indicator(ident), inputs.settings)
    last = LOAN_YEARS[-1]
    by_county: dict[str, dict[int, list[float]]] = {}
    for t in tracts:
        scale = int(t["housing_units"]) / 120  # loans a year: about 1 in 120 homes, varied
        spread = 0.05 + 1.6 * rng.random() ** 2  # some tracts see very few loans
        by_year = {}
        for y in LOAN_YEARS:
            total = round(scale * spread * (0.5 + rng.random()))
            invest = round(total * (0.05 + 0.15 * rng.random()))
            by_year[y] = (invest, total)
            acc = by_county.setdefault(t["county"], {}).setdefault(y, [0, 0])
            acc[0] += invest
            acc[1] += total
        p = pool_years(by_year, last_year=last, rule=rule)
        out.tract.append(_pooled(ident, t["geoid"], p))
    for c in counties:
        by_year = {y: (v[0], v[1]) for y, v in by_county[c["geoid"]].items()}
        out.county.append(
            _pooled(ident, c["geoid"], pool_years(by_year, last_year=last, rule=rule))
        )
    return out


def _pooled(ident, geoid, p):
    period = f"{p.years[0]}-{p.years[-1]}" if len(p.years) > 1 else str(p.years[0])
    if p.denominator == 0:
        return _row(ident, geoid, period, None, value_state="missing", n=0, window=p.window)
    return _row(
        ident,
        geoid,
        period,
        p.numerator / p.denominator,
        n=p.denominator,
        window=p.window,
        thin=p.thin,
    )


def _jobs(counties, want, rng):
    ident = "tl_large_firm_jobs_created"
    out = Rows()
    if ident not in want:
        return out
    for i, c in enumerate(counties):
        jobs = round(int(c["population"]) * (0.005 + 0.01 * rng.random()))
        if i == len(counties) - 1:  # the smallest county: the publisher withholds the cell
            out.county.append(_row(ident, c["geoid"], "2023", None, value_state="suppressed"))
        elif i == len(counties) - 2:  # one size class withheld: the shown value is a floor
            out.county.append(_row(ident, c["geoid"], "2023", jobs, label="floor"))
        else:
            out.county.append(_row(ident, c["geoid"], "2023", jobs))
    return out


def _sun(counties, tracts, want, rng):
    ident = "tl_sunny_yard_share"
    out = Rows()
    if ident not in want:
        return out
    for c in counties:
        mine = [t for t in tracts if t["county"] == c["geoid"]]
        sampled = sum(1 for _ in mine if rng.random() < 0.7)
        central = 0.45 + 0.35 * rng.random()
        half = 0.05 + 0.1 * rng.random()
        out.county.append(
            _row(
                ident,
                c["geoid"],
                "equinox, clear sky",
                central,
                low=max(0.0, central - half),
                high=min(1.0, central + half),
                coverage=sampled / len(mine),
            )
        )
    return out


def _migration(counties, want, rng):
    ident, flows_id = "tl_net_migration_per_1000", "tl_filer_flows"
    out = Rows()
    moves_in: dict[str, int] = {c["geoid"]: 0 for c in counties}
    moves_out: dict[str, int] = dict(moves_in)
    for a in counties:
        for b in counties:
            if a is b:
                continue
            n = round(int(a["population"]) * 0.004 * rng.random())
            moves_out[a["geoid"]] += n
            moves_in[b["geoid"]] += n
            if flows_id in want:
                out.flows.append(
                    {
                        "indicator": flows_id,
                        "origin": a["geoid"],
                        "destination": b["geoid"],
                        "period": "2023-2024",
                        "value": n,
                        "value_state": "observed",
                        "n": n,
                        "source_ids": SOURCE,
                    }
                )
    if ident not in want:
        return out
    for c in counties:
        pop = int(c["population"])
        net = moves_in[c["geoid"]] - moves_out[c["geoid"]]
        out.county.append(_row(ident, c["geoid"], "2023-2024", 1000 * net / pop))
    # From outside the state (made up): the state value is not the sum of county moves.
    pop = sum(int(c["population"]) for c in counties)
    outside = round(pop * 0.002 * (rng.random() - 0.5))
    out.state.append(_row(ident, counties[0]["geoid"][:2], "2023-2024", 1000 * outside / pop))
    return out


SUN_DAYS = ("dec21", "mar20", "jun21", "sep22")
"""The four sun days of ``assumptions/context/sun.yaml``, one fixture entry each."""


def _sun_days(counties, want, rng):
    """Sunny-yard shares on the four days (made up), with ranges, by county and for the state.

    Built after every other example from the same generator, so the values above do not
    move. December and September (leaves on) stay at or below March, as the real sample
    checks. The smallest county has no value (a gap, never a zero); the state row adds
    the counties up by single-family homes.
    """
    ids = {d: f"tl_sun_yard_{d}" for d in SUN_DAYS}
    out = Rows()
    if not want & set(ids.values()):
        return out
    totals = {d: [0.0, 0.0, 0.0, 0] for d in SUN_DAYS}  # value, low, high (home-weighted), homes
    fips = counties[0]["geoid"][:2]
    for i, c in enumerate(counties):
        homes = int(c["housing_units"])
        mar = 0.55 + 0.4 * rng.random()
        share = {
            "mar20": mar,
            "dec21": mar * (0.35 + 0.5 * rng.random()),
            "sep22": mar * (0.7 + 0.25 * rng.random()),
            "jun21": 0.3 + 0.5 * rng.random(),
        }
        coverage = 0.6 + 0.4 * rng.random()
        last = i == len(counties) - 1
        for d in SUN_DAYS:
            half = 0.04 + 0.12 * rng.random()
            v = share[d]
            lo, hi = max(0.0, v - half), min(1.0, v + 0.6 * half)
            if ids[d] not in want:
                continue
            if last:  # no sampled tile: a gap
                out.county.append(
                    _row(ids[d], c["geoid"], "2027 sun (made up)", None, basis="modeled")
                )
                continue
            out.county.append(
                _row(
                    ids[d],
                    c["geoid"],
                    "2027 sun (made up)",
                    v,
                    low=lo,
                    high=hi,
                    n=homes,
                    coverage=coverage,
                    basis="modeled",
                )
            )
            t = totals[d]
            t[0] += v * homes
            t[1] += lo * homes
            t[2] += hi * homes
            t[3] += homes
    for d in SUN_DAYS:
        v, lo, hi, homes = totals[d]
        if ids[d] in want and homes:
            out.state.append(
                _row(
                    ids[d],
                    fips,
                    "2027 sun (made up)",
                    v / homes,
                    low=lo / homes,
                    high=hi / homes,
                    n=homes,
                    basis="modeled",
                )
            )
    return out


def build(inputs: BuildInputs, indicators: tuple[str, ...]) -> Rows:
    """Generate every Testland example value this registry asks for (state rows only for US)."""
    pack = inputs.pack or PACK
    counties = sorted(_read(pack / "counties.csv"), key=lambda c: -int(c["population"]))
    tracts = _read(pack / "tracts.csv")
    want = set(indicators)
    rng = random.Random(SEED)  # noqa: S311 - a reproducible made-up example, not security
    parts = [
        _homes(counties, tracts, want),
        _yield(counties, tracts, want),
        _loans(inputs, counties, tracts, want, rng),
        _jobs(counties, want, rng),
        _sun(counties, tracts, want, rng),
        _migration(counties, want, rng),
        _sun_days(counties, want, rng),  # last, so the values above do not move
    ]
    out = Rows()
    for p in parts:
        if inputs.state == "US":
            out.state += p.state
        else:
            out.county += p.county
            out.tract += p.tract
            out.flows += p.flows
    return out
