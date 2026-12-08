"""Which story page a slide pressed in "5 The story" opens (web/js/content/slides.js, in Node).

The right panel's strip of small slides (web/js/ui/story-strip.js) and the story it opens
(web/js/ui/story.js) each read the scenario's deck. A slide is named by its kind and its place
among the slides of that kind (``slideRefs``), and the story finds that name in its own deck
(``pageOf``), so the right page opens even when one copy of the deck has a slide the other has
not yet (the top drivers come with a run of their own). Checked:

- each slide's name is its kind and how many slides of that kind come before it;
- a name opens the page that carries it, in a deck with or without the drivers slide;
- a name the deck does not carry, or no name, opens page 1 (index 0); an empty deck gives 0.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "js" / "story_pages.mjs"

ONE = [{"kind": k} for k in ("summary", "reform", "drivers", "limits")]
NO_DRIVERS = [{"kind": k} for k in ("summary", "reform", "limits")]
PACKAGE = [{"kind": k} for k in ("summary", "compare", *["reform"] * 5, "package", "limits")]


def call(*calls: tuple[str, list]) -> list:
    exe = shutil.which("node")
    if not exe:
        pytest.fail("node not found: install Node 22.12+ and run make setup")
    payload = [{"fn": fn, "args": args} for fn, args in calls]
    done = subprocess.run(  # noqa: S603 (fixed command, no shell)
        [exe, str(SCRIPT)], input=json.dumps(payload), capture_output=True, text=True,
        check=True, timeout=60, cwd=ROOT,
    )  # fmt: skip
    return json.loads(done.stdout)


def test_each_slide_is_named_by_kind_and_place():
    refs = call(("slideRefs", [PACKAGE]))[0]
    assert refs[0] == {"kind": "summary", "nth": 0}
    assert [r["nth"] for r in refs if r["kind"] == "reform"] == [0, 1, 2, 3, 4]
    assert refs[-1] == {"kind": "limits", "nth": 0}
    assert call(("slideRefs", [[]]), ("slideRefs", [None])) == [[], []]


def test_a_name_opens_its_page_with_or_without_the_drivers_slide():
    limits = {"kind": "limits", "nth": 0}
    drivers = {"kind": "drivers", "nth": 0}
    third_reform = {"kind": "reform", "nth": 2}
    got = call(
        ("pageOf", [ONE, limits]),
        ("pageOf", [NO_DRIVERS, limits]),
        ("pageOf", [ONE, drivers]),
        ("pageOf", [PACKAGE, third_reform]),
        ("pageOf", [PACKAGE, {"kind": "package", "nth": 0}]),
    )
    assert got == [3, 2, 2, 4, 7]


def test_an_unknown_name_or_none_opens_page_one():
    got = call(
        ("pageOf", [NO_DRIVERS, {"kind": "drivers", "nth": 0}]),
        ("pageOf", [ONE, {"kind": "reform", "nth": 1}]),
        ("pageOf", [ONE, None]),
        ("pageOf", [[], {"kind": "summary", "nth": 0}]),
    )
    assert got == [0, 0, 0, 0]
