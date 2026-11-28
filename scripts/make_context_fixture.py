"""Build Testland's context example: made-up tables so the context tests run offline.

What it is: ``tests/fixtures/context/`` holds a synthetic indicator registry
(``indicators.yaml``, written by hand: words and settings only), a declared Patterns
example (``preregistration.yaml``) and the tables the context build writes for Testland
(``TL/``) and for the every-state table (``US/``, Testland's state row only). Nothing in it
is real.

How it is made: the real build (``visionhousing.context.build.build``) runs the synthetic
builder (``visionhousing.context.indicators.synthetic``), which reads Testland's own
tables and one seeded standard-library generator. So the fixture goes through the same
checks and writer as a real state, and every number in it is generated.

How it stays identical run to run: fixed seed, sorted rows, fixed number format, gzip
with no time stamp, and no build date in the manifest. ``tests/test_context_contract.py``
rebuilds it into a temporary folder and compares the bytes.

Usage: ``uv run python scripts/make_context_fixture.py [--out tests/fixtures/context]``.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from visionhousing.context.build import build
from visionhousing.context.store import FIXTURE_ROOT

REGISTRY = FIXTURE_ROOT / "indicators.yaml"


def make(out: Path) -> list[str]:
    """Write the Testland and US context folders under ``out``; return the files written."""
    out.mkdir(parents=True, exist_ok=True)
    build("TL", root=out, registry_path=REGISTRY)
    build("US", root=out, registry_path=REGISTRY)
    return sorted(
        p.relative_to(out).as_posix()
        for p in out.rglob("*")
        if (p.is_file() and p.suffix == ".gz") or p.name == "context_manifest.json"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=FIXTURE_ROOT, help="fixture folder")
    args = parser.parse_args(argv)
    for name in make(args.out):
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
