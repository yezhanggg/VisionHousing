"""Run every ledger entry at the low and at the high end of its range, one at a time.

The stress tests (``tests/test_stress_*.py``) check the engine on the two made-up
states (Testland and the demo state) with a sample of extreme inputs. This script
is the exhaustive form for a real state: for each of the ledger's entries it runs
the five benchmark reforms together with that one entry pinned at its low end,
then at its high end (323 entries, so 646 runs), all at one seed and one number of
draws. Everything else keeps its own draws.

For each run it writes one JSON line:

- ``id``, ``end``: the ledger entry and the end it was pinned at;
- ``p10``, ``p50``, ``p90``: the package's combined added units 2027-2031 for the
  state (the five reforms together);
- ``checks``: each check's name and whether it held; ``passed``: all held.

The checks are the same as the tests': every value finite, no reform removes
homes in any county or draw, P10 <= P50 <= P90 on every range record, the package
equals the sum of the parts minus the lots counted twice plus the interactions in
every draw (and is never above the parts plus the interactions), and the counties
add up to the state. A run that raises an error is written with its error text and
``passed`` false; the sweep goes on.

It reads the built state pack and writes only the output file, which must lie
outside the repository. It changes no preset and no file in the repository.

Usage::

    uv run python scripts/stress_sweep.py --state PA --draws 200 --out /some/folder/pa.jsonl
    uv run python scripts/stress_sweep.py --state TL --draws 50 --out /tmp/tl.jsonl --limit 10
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from visionhousing.engine.context import load_context
from visionhousing.engine.core import compute

REPO = Path(__file__).resolve().parents[1]
FIVE = ("adu", "missing_middle", "tod", "parking", "fees")
TOL = 1e-6


def _close(a: Any, b: Any) -> bool:
    """True when two arrays agree in every draw, within a small relative tolerance."""
    diff = abs(a - b)
    return bool((diff <= TOL * (1.0 + abs(b))).all())


def checks(res: Any) -> dict[str, bool]:
    """The stress checks on one engine result, by name."""
    reforms = list(res.reforms.values())
    pkg = res.package
    parts = sum(o.state_draws for o in reforms)
    finite = all(
        bool((abs(arr) < float("inf")).all())
        for arr in [
            *(o.county_draws for o in reforms),
            pkg.state_draws,
            pkg.overlap_draws,
            pkg.interaction_draws,
        ]
    )
    ranges = [r for r in res.records() if r.is_range]
    return {
        "finite": finite,
        "no_reform_removes_homes": all(bool((o.county_draws >= -1e-9).all()) for o in reforms),
        "package_not_negative": bool((pkg.state_draws >= -1e-9).all()),
        "ranges_ordered": all(r.p10 <= r.p50 <= r.p90 for r in ranges),
        "package_identity": _close(
            pkg.state_draws, parts - pkg.overlap_draws + pkg.interaction_draws
        ),
        "package_bound": bool((pkg.state_draws <= parts + pkg.interaction_draws + 1e-6).all()),
        "counties_add_to_state": _close(pkg.county_draws.sum(axis=0), pkg.state_draws),
    }


def one_run(ctx: Any, pid: str, end: str, seed: int, draws: int) -> dict[str, Any]:
    """Run the five reforms with one entry pinned at one end; return the JSON line."""
    line: dict[str, Any] = {"id": pid, "end": end, "seed": seed, "draws": draws}
    started = time.monotonic()
    try:
        res = compute(ctx, list(FIVE), {pid: end}, seed=seed, draws=draws)
    except Exception as exc:  # report it and go on: one bad entry must not stop the sweep
        line.update(error=f"{type(exc).__name__}: {exc}", passed=False)
        return line
    combined = res.package.combined
    found = checks(res)
    line.update(
        p10=combined.p10,
        p50=combined.p50,
        p90=combined.p90,
        checks=found,
        passed=all(found.values()),
        seconds=round(time.monotonic() - started, 3),
    )
    return line


def _outside_repo(path: Path) -> Path:
    out = path.expanduser().resolve()
    if out == REPO or REPO in out.parents:
        raise SystemExit(f"--out must lie outside the repository ({REPO}); got {out}")
    return out


def main(argv: list[str] | None = None) -> int:
    """Run the sweep; return 0 when every run passed every check, else 1."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--state", required=True, help="state code (TL for Testland)")
    ap.add_argument("--draws", type=int, default=200, help="Monte Carlo draws per run")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True, help="JSON-lines file (outside the repo)")
    ap.add_argument("--folder", type=Path, default=None, help="read the pack from this folder")
    ap.add_argument("--limit", type=int, default=None, help="only the first N entries")
    args = ap.parse_args(argv)

    out = _outside_repo(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ctx = load_context(args.state, folder=args.folder) if args.folder else load_context(args.state)
    ids = sorted(ctx.ledger)[: args.limit] if args.limit else sorted(ctx.ledger)
    failed = 0
    with out.open("w", encoding="utf-8") as f:
        for pid in ids:
            for end in ("low", "high"):
                line = one_run(ctx, pid, end, args.seed, args.draws)
                failed += not line["passed"]
                f.write(json.dumps(line, sort_keys=True) + "\n")
                f.flush()
    total = 2 * len(ids)
    print(f"{args.state}: {total - failed} of {total} runs passed every check; written to {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
