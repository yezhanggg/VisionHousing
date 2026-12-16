"""The Answer's small funnel says a scope every step label shares once, not on every row.

`sharedTail` (web/js/lib/format.js) finds the " (…)" ending, with balanced brackets, that every
label shares; the funnel card shows it once beside its title. Run in Node.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORMAT = ROOT / "web" / "js" / "lib" / "format.js"
TOD = " (tod, 1/2 mile (rail) or 1/4 mile (frequent bus))"


def tails(cases: list[list[str]]) -> list[str]:
    node = shutil.which("node")
    assert node, "node not found: install Node 22.12+ and run make setup"
    script = (
        f"import {{ sharedTail }} from {json.dumps(FORMAT.as_uri())};"
        f"process.stdout.write(JSON.stringify({json.dumps(cases)}.map(sharedTail)));"
    )
    done = subprocess.run(  # noqa: S603 (fixed command)
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )  # fmt: skip
    return json.loads(done.stdout)


def test_shared_scope_is_found_with_its_inner_brackets():
    rows = [
        f"Land within 1/2 mile (rail) of a major transit stop{TOD}",
        f"Land where a mid-rise building pencils{TOD}",
    ]
    assert tails([rows]) == [TOD]


def test_no_shared_scope_gives_nothing():
    assert tails(
        [["a (x)", "b (y)"], ["only one (x)"], ["a (x)", "b"], [TOD.strip(), f"b{TOD}"]]
    ) == ["", "", "", ""]
