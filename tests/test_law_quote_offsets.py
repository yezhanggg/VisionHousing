"""State-law quotes are found again at their stated offsets in the fingerprinted text.

A dated state-law record (Vermont, Wyoming, Massachusetts, Pennsylvania, North Carolina) names the
text it was read from (``source_fingerprint``: the SHA-256 of that text) and
where the operative words are (``excerpt_locator``). The locator's first part,
before the first ``;``, is about the fingerprinted text and lists each place as
``offset N ('verbatim words')``; later parts may point into other documents (a
PDF page) and are not checked here.

Two checks:

- always (clean checkout): every offset in the locator's first part carries a
  quote, so an offset with no words to find again cannot slip through, and the
  checker itself fails on a quote that is 13 characters off;
- when the saved copy is on disk (``data/raw/local/law``, any file whose text
  has the record's SHA-256): every quote starts within 2 characters of its
  offset. This check is marked ``realdata`` (the saved copies are not published),
  so ``make test`` leaves it out; without the saved copy a case is skipped, never passed.

Before LR-VT2-R1 no test looked at the offsets at all (``test_law_versions``
only asked for a non-empty locator), which is how three Vermont § 4412(1)(D)
offsets, taken from a differently prepared text, went unnoticed.
"""

from __future__ import annotations

import hashlib
import re
from functools import cache
from pathlib import Path

import pytest
import yaml

from visionhousing.law import timeline as tl

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "data" / "raw" / "local" / "law"
STATES = {"VT", "WY", "MA", "PA", "NC"}
TOLERANCE = 2
_QUOTED = re.compile(r"\b(\d+) \('(.+?)'(?=[),])")
_NUMBER_PAREN = re.compile(r"\b(\d+) \(")


def _state_records() -> list[tl.TimelineRecord]:
    records = list(tl.load_timeline())
    for path in sorted((ROOT / "assumptions" / "law" / "states").glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        records += [tl.TimelineRecord(**r) for r in data.get("records") or []]
    return [r for r in records if r.jurisdiction in STATES]


def _first_part(locator: str) -> str:
    return locator.split(";", 1)[0]


def _quotes(locator: str) -> list[tuple[int, str]]:
    """(offset, words) pairs of the locator's first part; a trailing '...' is cut off."""
    out = []
    for num, words in _QUOTED.findall(_first_part(locator)):
        words = words.split("...", 1)[0].rstrip()
        out.append((int(num), words))
    return out


def _found_near(text: str, offset: int, words: str) -> bool:
    start = max(0, offset - TOLERANCE)
    hit = text.find(words, start, offset + TOLERANCE + len(words))
    return hit != -1 and abs(hit - offset) <= TOLERANCE


def _fingerprint(record: tl.TimelineRecord) -> str:
    return record.source_fingerprint.removeprefix("sha256:")[:64]


@cache
def _saved_texts() -> dict[str, str]:
    """SHA-256 -> text of every saved copy (as stored, and white space collapsed)."""
    out: dict[str, str] = {}
    if not SAVED.is_dir():
        return out
    for path in SAVED.rglob("*"):
        if not path.is_file() or path.stat().st_size > 20_000_000:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for text in (raw, " ".join(raw.split())):
            out.setdefault(hashlib.sha256(text.encode("utf-8")).hexdigest(), text)
    return out


QUOTED_RECORDS = [r for r in _state_records() if _quotes(r.excerpt_locator)]


def test_state_records_with_offsets_quote_each_one():
    assert QUOTED_RECORDS, "no state-law record quotes an offset; the check would be empty"
    for r in _state_records():
        first = _first_part(r.excerpt_locator)
        if "offset" not in first:
            continue
        unquoted = _QUOTED.sub("", first)  # numbers inside the quoted words do not count
        plain = {int(n) for n in _NUMBER_PAREN.findall(unquoted)}
        quoted = {n for n, _ in _quotes(r.excerpt_locator)}
        assert quoted, r.record_id
        assert not plain, (r.record_id, sorted(plain))
        assert re.fullmatch(r"[0-9a-f]{64}", _fingerprint(r)), r.record_id


def test_the_checker_catches_a_shifted_offset():
    text = "x" * 13 + "[Subdivision (1)(D) effective until January 1, 2028; see also"
    locator = "Section text offset 13 ('[Subdivision (1)(D) effective until January 1, 2028 ...]')"
    ((offset, words),) = _quotes(locator)
    assert words == "[Subdivision (1)(D) effective until January 1, 2028"
    assert _found_near(text, offset, words)
    assert _found_near(text, offset + TOLERANCE, words)
    assert not _found_near(text, offset + 13, words)  # the LR-VT2-R1 error
    assert not _found_near(text, offset - 13, words)


@pytest.mark.realdata  # reads the saved law copies in data/raw; deselected by make test
@pytest.mark.parametrize("record", QUOTED_RECORDS, ids=lambda r: r.record_id)
def test_quotes_found_at_their_offsets_in_the_fingerprinted_text(record):
    text = _saved_texts().get(_fingerprint(record))
    if text is None:
        pytest.skip(f"no saved copy with sha256 {_fingerprint(record)[:12]} under {SAVED}")
    for offset, words in _quotes(record.excerpt_locator):
        assert _found_near(text, offset, words), (record.record_id, offset, words, text.find(words))
