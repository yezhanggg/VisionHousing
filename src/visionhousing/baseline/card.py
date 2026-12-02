"""The baseline card: what the baseline is built from, a state check, and the 2026 bridge.

Plain-language summary
----------------------
A reader of a baseline range should be able to see, in one place:

* **which past years** the baseline reads, and **which permit columns** (the
  Census Building Permits Survey's estimated units in 1-, 2-, 3-4 and 5+ unit
  buildings; the "reported only" columns are not used);
* **which data release** it rests on (the vintage and the date the file was
  posted), and the **information cutoff** (the model's as-of date: data
  released after it are not used);
* the **gap year**: the last full year of data is 2025 and the projected
  years are 2027-2031, so 2026 has no full-year count. The shipped method
  carries the rule's yearly level flat across that year.

This module writes that card for each state, plus four checks and a table.
None of them changes an estimate:

1. **State reconciliation (a release fixture).** The shipped rule of each
   state, applied to the state's own yearly totals from the state annual files,
   gives the state part of the shipped middle value. For the mean of the last
   three years (every state's rule since the contest scores the range each
   rule ships) it is five times the 2023-2025 mean; for a top-down share it
   would be the five-year sum. A state listed under ``controls`` in the
   settings (for a rule of county shrinkage, which a state series cannot
   reproduce) is shown as an outside control only; today the list is empty.
2. **Pennsylvania window sensitivity** (id ``baseline_pa_window_2022_2025``).
   Pennsylvania's 2021 total is far above the next four years. The window was
   named when the shipped rule read 2021-2025. The shipped rule now reads
   2023-2025, so the window no longer removes the 2021 spike; it differs from
   the shipped level only by adding 2022, and the record computes by how much.
   It was named after the spike was seen, so it is a disclosed sensitivity, not
   a pre-registered test and not a replacement baseline. It is recorded only
   and is never subtracted from a reform or package result.
3. **2026 nowcast** (id ``baseline_bridge_nowcast_2026``).
   From the monthly year-to-date state files released on or before the cutoff:
   ``nowcast = YTD(2026, Jan..m) / s``, with ``s = YTD(y, Jan..m) / annual(y)``
   for each history year ``y`` (same months, like for like). The low, middle
   and high nowcast use the highest, median and lowest ``s``. A year-to-date
   count is never treated as a full year. No estimate uses it.
4. **Nowcast check** (id ``baseline_nowcast_check_2026``, :func:`nowcast_check`).
   The written rule: when the carried yearly level is outside the nowcast's
   low-high range, the card carries a warning and a sensitivity at the nowcast
   level (id ``baseline_at_nowcast_level_2026``): the horizon times the nowcast
   middle, with the horizon times low and high as its ends, beside the shipped
   state component. That sensitivity is a named alternative on the card, never
   the headline and never subtracted from a reform.
5. **Rule table** (id ``baseline_rule_table``, :func:`run_rule_table`). The
   state baseline under each of the contest's rules, built by
   :func:`visionhousing.baseline.contest.rule_baselines` (the same calculation
   as the shipped baseline and the named prior pick), with each rule's coverage,
   typical miss and why the shipped rule won (in band, or the closest-coverage
   fallback when no rule's coverage is inside the band).

Settings: block ``baseline_card`` in ``assumptions/baseline_card.yaml`` (kept
out of ``backtest.yaml``, so a wording or threshold edit there never changes a
run's calibration hash). The command ``visionhousing baseline-card`` (light:
state files only, no engine run) writes
``assumptions/calibration/baseline_reconciliation.yaml``;
``visionhousing baseline-card --rule-table`` (heavy: loads each state's context
and runs the contest) writes ``assumptions/calibration/baseline_rule_table.yaml``.
The API (:func:`card_for`) and the generated docs tables read those files.
"""

from __future__ import annotations

import calendar
import math
import statistics
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from visionhousing.baseline.rules import Rule, project
from visionhousing.data import manifest as mf

__all__ = [
    "BLOCK",
    "RESULTS_PATH",
    "card_for",
    "load_settings",
    "nowcast",
    "nowcast_check",
    "rule_state_component",
    "rule_table_for",
    "run_card",
    "run_rule_table",
    "state_annual_units",
    "window_diagnostic",
    "write_results",
]

BLOCK = "baseline_card"
"""Name of the settings block in ``assumptions/baseline_card.yaml``."""

SETTINGS_PATH = Path(__file__).resolve().parents[3] / "assumptions" / "baseline_card.yaml"
"""The card's settings file."""

