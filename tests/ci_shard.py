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
- a file expected to take longer than one shard's share is cut into a few runs of
  consecutive tests (the browser file ``tests/e2e/test_shell.py`` is the case today);
- the pieces go, longest first, to the shard with the least expected time.

So each test runs in exactly one shard, and the union of the shards is the full run.
``tests/test_ci_shard.py`` checks this.

Refresh the timings after a green run (download the ``junit-*`` artifacts first):
``uv run python tests/ci_shard.py junit-*/*.xml``.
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


def plan(nodeids: list[str], total: int, durations: dict[str, float]) -> list[list[str]]:
    """Split ``nodeids`` (collection order) into ``total`` lists, each in collection order."""
    files: dict[str, list[str]] = {}
    for nodeid in nodeids:
        files.setdefault(file_of(nodeid), []).append(nodeid)

    weights = {path: estimate(path, len(ids), durations) for path, ids in files.items()}
    share = sum(weights.values()) / total if total else 0.0

    pieces: list[tuple[float, list[str]]] = []
    for path, ids in files.items():
        weight = weights[path]
        cuts = min(len(ids), max(1, math.ceil(weight / share))) if share > 0 else 1
        size = math.ceil(len(ids) / cuts)
        for start in range(0, len(ids), size):
            part = ids[start : start + size]
            pieces.append((weight * len(part) / len(ids), part))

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
    files: dict[str, int] = {}
    for nodeid in nodeids:
        files[file_of(nodeid)] = files.get(file_of(nodeid), 0) + 1
    per_test = {path: estimate(path, n, durations) / n for path, n in files.items()}
    return [
        sum(per_test[file_of(nodeid)] for nodeid in shard)
        for shard in plan(nodeids, total, durations)
    ]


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
    """Seconds per test file, summed from pytest ``--junitxml`` reports."""
    import xml.etree.ElementTree as ET

    seconds: dict[str, float] = {}
    for path in paths:
        for case in ET.parse(path).getroot().iter("testcase"):  # noqa: S314
            name = case.get("file")  # written with -o junit_family=xunit1, as CI does
            if not name:
                continue
            seconds[name] = seconds.get(name, 0.0) + float(case.get("time", 0))
    return {k: round(v, 1) for k, v in sorted(seconds.items())}


if __name__ == "__main__":
    merged = load_durations() | durations_from_junit(sys.argv[1:])
    DURATIONS.write_text(json.dumps(merged, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {len(merged)} file timings to {DURATIONS}")
