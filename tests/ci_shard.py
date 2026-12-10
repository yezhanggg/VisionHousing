"""Split one pytest run into equal-time shards for CI (no plugin, no new package).

CI sets ``VH_CI_SHARD=i/n`` (1 <= i <= n) on each job of a matrix. After the normal
selection (``-m "not realdata"`` and the path arguments of ``make test-unit`` or
``make test-browser``), every shard sees the same list of collected tests and keeps only
its own part; the rest are reported as "deselected". With the variable unset (``make
test`` on a laptop) nothing changes.

How the parts are made, the same way on every runner:

- tests are grouped by file, in collection order;
- each file gets an expected time: the seconds measured on GitHub's runner
  (``tests/ci_durations.json``), else an estimate from its number of tests;
- a test that took at least ``SLOW_TEST`` seconds also has its own measured time (a key
  ``file::test`` in the same file); the rest of its file's time is shared evenly by the
  file's other tests. A few slow tests in a long file (``tests/test_export_static.py``
  runs a whole static export in about a dozen of its tests) must not all land in one
  piece that is counted as an average one;
- a file expected to take longer than one shard's share is cut into a few runs of
  consecutive tests of about equal expected time (the browser file
  ``tests/e2e/test_shell.py`` and ``tests/test_export_static.py`` are the cases today);
- the pieces go, longest first, to the shard with the least expected time.

So each test runs in exactly one shard, and the union of the shards is the full run.
``tests/test_ci_shard.py`` checks this.

Refresh the timings after a green run (download the ``junit-*`` artifacts first):
``uv run python tests/ci_shard.py junit-*/*.xml``.

Pass the junit files of ALL the shards of that run (every ``junit-unit-*`` and ``junit-e2e-*``
artifact) in one call. A file's time is the sum of its tests over every report given, and a
file that was cut into runs had its tests spread over several shards: from one shard's report
alone its time is undercounted, and the refresh writes that smaller time over the full one
(``merge`` replaces every file it sees, with its per-test keys).

A per-test key (``file::test``) may still name a test that was renamed or removed since the
last refresh. That is harmless: a key that matches no collected test is never read, the test
under its new name takes a share of its file's time like any other, and the next refresh of
that file drops the old key.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

ENV = "VH_CI_SHARD"
DURATIONS = Path(__file__).with_name("ci_durations.json")

# Estimates for a file with no measured time (seconds, GitHub's ubuntu-latest runner).
UNIT_PER_TEST = 0.75
BROWSER_PER_TEST = 20.0
BROWSER_PER_FILE = 30.0  # two Vite builds, the static export and the server, per module
# A test measured at or above this many seconds keeps its own time in ci_durations.json.
SLOW_TEST = 10.0


def parse(value: str) -> tuple[int, int]:
    """``"2/6"`` -> ``(2, 6)``; anything else is an error (a typo must not skip tests)."""
    try:
        index, total = (int(part) for part in value.split("/"))
    except ValueError:
        raise ValueError(f"{ENV} must look like 2/6, got {value!r}") from None
    if not 1 <= index <= total:
        raise ValueError(f"{ENV}={value!r}: the shard number must be between 1 and {total}")
    return index, total


def load_durations(path: Path = DURATIONS) -> dict[str, float]:
    if not path.is_file():
        return {}
    return {str(k): float(v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}


def file_of(nodeid: str) -> str:
    return nodeid.split("::", 1)[0]


def estimate(path: str, count: int, durations: dict[str, float]) -> float:
    if path in durations:
        return max(durations[path], 0.1)
    if path.startswith("tests/e2e/"):
        return BROWSER_PER_FILE + BROWSER_PER_TEST * count
    return UNIT_PER_TEST * count


def test_seconds(nodeids: list[str], durations: dict[str, float]) -> dict[str, float]:
    """The expected seconds of every test: its own measured time, else a share of its file's.

    A file's measured time, less the time of its tests measured one by one, is shared
    evenly by its other tests (never less than 0.01 s each, so no test weighs nothing).
    """
    files: dict[str, list[str]] = {}
    for nodeid in nodeids:
        files.setdefault(file_of(nodeid), []).append(nodeid)
    seconds: dict[str, float] = {}
    for path, ids in files.items():
        weight = estimate(path, len(ids), durations)
        own = {n: durations[n] for n in ids if n in durations}
        rest = [n for n in ids if n not in own]
        each = max(weight - sum(own.values()), 0.0) / len(rest) if rest else 0.0
        for n in ids:
            seconds[n] = own.get(n, max(each, 0.01))
    return seconds


def plan(nodeids: list[str], total: int, durations: dict[str, float]) -> list[list[str]]:
    """Split ``nodeids`` (collection order) into ``total`` lists, each in collection order."""
    files: dict[str, list[str]] = {}
    for nodeid in nodeids:
        files.setdefault(file_of(nodeid), []).append(nodeid)

    seconds = test_seconds(nodeids, durations)
    weights = {path: sum(seconds[n] for n in ids) for path, ids in files.items()}
    share = sum(weights.values()) / total if total else 0.0

    pieces: list[tuple[float, list[str]]] = []
    for path, ids in files.items():
        weight = weights[path]
        cuts = min(len(ids), max(1, math.ceil(weight / share))) if share > 0 else 1
        # Consecutive runs of about weight / cuts seconds each: a new run starts where the
        # next test would carry the current one past its part by more than half that test
        # (at most ``cuts`` runs; the last one takes what is left).
        part_target = weight / cuts
        part: list[str] = []
        part_weight = 0.0
        made = 0
        for nodeid in ids:
            if part and part_weight + seconds[nodeid] / 2 > part_target and made < cuts - 1:
                pieces.append((part_weight, part))
                part, part_weight, made = [], 0.0, made + 1
            part.append(nodeid)
            part_weight += seconds[nodeid]
        if part:
            pieces.append((part_weight, part))

    loads = [0.0] * total
    shards: list[set[str]] = [set() for _ in range(total)]
    order = {nodeid: n for n, nodeid in enumerate(nodeids)}
    for weight, part in sorted(pieces, key=lambda p: (-p[0], order[p[1][0]])):
        target = min(range(total), key=lambda s: (loads[s], s))
        loads[target] += weight
        shards[target].update(part)
    return [[nodeid for nodeid in nodeids if nodeid in shard] for shard in shards]


def expected_seconds(nodeids: list[str], total: int, durations: dict[str, float]) -> list[float]:
    """The expected time of each shard (for the log line and the tests)."""
    seconds = test_seconds(nodeids, durations)
    return [sum(seconds[nodeid] for nodeid in shard) for shard in plan(nodeids, total, durations)]


def apply(config, items) -> None:
    """Keep only this shard's tests (called from ``tests/conftest.py``)."""
    value = os.environ.get(ENV, "").strip()
    if not value:
        return
    index, total = parse(value)
    nodeids = [item.nodeid for item in items]
    durations = load_durations()
    keep = set(plan(nodeids, total, durations)[index - 1])
    seconds = expected_seconds(nodeids, total, durations)
    kept = [item for item in items if item.nodeid in keep]
    dropped = [item for item in items if item.nodeid not in keep]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
    items[:] = kept
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(
            f"{ENV}={index}/{total}: {len(kept)} of {len(nodeids)} tests, "
            f"expected {seconds[index - 1] / 60:.1f} min "
            f"(shards {', '.join(f'{s / 60:.1f}' for s in seconds)} min)"
        )