_ROOT = Path(__file__).resolve().parents[3]
RESULTS_PATH = _ROOT / "assumptions" / "calibration" / "baseline_reconciliation.yaml"
"""Default results file (the block's ``results`` names it too)."""

RULE_TABLE_PATH = _ROOT / "assumptions" / "calibration" / "baseline_rule_table.yaml"
"""Default rule-table file (``rule_table.results`` names it too)."""

RAW = _ROOT / "data" / "raw"
OUTCOME_PATH = _ROOT / "assumptions" / "outcome.yaml"

STATE_FIPS = {
    "PA": "42",
    "MA": "25",
    "WY": "56",
    "VT": "50",
    "OH": "39",
    "NC": "37",
    "MI": "26",
    "OR": "41",
    "WA": "53",
    "ME": "23",
}
"""States the card is written for (every state with a pack; a state cut at the green rule
loses its entry)."""

SOURCES = {
    "bps_state_annual": {
        "id": "bps_state_annual",
        "citation": "U.S. Census Bureau, Building Permits Survey, state annual files",
        "url": "https://www2.census.gov/econ/bps/State/",
        "licence": "Public domain (U.S. government work)",
    },
    "bps_state_monthly_ytd": {
        "id": "bps_state_monthly_ytd",
        "citation": "U.S. Census Bureau, Building Permits Survey, state monthly year-to-date files",
        "url": "https://www2.census.gov/econ/bps/State/",
        "licence": "Public domain (U.S. government work)",
    },
}


def _n(x: float) -> str:
    return f"{x:,.0f}"


# --------------------------------------------------------------------------- pure parts


def state_annual_units(wide: Any, state_fips: str) -> int | None:
    """Estimated units (1, 2, 3-4, 5+ unit buildings) of one state in a parsed state file."""
    from visionhousing.data.sources.bps_monthly import state_ytd_units

    return state_ytd_units(wide, state_fips)


def rule_state_component(
    rule: Rule, series: Mapping[int, float], origin: int, targets: Sequence[int]
) -> float:
    """The rule applied to the state's own yearly totals, summed over the target years.

    For mean-type rules (and the top-down share, whose state level is the
    state's own window mean) this is the state part of the shipped middle value.
    """
    years = np.array(sorted(series), dtype=int)
    values = np.array([[float(series[y]) for y in years]])
    out, _ = project(rule, years, values, origin, np.array(list(targets), dtype=int))
    return float(out.sum())


def window_diagnostic(
    series: Mapping[int, float], first: int, last: int, horizon: int, shipped: float
) -> dict[str, Any]:
    """Mean of ``first..last`` times the horizon, and its difference from ``shipped``."""
    years = list(range(first, last + 1))
    missing = [y for y in years if y not in series]
    if missing:
        raise ValueError(f"window years without data: {missing}")
    total = sum(float(series[y]) for y in years)
    mean = total / len(years)
    five = mean * horizon
    diff = five - shipped
    return {
        "years": [first, last],
        "annual_mean": mean,
        "five_year": five,
        "difference": diff,
        "difference_pct": diff / shipped if shipped else None,
    }


def nowcast(ytd_now: float, ytd_past: Mapping[int, float], annual: Mapping[int, float]) -> dict:
    """Full-year nowcast from a year-to-date count and like-for-like seasonal shares.

    Args:
        ytd_now: Units authorized so far in the gap year (months 1..m).
        ytd_past: History year -> units in months 1..m of that year, as published then.
        annual: History year -> the year's final annual total.

    Returns:
        ``shares`` (year -> s), and ``low`` / ``mid`` / ``high`` = ``ytd_now / s``
        at the highest, median and lowest share.
    """
    shares = {y: float(ytd_past[y]) / float(annual[y]) for y in sorted(ytd_past) if annual.get(y)}
    if not shares:
        raise ValueError("no history year has both a year-to-date and an annual count")
    s = list(shares.values())
    return {
        "shares": shares,
        "share_low": min(s),
        "share_mid": statistics.median(s),
        "share_high": max(s),
        "low": ytd_now / max(s),
        "mid": ytd_now / statistics.median(s),
        "high": ytd_now / min(s),
    }


