"""The number check of the AI draft: every number must be one the engine wrote for this run.

Plain-language summary
----------------------
:func:`engine_tokens` reads every piece of text in the engine's run reply (the explanation:
headline, shown ranges, formulas, slides, drivers, limits) and in the fixed-rule hearing brief
built from it, and collects the numbers written there: digit numbers (``1,370``, ``4.5``,
``2027``) and number words (``five``, ``half``). :func:`check_draft` then splits each
paragraph of the draft into sentences. A sentence whose numbers are all in that set is kept;
a sentence with any other number is removed and listed with the numbers that failed, so the
reader sees what was taken out and why. Nothing is rewritten or rounded: a sentence is kept
whole or removed whole.

What the check proves: every number left in the draft is text the engine wrote for this run.
What it does not prove: that a sentence puts that number in the right place. The page says so.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

__all__ = ["CheckedDraft", "check_draft", "engine_tokens", "number_tokens", "sentences"]

_DIGITS = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_NUMBER_WORDS_TEXT = """zero one two three four five six seven eight nine ten eleven twelve
thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty
seventy eighty ninety hundred thousand million billion half halves third thirds quarter quarters
dozen double twice triple"""
NUMBER_WORDS = frozenset(_NUMBER_WORDS_TEXT.split())
_WORD = re.compile(r"[A-Za-z]+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def _norm(token: str) -> str:
    """A digit number without its thousands commas and trailing dot (``1,370`` -> ``1370``)."""
    return token.replace(",", "").rstrip(".")


def number_tokens(text: str) -> list[str]:
    """The numbers in ``text``: digit numbers (commas removed) and number words (lower case)."""
    out = [_norm(t) for t in _DIGITS.findall(text)]
    out += [w.lower() for w in _WORD.findall(text) if w.lower() in NUMBER_WORDS]
    return out


def _strings(obj: Any) -> Iterable[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, Mapping):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)


def engine_tokens(*sources: Any) -> frozenset[str]:
    """Every number written in the text of ``sources`` (run explanation, fixed-rule brief)."""
    found: set[str] = set()
    for src in sources:
        for s in _strings(src):
            found.update(number_tokens(s))
    return frozenset(found)


def sentences(text: str) -> list[str]:
    """A paragraph cut into sentences (at ``.``, ``!`` or ``?`` followed by a new sentence)."""
    return [s.strip() for s in _SENTENCE.split(text.strip()) if s.strip()]


@dataclass
class CheckedDraft:
    """The draft after the check: kept text, removed sentences and counts."""

    brief: list[dict[str, Any]] = field(default_factory=list)
    story: list[dict[str, Any]] = field(default_factory=list)
    removed: list[dict[str, Any]] = field(default_factory=list)
    checked: int = 0

    def to_dict(self) -> dict[str, Any]:
        """The JSON form the web page reads."""
        return {
            "brief": self.brief,
            "story": self.story,
            "removed": self.removed,
            "counts": {"numbers_checked": self.checked, "sentences_removed": len(self.removed)},
        }


def _clip(text: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _check_text(
    text: str, allowed: frozenset[str], where: str, out: CheckedDraft
) -> tuple[str, list[str]]:
    """Keep the sentences whose numbers are all allowed; return the kept text and its numbers."""
    kept, numbers = [], []
    for s in sentences(text):
        tokens = number_tokens(s)
        bad = [t for t in tokens if t not in allowed]
        if bad:
            out.removed.append({"where": where, "text": s, "unchecked": sorted(set(bad))})
            continue
        kept.append(s)
        numbers += tokens
        out.checked += len(tokens)
    return " ".join(kept), numbers


def check_draft(
    draft: Mapping[str, Any], allowed: frozenset[str], limits: Mapping[str, int]
) -> CheckedDraft:
    """Check every heading, paragraph and story page of ``draft`` against ``allowed``.

    A heading or title with an unchecked number is replaced by an empty string (it is listed
    as removed); an empty paragraph or page after the check is dropped.
    """
    out = CheckedDraft()
    text_max, title_max = limits["max_text_chars"], limits["max_title_chars"]
    sections = draft.get("brief") if isinstance(draft.get("brief"), list) else []
    for i, sec in enumerate(sections[: limits["max_sections"]]):
        if not isinstance(sec, Mapping):
            continue
        heading, _ = _check_text(
            _clip(sec.get("heading"), title_max), allowed, f"brief.{i}.heading", out
        )
        paras = []
        raw = sec.get("paragraphs") if isinstance(sec.get("paragraphs"), list) else []
        for j, p in enumerate(raw[: limits["max_paragraphs"]]):
            text, numbers = _check_text(_clip(p, text_max), allowed, f"brief.{i}.{j}", out)
            if text:
                paras.append({"text": text, "numbers": numbers})
        if paras:
            out.brief.append({"heading": heading, "paragraphs": paras})
    pages = draft.get("story") if isinstance(draft.get("story"), list) else []
    for i, page in enumerate(pages[: limits["max_story_pages"]]):
        if not isinstance(page, Mapping):
            continue
        title, _ = _check_text(
            _clip(page.get("title"), title_max), allowed, f"story.{i}.title", out
        )
        text, numbers = _check_text(_clip(page.get("text"), text_max), allowed, f"story.{i}", out)
        if text:
            out.story.append({"title": title, "text": text, "numbers": numbers})
    return out
