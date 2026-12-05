"""The word check, extended to engine text (one vocabulary on every surface).

``tests/test_word_check.py`` checks the web strings. This file checks the words the
engine writes: every text in the explained payload and the brief for a Testland run,
the sentence-writing modules (explain, report, api, ask), and the user-facing
assumption files (limits, outcome, scenarios, variants, law changes, Ask tools).
The retired words come from ``web/js/content/glossary.js`` ``RETIRED``, so there is
one list. A retired word inside a named comparison ("freeze today's rules", the
current-law-versus-frozen check) is allowed: it names that comparison.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = ROOT / "web" / "js" / "content" / "glossary.js"
SRC = ROOT / "src" / "visionhousing"
SENTENCE_DIRS = ("explain", "report", "api", "ask")
ASSUMPTION_FILES = (
    "limits.yaml",
    "outcome.yaml",
    "scenarios.yaml",
    "variants.yaml",
    "law_changes.yaml",
    "ask/tools.yaml",
    "parameters.yaml",
)
ALLOWED = ("freeze today's rules",)
"""Named comparisons that keep their name."""


def retired() -> list[str]:
    text = GLOSSARY.read_text(encoding="utf-8")
    start = text.index("export const RETIRED = {")
    block = text[start : text.index("};", start)]
    words = [old for old, _ in re.findall(r'"([^"]+)":\s*"([^"]+)"', block)]
    assert words, "the glossary retires no word"
    return words


def hits(text: str, words: list[str]) -> list[str]:
    low = text.lower().replace("\u2019", "'")
    for a in ALLOWED:
        low = low.replace(a, "")
    return [w for w in words if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", low)]


def strings(obj: Any) -> Iterator[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from strings(v)


@pytest.mark.parametrize("folder", SENTENCE_DIRS)
def test_sentence_modules_use_no_retired_word(folder: str) -> None:
    words = retired()
    bad = []
    for p in sorted((SRC / folder).rglob("*.py")):
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            found = hits(line, words)
            if found:
                bad.append(f"{p.relative_to(ROOT)}:{n}: {found}")
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("name", ASSUMPTION_FILES)
def test_user_facing_assumption_text_uses_no_retired_word(name: str) -> None:
    words = retired()
    text = (ROOT / "assumptions" / name).read_text(encoding="utf-8")
    bad = [
        f"{name}:{n}: {hits(line, words)}"
        for n, line in enumerate(text.splitlines(), 1)
        if hits(line, words)
    ]
    assert not bad, "\n".join(bad)


def test_engine_payload_and_brief_use_no_retired_word() -> None:
    from visionhousing.engine import run
    from visionhousing.explain import explain
    from visionhousing.report import brief_blocks, to_markdown

    words = retired()
    result = run("TL", ["adu", "fees", "parking"], seed=0)
    explained = explain(result)
    texts = list(strings(explained))
    texts.append(to_markdown(brief_blocks(result, explained, run_date="2026-11-22")))
    bad = sorted({w for t in texts for w in hits(t, words)})
    assert not bad, bad