def nowcast_check(
    nc: Mapping[str, Any],
    spec: Mapping[str, Any],
    horizon: int,
    shipped: float | None,
    year: int,
) -> dict[str, Any]:
    """The written nowcast rule for one state: a warning and a sensitivity, or nothing.

    Args:
        nc: The state's nowcast entry (``low``, ``mid``, ``high``, ``carried_annual``).
        spec: ``bridge.check`` of ``assumptions/baseline_card.yaml``.
        horizon: Projected years (``baseline.horizon_years``).
        shipped: The shipped state component (the reconciled middle value), or
            ``None`` for an outside control.
        year: The gap year the nowcast is for.

    Returns:
        ``{"id", "status", ...}``. ``status`` is ``"below"`` (the year is running
        below the carried level), ``"above"`` or ``"inside"``. Outside the range
        the entry adds ``warning`` (a sentence) and ``sensitivity`` (horizon
        times the nowcast middle, low and high; its difference from ``shipped``;
        formula and ids). Record only: nothing here enters an estimate.
    """
    carried = float(nc[spec.get("compare", "carried_annual")])
    low, high = float(nc[spec.get("low", "low")]), float(nc[spec.get("high", "high")])
    margin = float(spec.get("margin", 0.0)) * carried
    status = "below" if carried - margin > high else "above" if carried + margin < low else "inside"
    out: dict[str, Any] = {
        "id": spec["id"],
        "label": spec["label"],
        "status": status,
        "rule": (
            "warn when the carried yearly level is outside the nowcast low-high range"
            + (f" by more than {100 * float(spec['margin']):.0f}%" if spec.get("margin") else "")
        ),
        "assumption_ids": [spec["id"], "baseline_bridge_nowcast_2026"],
    }
    if status == "inside":
        out["text"] = (
            f"The carried level, {_n(carried)} a year, is inside the {year} nowcast range "
            f"{_n(low)} to {_n(high)}: no warning."
        )
        return out
    pace = "below" if status == "below" else "above"
    out["warning"] = (
        f"{year} is running {pace} the level the baseline carries: the nowcast is {_n(low)} "
        f"to {_n(high)} homes (middle {_n(float(nc['mid']))}), and the baseline carries "
        f"{_n(carried)} a year through {year} and the projected years."
    )
    sens = dict(spec["sensitivity"])
    lvl = float(nc[sens.get("level", "mid")])
    ends = [float(nc[e]) for e in sens.get("ends", ["low", "high"])]
    five = horizon * lvl
    entry: dict[str, Any] = {
        "id": sens["id"],
        "label": sens["label"],
        "kind": sens.get("kind", "judgement"),
        "use": sens.get("use", "record_only"),
        "p10": round(horizon * min(ends)),
        "p50": round(five),
        "p90": round(horizon * max(ends)),
        "annual_level": round(lvl),
        "shipped_state_component": None if shipped is None else round(shipped),
        "difference": None if shipped is None else round(five - shipped),
        "difference_pct": None if not shipped else round((five - shipped) / shipped, 4),
        "sources": ["bps_state_monthly_ytd", "bps_state_annual"],
        "assumption_ids": [sens["id"], spec["id"], "baseline.horizon_years"],
    }
    diff = (
        ""
        if shipped is None
        else (
            f"; difference from the shipped state component {_n(shipped)} = "
            f"{_n(five - shipped)} units ({100 * (five - shipped) / shipped:.1f}%)"
        )
    )
    entry["formula"] = (
        f"{horizon} x nowcast middle {_n(lvl)} = {_n(five)} units (ends {horizon} x "
        f"{_n(min(ends))} = {_n(horizon * min(ends))} and {horizon} x {_n(max(ends))} = "
        f"{_n(horizon * max(ends))}){diff}. Record only: never the headline, never "
        "subtracted from a reform or package result."
    )
    out["sensitivity"] = entry
    return out


# --------------------------------------------------------------------------- reading


def load_settings(path: Path = SETTINGS_PATH) -> dict[str, Any]:
    """The ``baseline_card`` block of ``assumptions/baseline_card.yaml``."""
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return dict(doc[BLOCK])


def information_cutoff(path: Path = OUTCOME_PATH) -> str:
    """The model's as-of date (``as_of`` in ``assumptions/outcome.yaml``)."""
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return str(doc["as_of"])


def shipped_rules(path: Path | None = None, rule_table: Path | None = None) -> dict[str, str]:
    """Each state's shipped rule.

    As recorded in ``baseline_reliability.yaml``; a state the reliability study did not
    cover takes the winner from the rule table (``baseline_rule_table.yaml``), which runs
    the same rule contest the engine runs on that state's context.
    """
    from visionhousing.baseline.reliability import RESULTS_PATH as REL

    doc = yaml.safe_load(Path(path or REL).read_text(encoding="utf-8")) or {}
    out = {s: str(e["rule"]) for s, e in (doc.get("states") or {}).items()}
    where = Path(rule_table) if rule_table is not None else RULE_TABLE_PATH
    if where.is_file():
        table = yaml.safe_load(where.read_text(encoding="utf-8")) or {}
        for s, e in (table.get("states") or {}).items():
            out.setdefault(str(s), str(e["winner"]))
    return out


