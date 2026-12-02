"""The word check: one vocabulary on screen (PRODUCT_SPINE.md §2 rule 5).

Runs web/scripts/word-check.mjs, which reads every web/js file and fails on a word the
glossary retires (web/js/content/glossary.js `RETIRED`) or on a "Soon" placeholder. Also
checks the retired list itself: each old word maps to one of the six spine words, and none of
the six is retired. Needs Node on the PATH (the web build needs it anyway); no browser.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "web" / "scripts" / "word-check.mjs"
GLOSSARY = ROOT / "web" / "js" / "content" / "glossary.js"
SPINE_WORDS = {"likely range", "middle", "homes added", "baseline", "current law", "evidence grade"}


def test_no_retired_word_in_web_js() -> None:
    node = shutil.which("node")
    assert node, "node not found: install Node 22.12+ and run make setup"
    done = subprocess.run(  # noqa: S603
        [node, str(SCRIPT)], capture_output=True, text=True, timeout=60, check=False
    )
    assert done.returncode == 0, done.stderr


def test_retired_words_map_to_the_spine_words() -> None:
    text = GLOSSARY.read_text(encoding="utf-8")
    block = text[text.index("export const RETIRED = {") : text.index("};", text.index("RETIRED"))]
    pairs = re.findall(r'"([^"]+)":\s*"([^"]+)"', block)
    assert pairs, "the glossary retires no word"
    for old, new in pairs:
        assert new in SPINE_WORDS, (old, new)
        assert old not in SPINE_WORDS, old
