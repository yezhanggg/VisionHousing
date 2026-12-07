"""Stress tests on the saved static export of the ten states (``web/public/data``).

The static site shows saved runs, so the saved files must agree with each other:

- each run file's statewide headline (the package's combined range, or the
  baseline for the baseline run) equals the state row of that run's CSV export,
  value for value: 10 states x (baseline, 5 reforms, package) = 70 triples, plus
  Pennsylvania's two bill runs;
- every record that has P10, P50 and P90 is ordered P10 <= P50 <= P90, in the
  run files and in the CSV exports;
- every run file of a state carries the same three fingerprints (code, data,
  assumptions) and its seed, draws and as-of date;
- a reform whose statewide range is not measured (``shown`` is false) is left out
  of the ranking and listed as not measured there;
- every CSV export carries ``as_of`` and ``limitations`` columns;
- every saved brief (HTML) states the as-of date the run is frozen at.

These read committed files only; nothing is run or written.
"""

from __future__ import annotations

import csv
import sys
from functools import cache
from pathlib import Path

import pytest

from visionhousing.export_static import read_saved

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
STATES = ("MA", "ME", "MI", "NC", "OH", "OR", "PA", "VT", "WA", "WY")
STANDARD = ("baseline", "adu", "missing_middle", "tod", "parking", "fees", "package")
EXTRA = {"PA": ("pa_hb2186", "pa_sb1346")}
RUNS = [(st, run) for st in STATES for run in (*STANDARD, *EXTRA.get(st, ()))]
TRIPLE = ("p10", "p50", "p90")

csv.field_size_limit(sys.maxsize)


@cache
def _run(state: str, name: str) -> dict:
    return read_saved(DATA / state / "runs" / f"{name}.json")


@cache
def _csv(path: Path) -> tuple[tuple[str, ...], tuple[dict[str, str], ...]]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = tuple(reader)
        return tuple(reader.fieldnames or ()), rows


def _headline(run: dict, name: str) -> dict:
    return run["baseline"] if name == "baseline" else run["package"]["combined"]


def test_the_export_holds_exactly_the_expected_states_and_runs():
    found = sorted(p.name for p in DATA.iterdir() if (p / "runs").is_dir())
    assert found == sorted(STATES)
    for st in STATES:
        names = sorted(p.stem for p in (DATA / st / "runs").glob("*.json"))
        assert names == sorted((*STANDARD, *EXTRA.get(st, ()))), st
    assert len([r for r in RUNS if r[1] in STANDARD]) == 70
    assert len(RUNS) == 72


@pytest.mark.parametrize(("state", "name"), RUNS, ids=[f"{s}-{n}" for s, n in RUNS])
def test_run_headline_triple_equals_the_csv_state_row(state, name):
    run = _run(state, name)
    head = _headline(run, name)
    reform = "baseline" if name == "baseline" else "package"
    _, rows = _csv(DATA / state / "exports" / f"{name}.csv")
    match = [
        r
        for r in rows
        if r["scope"] == "state" and r["reform"] == reform and r["measure"] == head["name"]
    ]
    assert len(match) == 1, f"{state} {name}: {len(match)} CSV state rows named {head['name']!r}"
    row = match[0]
    assert row["geography"] == state
    got = tuple(float(row[k]) for k in TRIPLE)
    want = tuple(float(head[k]) for k in TRIPLE)
    assert got == want, f"{state} {name}: CSV {got} != run {want}"


def _triples(value, where: str = ""):
    if isinstance(value, dict):
        vals = [value.get(k) for k in TRIPLE]
        if all(isinstance(v, int | float) and not isinstance(v, bool) for v in vals):
            yield where, vals, value.get("name")
        for k, v in value.items():
            yield from _triples(v, f"{where}/{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _triples(v, f"{where}[{i}]")


@pytest.mark.parametrize("state", STATES)
def test_every_saved_range_is_ordered(state):
    seen = 0
    for st, name in (r for r in RUNS if r[0] == state):
        for where, (p10, p50, p90), label in _triples(_run(st, name)):
            seen += 1
            assert p10 <= p50 <= p90, f"{st}/runs/{name}.json{where} ({label}): {p10, p50, p90}"
    for path in sorted((DATA / state / "exports").glob("*.csv")):
        _, rows = _csv(path)
        for i, r in enumerate(rows):
            if all(r.get(k) not in (None, "") for k in TRIPLE):
                seen += 1
                p10, p50, p90 = (float(r[k]) for k in TRIPLE)
                assert p10 <= p50 <= p90, f"{path.name} row {i + 2} ({r['measure']})"
    assert seen > 100


@pytest.mark.parametrize("state", STATES)
def test_one_fingerprint_set_and_the_run_stamp_per_state(state):
    sets = set()
    for st, name in (r for r in RUNS if r[0] == state):
        run = _run(st, name)
        h = run["hashes"]
        sets.add((h["code"], h["data"], h["assumptions"]))
        for key in ("seed", "draws", "as_of"):
            assert run.get(key) not in (None, ""), f"{st} {name}: no {key}"
        assert run["state"] == state
    assert len(sets) == 1, f"{state}: {len(sets)} fingerprint sets across its run files"


@pytest.mark.parametrize("state", STATES)
def test_a_reform_not_measured_is_left_out_of_the_ranking(state):
    ranking = read_saved(DATA / state / "comparisons" / "ranking.json")["ranking"]
    ranked = set(ranking["reforms"])
    listed = {(m.get("reform") if isinstance(m, dict) else str(m)) for m in ranking["not_measured"]}
    hidden = set()
    for st, name in (r for r in RUNS if r[0] == state):
        for key, out in (_run(st, name).get("reform_results") or {}).items():
            if out.get("shown") is False:
                hidden.add(key)
                assert out.get("not_measured"), f"{st} {name} {key}: hidden with no reason"
    assert not hidden & ranked, f"{state}: not measured but ranked: {sorted(hidden & ranked)}"
    assert hidden <= listed, f"{state}: not measured but not listed: {sorted(hidden - listed)}"
    assert listed <= hidden, f"{state}: listed as not measured but shown: {sorted(listed - hidden)}"


@pytest.mark.parametrize("state", STATES)
def test_every_csv_carries_as_of_and_limitations(state):
    paths = sorted((DATA / state / "exports").glob("*.csv"))
    assert len(paths) == len(STANDARD) + len(EXTRA.get(state, ()))
    for path in paths:
        fields, rows = _csv(path)
        assert "as_of" in fields and "limitations" in fields, path.name
        assert rows and all(r["as_of"] for r in rows), f"{path.name}: empty as_of"


@pytest.mark.parametrize("state", STATES)
def test_every_saved_brief_states_its_frozen_date(state):
    missing = []
    for st, name in (r for r in RUNS if r[0] == state):
        as_of = _run(st, name)["as_of"]
        html = (DATA / st / "exports" / f"{name}.html").read_text(encoding="utf-8")
        if as_of not in html:
            missing.append(f"{name}.html (as_of {as_of})")
    assert not missing, f"{state}: brief without its frozen date: {missing}"