def _rule(name: str, ledger: Any, rules: Mapping[str, Any]) -> Rule:
    from visionhousing.baseline.contest import all_rules

    for r in all_rules(ledger, rules):
        if r.name == name:
            return r
    raise ValueError(f"rule {name!r} is not one the baseline can run")


def _annual_series(
    states: Sequence[str], years: Sequence[int], raw: Path, client: Any = None
) -> dict[str, dict[int, int]]:
    """Each state's yearly units from the state annual files (fetched if not cached)."""
    from visionhousing.data.sources import bps

    out: dict[str, dict[int, int]] = {s: {} for s in states}
    for y in years:
        dest = Path(raw) / "bps" / f"st{y}a.txt"
        if dest.exists():
            text = dest.read_text(encoding="latin-1")
        else:
            from visionhousing.data.http import HttpClient

            text = bps._get(client or HttpClient(), "bps_state_annual", y, dest, None)
        wide = bps.parse_state_annual(text, y)
        for s in states:
            v = state_annual_units(wide, STATE_FIPS[s])
            if v is None:
                raise ValueError(f"state file {dest.name} has no row for {s}")
            out[s][y] = v
    return out


# --------------------------------------------------------------------------- the study


def _bridge(
    settings: Mapping[str, Any],
    states: Sequence[str],
    annual: Mapping[str, Mapping[int, int]],
    carried: Mapping[str, float],
    basis: Mapping[str, str],
    gap: Sequence[int],
    cutoff: str,
    raw: Path,
    client: Any,
    manifest: Path | None = mf.MANIFEST_PATH,
) -> dict[str, Any]:
    """The carry-annual method and the monthly nowcast diagnostic (or 'unavailable').

    ``manifest`` is the download log the monthly files are recorded in: the real
    ``data/manifest.json`` by default, ``None`` to record nothing (tests).
    """
    from visionhousing.data.sources import bps_monthly as bm

    spec = settings["bridge"]
    nc = spec["nowcast"]
    hist = [int(y) for y in nc["history_years"]["central"]]
    out: dict[str, Any] = {
        "method": spec["method"],
        "method_text": (
            "Carry annual through the gap: the rule's yearly level from the last full year "
            "of data is used unchanged for the gap year and each projected year. The gap "
            "year is not projected separately and adds nothing to the five-year total."
        ),
        "gap_years": list(gap),
        "nowcast": {"id": nc["id"], "label": nc["label"], "use": nc["use"]},
    }
    if not gap:
        out["nowcast"].update(status="not_needed")
        return out
    year = int(gap[-1])
    try:
        found = None
        for m in range(12, 0, -1):
            got = bm.fetch_ytd(
                [(year, m)], raw, client=client, manifest=manifest, released_by=cutoff
            )[(year, m)]
            if got["path"] is not None:
                found = (m, got)
                break
        if found is None:
            out["nowcast"].update(
                status="unavailable",
                reason=f"no monthly year-to-date file for {year} was released by {cutoff}",
            )
            return out
        month, now = found
        nxt = None
        if month < 12:
            nxt = bm.fetch_ytd(
                [(year, month + 1)], raw, client=client, manifest=manifest, released_by=cutoff
            )[(year, month + 1)]
        past = bm.fetch_ytd(
            [(y, month) for y in hist], raw, client=client, manifest=manifest, released_by=cutoff
        )
    except Exception as err:
        out["nowcast"].update(status="unavailable", reason=f"monthly files not fetchable: {err}")
        return out

    def units(info: Mapping[str, Any], y: int) -> dict[str, int]:
        text = Path(info["path"]).read_text(encoding="latin-1")
        wide = bm.parse_state_ytd(text, y, month)
        return {s: bm.state_ytd_units(wide, STATE_FIPS[s]) for s in states}

    now_units = units(now, year)
    past_units = {y: units(past[(y, month)], y) for y in hist if past[(y, month)]["path"]}
    per_state = {}
    ids = [nc["id"], "baseline.first_year", "baseline.recent_window_years"]
    months = f"Jan-{calendar.month_abbr[month]}"
    for s in states:
        res = nowcast(now_units[s], {y: u[s] for y, u in past_units.items()}, annual[s])
        shares = ", ".join(f"{y} {v:.3f}" for y, v in res["shares"].items())
        per_state[s] = {
            "ytd": now_units[s],
            "ytd_history": {y: u[s] for y, u in past_units.items()},
            "shares": {y: round(v, 4) for y, v in res["shares"].items()},
            "low": round(res["low"]),
            "mid": round(res["mid"]),
            "high": round(res["high"]),
            "carried_annual": round(carried[s]),
            "formula": (
                f"nowcast = YTD {year} {months} / s; YTD = {_n(now_units[s])}; "
                f"s = YTD(y, {months}) / annual(y) for y in {hist[0]}-{hist[-1]} "
                f"({shares}); low / middle / high use s = {res['share_high']:.3f} / "
                f"{res['share_mid']:.3f} / {res['share_low']:.3f} = {_n(res['low'])} / "
                f"{_n(res['mid'])} / {_n(res['high'])} units; the carried annual level is "
                f"{_n(carried[s])} units ({basis[s]}). Diagnostic only: no estimate uses it."
            ),
            "carried_annual_basis": basis[s],
            "sources": ["bps_state_monthly_ytd", "bps_state_annual"],
            "assumption_ids": ids,
        }
    out["nowcast"].update(
        status="available",
        year=year,
        through_month=month,
        file=now["file"],
        release_date=now["release_date"],
        next_file=None if nxt is None else nxt["file"],
        next_release_date=None if nxt is None else nxt["release_date"],
        history_years=hist,
        states=per_state,
        caveats=[
            "A year-to-date count is never treated as a full year.",
            "Monthly and annual files differ in reporting and imputation; the share s "
            "absorbs that difference as well as the season.",
            "Release dates are the files' Last-Modified dates on the Census server; a "
            "re-posted file shows a later date than its first release.",
            "The history files are as posted now; earlier copies were not archived, so "
            "this is a revised-data exercise.",
        ],
    )
    return out