def durations_from_junit(paths: list[str]) -> dict[str, float]:
    """Seconds per test file, summed from pytest ``--junitxml`` reports.

    Each test that took at least ``SLOW_TEST`` seconds also gets its own key ``file::test``.
    """
    import xml.etree.ElementTree as ET

    seconds: dict[str, float] = {}
    slow: dict[str, float] = {}
    for path in paths:
        for case in ET.parse(path).getroot().iter("testcase"):  # noqa: S314
            name = case.get("file")  # written with -o junit_family=xunit1, as CI does
            if not name:
                continue
            took = float(case.get("time", 0))
            seconds[name] = seconds.get(name, 0.0) + took
            if took >= SLOW_TEST:
                cls = case.get("classname", "").rsplit(".", 1)[-1]
                inner = "" if cls == Path(name).stem else f"{cls}::"
                slow[f"{name}::{inner}{case.get('name')}"] = took
    return {k: round(v, 1) for k, v in sorted((seconds | slow).items())}


def merge(old: dict[str, float], fresh: dict[str, float]) -> dict[str, float]:
    """``old`` with every file in ``fresh`` replaced, its per-test times included."""
    files = {file_of(key) for key in fresh}
    kept = {key: value for key, value in old.items() if file_of(key) not in files}
    return dict(sorted((kept | fresh).items()))


if __name__ == "__main__":
    merged = merge(load_durations(), durations_from_junit(sys.argv[1:]))
    DURATIONS.write_text(json.dumps(merged, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {len(merged)} timings (files and slow tests) to {DURATIONS}")