def run_card(
    *,
    rules: Mapping[str, Any] | None = None,
    ledger: Any = None,
    raw: Path = RAW,
    client: Any = None,
    cutoff: str | None = None,
    annual_release: str | None = None,
    bridge: bool = True,
) -> dict[str, Any]:
    """Build the card document for every state in the block (see module docstring)."""
    from visionhousing.data.sources import bps
    from visionhousing.data.sources.bps_monthly import release_date
    from visionhousing.ledger import load_ledger

    settings = load_settings()
    if rules is None:
        from visionhousing.baseline.places import load_place_rules

        rules = load_place_rules()
    ledger = ledger if ledger is not None else load_ledger()
    cutoff = cutoff or information_cutoff()
    first_year = round(ledger["baseline.first_year"].central)
    horizon = round(ledger["baseline.horizon_years"].central)
    targets = list(range(first_year, first_year + horizon))
    origin = bps.LATEST_YEAR
    gap = list(range(origin + 1, first_year))
    states = [str(s) for s in settings["states"]]
    shipped = shipped_rules()
    need_years = set(int(y) for y in settings["shown_years"])
    rule_objs = {s: _rule(shipped[s], ledger, rules) for s in states}
    for r in rule_objs.values():
        need_years |= set(range(origin - (r.window or 1) + 1, origin + 1))
    annual = _annual_series(states, sorted(need_years), raw, client)
    if annual_release is None:
        from visionhousing.data.http import HttpClient

        url = bps.get_source("bps_state_annual").url(year=origin)
        try:
            annual_release = release_date(client or HttpClient(), url)
        except Exception:
            annual_release = None
    units_label = str(settings["unit_fields_label"])
    controls = [s for s in states if s not in settings["reconcile"]]
    per_state: dict[str, Any] = {}
    carried: dict[str, float] = {}
    basis: dict[str, str] = {}
    for s in states:
        rule = rule_objs[s]
        lo = origin - rule.window + 1
        comp = rule_state_component(rule, annual[s], origin, targets)
        carried[s] = comp / horizon
        reconciled = s in settings["reconcile"]
        basis[s] = (
            f"the shipped rule's state level, mean of {lo}-{origin}"
            if reconciled
            else f"state-series mean of {lo}-{origin}; the shipped level comes from county "
            "shrinkage"
        )
        window_vals = " + ".join(_n(annual[s][y]) for y in range(lo, origin + 1))
        hist = {
            "level_years": [lo, origin],
            "backtest_years": [bps.FIRST_YEAR, origin],
        }
        if rule.method == "top_down":
            hist["share_years"] = [origin - rule.share_window + 1, origin]
        entry: dict[str, Any] = {
            "rule": rule.name,
            "rule_text": rule.describe(origin),
            "annual": {y: annual[s][y] for y in settings["shown_years"]},
            "historical_years": hist,
            "role": "reconciled" if reconciled else "control",
        }
        if reconciled:
            entry["state_component"] = round(comp)
            entry["formula"] = (
                f"state component = {horizon} x mean of {lo}-{origin} state units "
                f"= {horizon} x ({window_vals}) / {rule.window} = {_n(comp)} units "
                f"(rule {rule.name}, state series only; county shares do not change the sum)"
            )
            entry["sources"] = ["bps_state_annual"]
            entry["assumption_ids"] = list(
                dict.fromkeys(
                    [*rule.assumption_ids, "baseline.horizon_years", "baseline.first_year"]
                )
            )
        else:
            entry["note"] = (
                "The shipped middle value comes from county shrinkage toward place-type rates; "
                "county histories, home counts and group assignments are needed to reproduce "
                "it, so the state series is an outside control only."
            )
        per_state[s] = entry
    diagnostics = {}
    for did, spec in (settings.get("window_diagnostics") or {}).items():
        s = str(spec["state"])
        first, last = int(spec["first_year"]["central"]), int(spec["last_year"]["central"])
        ship = float(per_state[s]["state_component"])
        d = window_diagnostic(annual[s], first, last, horizon, ship)
        vals = " + ".join(_n(annual[s][y]) for y in range(first, last + 1))
        n = last - first + 1
        diagnostics[did] = {
            "label": spec["label"],
            "state": s,
            "use": spec["use"],
            "kind": spec["kind"],
            "years": [first, last],
            "annual_mean": round(d["annual_mean"]),
            "five_year": round(d["five_year"]),
            "shipped_state_component": round(ship),
            "difference": round(d["difference"]),
            "difference_pct": round(d["difference_pct"], 4),
            "formula": (
                f"{horizon} x ({vals}) / {n} = {horizon} x {_n(d['annual_mean'])} = "
                f"{_n(d['five_year'])} units; difference from the shipped state component "
                f"{_n(ship)} = {_n(d['difference'])} units ({100 * d['difference_pct']:.1f}%)"
            ),
            "sources": ["bps_state_annual"],
            "assumption_ids": [did, "baseline.horizon_years"],
            "status": (
                "Disclosed historical-window sensitivity. Named after the spike was seen, so "
                "not pre-registered. Not a replacement baseline; never subtracted from any "
                "reform or package result."
            ),
            "rationale": " ".join(str(spec["rationale"]).split()),
        }
    doc: dict[str, Any] = {
        "version": 1,
        "id": "baseline_reconciliation_2026_11",
        "label": "Baseline card and state reconciliation (Building Permits Survey state files)",
        "status": "validation",
        "use": (
            "The API shows each state's card beside the baseline; the release fixture test "
            "checks the reconciled values. Changes no estimate. Method: docs/modules/baseline.md."
        ),
        "provenance": {
            "summary": (
                "What the baseline reads (years, permit columns, data release, information "
                "cutoff, gap year), the shipped rule applied to each state's own totals, a "
                "Pennsylvania window sensitivity and a 2026 nowcast diagnostic."
            ),
            "method": (
                "Census Building Permits Survey state annual and monthly year-to-date files; "
                "visionhousing.baseline.card; settings in assumptions/baseline_card.yaml "
                "(baseline_card)."
            ),
            "generated_by": "visionhousing baseline-card",
            "sources": [SOURCES["bps_state_annual"], SOURCES["bps_state_monthly_ytd"]],
            "limits": [
                "The state component checks the state-level arithmetic only; it does not "
                "check the county split, the range or any reform.",
                *(
                    [f"{', '.join(controls)}: middle value not reproduced here (county shrinkage)."]
                    if controls
                    else []
                ),
                "Release dates are Last-Modified dates on the Census server.",
                "The nowcast rests on part of a year and on history files as posted now; "
                "its warning and sensitivity are shown beside the baseline, never in its "
                "place.",
            ],
        },
        "card": {
            "unit_fields": list(settings["unit_fields"]),
            "unit_fields_label": units_label,
            "data_release": {
                "source": "bps_state_annual",
                "vintage": f"{origin} annual files (final)",
                "last_full_year": origin,
                "release_date": annual_release,
                "release_date_basis": "Last-Modified date of the state annual file",
            },
            "information_cutoff": cutoff,
            "information_cutoff_basis": "as_of in assumptions/outcome.yaml",
            "forecast_window": [targets[0], targets[-1]],
            "forecast_gap": gap,
            "forecast_gap_text": (
                f"{', '.join(str(y) for y in gap)} has no full-year permit count by the cutoff; "
                f"the baseline carries the {origin} rule level through it."
                if gap
                else "No gap: the projected years follow the last full year of data."
            ),
        },
        "states": per_state,
        "diagnostics": diagnostics,
    }
    if bridge:
        doc["bridge"] = _bridge(settings, states, annual, carried, basis, gap, cutoff, raw, client)
        nc = doc["bridge"].get("nowcast") or {}
        spec = (settings.get("bridge") or {}).get("check")
        if spec and nc.get("status") == "available":
            doc["bridge"]["check"] = {
                "id": spec["id"],
                "label": spec["label"],
                "rationale": " ".join(str(spec.get("rationale", "")).split()),
            }
            for s, v in nc["states"].items():
                v["check"] = nowcast_check(
                    v, spec, horizon, per_state[s].get("state_component"), int(nc["year"])
                )
    return _clean(doc)


def _clean(v: Any) -> Any:
    if isinstance(v, Mapping):
        return {(int(k) if isinstance(k, np.integer) else k): _clean(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [_clean(x) for x in v]
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, float | np.floating):
        f = float(v)
        return None if math.isnan(f) else f
    return v


HEADER = """\
# Calibration (validation): baseline card and state reconciliation (generated; do not edit).
# Written by `visionhousing baseline-card` from the Census Building Permits Survey
# state annual files and monthly year-to-date files. What the baseline reads, the
# shipped rule applied to each state's own totals (a release fixture), the
# Pennsylvania window sensitivity and the 2026 nowcast. Changes no estimate
# (settings: assumptions/baseline_card.yaml).
# Method: docs/modules/baseline.md ("Baseline card").
"""


def write_results(doc: Mapping[str, Any], path: Path = RESULTS_PATH) -> Path:
    """Write the card document as YAML with the generated-file header."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.safe_dump(dict(doc), sort_keys=False, allow_unicode=True, width=100)
    path.write_text(HEADER + "\n" + body, encoding="utf-8")
    return path


# --------------------------------------------------------------------------- rule table


def run_rule_table(states: Sequence[str] | None = None) -> dict[str, Any]:
    """The state baseline under each contest rule, per state (heavy: loads each context).

    Built with :func:`visionhousing.baseline.contest.rule_baselines` on the
    state's context (the same permits, place types and widening the engine
    uses), so the shipped rule's row is the engine's baseline.
    """
    from visionhousing.baseline.contest import (
        choosing_rule_text,
        place_info_for_context,
        rule_baselines,
        run_contest,
    )
    from visionhousing.baseline.places import load_place_rules
    from visionhousing.engine.context import load_context

    settings = load_settings()
    spec = dict(settings["rule_table"])
    rules = load_place_rules()
    out_states: dict[str, Any] = {}
    choosing = ""
    for code in states or [str(s) for s in settings["states"]]:
        ctx = load_context(code)
        info = place_info_for_context(ctx)
        contest = run_contest(ctx.permits, ctx.ledger, rules, info)
        rows = rule_baselines(
            ctx.permits, contest, ctx.ledger, rules, widen=not ctx.synthetic, state=ctx.state
        )
        for r in rows:  # whole homes, as the card and the docs print them
            r["state"].update({k: round(float(r["state"][k])) for k in ("p10", "p50", "p90")})
        band = [float(x) for x in contest.band]
        in_band = [r["rule"] for r in rows if band[0] <= float(r["coverage_80"] or 0) <= band[1]]
        out_states[code] = {
            "winner": contest.winner,
            "winner_reason": contest.winner_reason,
            "alternative": contest.alternative or contest.winner,
            "alternative_id": contest.alternative_id,
            "range_shape": contest.shape,
            "coverage_band": band,
            "rules_in_band": in_band,
            "rules": rows,
        }
        choosing = choosing_rule_text(contest.band, contest.tolerance)
    return _clean(
        {
            "version": 1,
            "id": spec["id"],
            "label": spec["label"],
            "status": "validation",
            "use": (
                "Shown on the baseline card and in the Overview beside the shipped baseline. "
                "The other rules' baselines are never subtracted from a reform. Changes no "
                "estimate. Method: docs/modules/baseline.md."
            ),
            "provenance": {
                "generated_by": "visionhousing baseline-card --rule-table",
                "method": (
                    "visionhousing.baseline.contest.rule_baselines on each state's context: "
                    "each rule's own pools and bias-correction decision and the engine's "
                    "small-sample and growth-aware widening; typical housing cycle."
                ),
                "sources": [{"id": "bps_county_annual"}],
            },
            "choosing_rule": choosing,
            "states": out_states,
        }
    )


RULE_TABLE_HEADER = """\
# Calibration (validation): state baseline under each contest rule (generated; do not edit).
# Written by `visionhousing baseline-card --rule-table` (heavy: loads each state's
# context and runs the rule contest). The shipped rule's row is the engine's
# baseline; the other rows are shown beside it and never subtracted from a reform.
# Changes no estimate (settings: assumptions/baseline_card.yaml, rule_table).
# Method: docs/modules/baseline.md ("Baseline card").
"""


def write_rule_table(doc: Mapping[str, Any], path: Path = RULE_TABLE_PATH) -> Path:
    """Write the rule table as YAML with the generated-file header."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.safe_dump(dict(doc), sort_keys=False, allow_unicode=True, width=100)
    path.write_text(RULE_TABLE_HEADER + "\n" + body, encoding="utf-8")
    return path


def rule_table_for(state: str | None, path: Path | None = None) -> dict[str, Any] | None:
    """One state's rule table (``None`` when the file or the state is missing)."""
    where = Path(path) if path is not None else RULE_TABLE_PATH
    if not state or not where.is_file():
        return None
    doc = yaml.safe_load(where.read_text(encoding="utf-8")) or {}
    entry = (doc.get("states") or {}).get(str(state).upper())
    if not entry:
        return None
    return {
        "id": doc.get("id"),
        "label": doc.get("label"),
        "choosing_rule": doc.get("choosing_rule"),
        **entry,
        "source": "assumptions/calibration/baseline_rule_table.yaml",
    }


# --------------------------------------------------------------------------- engine side


def card_for(state: str | None, path: Path | None = None) -> dict[str, Any] | None:
    """The baseline card of one state, for the API; ``None`` if the state has none."""
    if not state:
        return None
    where = Path(path) if path is not None else RESULTS_PATH
    if not where.is_file():
        return None
    doc = yaml.safe_load(where.read_text(encoding="utf-8")) or {}
    code = str(state).upper()
    entry = (doc.get("states") or {}).get(code)
    if not entry:
        return None
    bridge = dict(doc.get("bridge") or {})
    nc = dict(bridge.get("nowcast") or {})
    if "states" in nc:
        nc["state"] = (nc.pop("states") or {}).get(code)
    if bridge:
        bridge["nowcast"] = nc
    return {
        "state": code,
        **dict(doc.get("card") or {}),
        **entry,
        "diagnostics": {
            k: v for k, v in (doc.get("diagnostics") or {}).items() if v.get("state") == code
        },
        "bridge": bridge or None,
        "rule_table": rule_table_for(code),
        "source": "assumptions/calibration/baseline_reconciliation.yaml",
    }


# --------------------------------------------------------------------------- command


def add_parser(sub: Any) -> None:
    """Add ``baseline-card`` to the command line."""
    p = sub.add_parser(
        "baseline-card",
        help="Write the baseline card, state reconciliation and 2026 bridge (state files only)",
    )
    p.add_argument("--out", type=Path, default=RESULTS_PATH, help="results file")
    p.add_argument("--no-bridge", action="store_true", help="skip the monthly nowcast")
    p.add_argument(
        "--rule-table",
        action="store_true",
        help="write only the state baseline under each contest rule (heavy: loads contexts)",
    )
    p.add_argument("--state", action="append", default=None, help="rule table: one state")


def command(args: Any) -> int:
    """Build the card (or, with ``--rule-table``, the rule table) and write the results file."""
    if getattr(args, "rule_table", False):
        codes = [s.upper() for s in args.state] if getattr(args, "state", None) else None
        table = run_rule_table(codes)
        if codes and RULE_TABLE_PATH.is_file():
            old = yaml.safe_load(RULE_TABLE_PATH.read_text(encoding="utf-8")) or {}
            table["states"] = {**(old.get("states") or {}), **table["states"]}
        for s, e in table["states"].items():
            shipped = next(r for r in e["rules"] if r["chosen"])
            print(f"{s}: {e['winner']} ({e['winner_reason']}) P50 {shipped['state']['p50']:,.0f}")
        print(f"wrote {write_rule_table(table)}")
        return 0
    doc = run_card(bridge=not args.no_bridge)
    for s, e in doc["states"].items():
        print(f"{s} ({e['rule']}, {e['role']}): {e.get('state_component', '-')}")
    for k, d in doc["diagnostics"].items():
        print(f"{k}: {d['five_year']} ({d['difference']}, {100 * d['difference_pct']:.1f}%)")
    nc = (doc.get("bridge") or {}).get("nowcast") or {}
    print(f"nowcast: {nc.get('status')} {nc.get('file', '')} {nc.get('release_date', '')}")
    print(f"wrote {write_results(doc, args.out)}")
    return 0
