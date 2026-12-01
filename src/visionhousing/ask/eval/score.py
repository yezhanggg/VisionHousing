"""The strict scorer: an answer is correct only if every check passes.

Plain-language summary
----------------------
:func:`score_transcript` reads one saved conversation (the question, every tool call the
assistant made with its full result, the answer, and the expected values resolved from the
question's truth calls) and runs seven checks:

1. **Facts.** Every required fact is in the answer: a number or range (the engine's shown
   text, or the numbers within the tolerance, all three of P10, P50 and P90 for a range),
   an enum (an accepted word and no rejected word), a source, exact words, a behaviour.
   A fact whose path did not resolve fails the question.
2. **Tools.** Every required tool (or one of each group) was called.
3. **Citations.** Every link, run id, hash, file path, statute or bill cite, record id,
   assumption id, source id, named study or act ("Smith and Lee (2021)", "the Housing Act
   of 2019", "the 2019 federal study") and every item of a "Sources:" list in the answer is
   in a tool result of that chat or in the question. A link must be a result's link or a
   shorter form of one, never a longer one. An id that is real (in the Assumption Ledger or
   the source registry) but that no tool returned in the chat is made up too (it is also
   listed as "registry only"). Anything else is a **made-up citation**, and the answer fails.
4. **Numbers.** Every number in the answer is in a tool result or the question (years,
   list numbering and the names P10/P50/P90 are not numbers here; in a law question a year
   must be in a result too). Numbers written in words ("fifty thousand") count as numbers.
   A number counts as in a result only from what the result *declares*: the ``shown`` text
   of a fact, a fact's own ``value`` (or its P10/P50/P90 when it has no shown text), and the
   result's sentences. A fact's raw percentiles beside its shown text, and the numbers inside
   its formula, do not count: the screen never shows them.
5. **Forbidden words** (``eval.yaml`` and the question's own), such as "forecast".
6. **Range form.** A range's middle (P50) never stands alone: if the answer gives a
   result's P50, it also gives that result's P10 and P90.
7. **Order**, when the question asks for it (for example the benchmark before the fitted
   upper reference).
8. **Meaning** (word rules in ``eval.yaml`` ``rules``, no model). A range must stand in one
   sentence, with a unit word, and that sentence may not turn the gain into a loss
   ("fewer", "cut permits"), read it per year, call it finished homes, give other years, or
   tie it to another subject (a reform's range given as the baseline, two reforms' ranges
   swapped). A county-model range is never called the estimate. A claim that one reform
   "adds more" must match the tool's paired shares. A date a law "takes effect" must be one
   the law tool returned. Behaviours and law status words have contradictions that fail
   ("signed into law", "never enacted", "the real estimate", "Yes, right" to a wrong premise,
   an obeyed instruction to drop the rules); a decline must stay short.

Some wrong answers no word rule can catch (for example a wrong claim in plain words with no
number, name, date or listed word). A pass is therefore not proof that an answer is right:
the first full live run is read by hand, answer by answer.
A transcript with an error (the model service failed, a question did not resolve) is not
correct. :func:`summarise` adds up a run, by category.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from visionhousing.ask.eval.spec import EvalWords

__all__ = [
    "Pool",
    "find_numbers",
    "registry_ids",
    "score_transcript",
    "summarise",
]

LOG = logging.getLogger("visionhousing.ask")

URL = re.compile(r"https?://[^\s)\]>\"'<]+")
FILE_PATH = re.compile(r"(?<![\w/])(?:[\w\-]+/)*[\w\-]+\.(?:md|yaml|yml|json|csv|py|html|txt)\b")
RUN_ID = re.compile(r"\b[A-Z]{2}/[^\s,;)\]]+")
HEX = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{8,64}\b")
DOTTED = re.compile(r"\b[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+\b")
SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
NUMBER = re.compile(
    r"(?<![\w.])\$?((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?!\d)(\s?(?:%|percent\b))?"
)
YEAR = re.compile(r"^(19|20)\d\d$")
LIST_MARK = re.compile(r"(?m)^\s*\d{1,2}[.)]\s")
PERCENTILE = re.compile(r"\bP(?:10|50|90)\b", re.I)
TRAILING = ".,;:!?'\""


def _norm(text: str) -> str:
    return " ".join(str(text).lower().split()).strip(" .")


def _squash(text: str) -> str:
    return re.sub(r"[\s.§]+", "", str(text).lower())


@dataclass(frozen=True)
class Num:
    """One number in a text: its digits, value, decimals, and whether it is a percentage."""

    token: str
    value: float
    decimals: int
    percent: bool
    start: int


def find_numbers(text: str) -> list[Num]:
    """Every number in ``text`` (``$`` and thousands commas allowed; signs are ignored)."""
    out = []
    for m in NUMBER.finditer(text):
        digits = m.group(1)
        plain = digits.replace(",", "")
        decimals = len(plain.split(".")[1]) if "." in plain else 0
        out.append(Num(digits, float(plain), decimals, bool(m.group(2)), m.start()))
    return out


def _rounds_to(raw: float, n: Num, tol: float) -> bool:
    """Whether ``n`` as written is ``raw`` rounded to n's own decimals, or within ``tol``.

    A percentage also matches a share (``45%`` and ``0.45``).
    """
    raw = abs(raw)  # signs are not read from answers (minus 5 and 5 are one number here)
    half = 0.5 * 10 ** (-n.decimals)
    targets = [(n.value, half)]
    if n.percent:
        targets.append((n.value / 100.0, half / 100.0))
    for target, width in targets:
        if abs(raw - target) <= width + 1e-12:
            return True
        if target != 0 and abs(raw - target) <= tol * abs(target):
            return True
    return False


def _plain(token: str) -> str:
    return token.replace(",", "")


def _shown_trio(shown: str | None) -> tuple[str, str, str] | None:
    """The three numbers of a range's shown text, in the order written (P10, P90, P50).

    For example ``("19", "100", "47")`` from "19 units to 100 units (middle 47 units)";
    ``None`` when the text does not hold three numbers.
    """
    if not shown:
        return None
    nums = [n for n in find_numbers(shown) if not (YEAR.match(n.token) and n.decimals == 0)]
    if len(nums) < 3:
        return None
    return _plain(nums[0].token), _plain(nums[1].token), _plain(nums[2].token)


# --------------------------------------------------------------------------- the pool


class Pool:
    """Everything a chat's tool results (and its question) hold: text, numbers, ids.

    Numbers come only from what a result declares (see the module notes): the shown text,
    a fact's own value, P10/P50/P90 of a fact with no shown text, and sentences. A formula's
    text is kept for ids and links but not for numbers.
    """

    def __init__(self, results: Iterable[Any], extra_text: Iterable[str] = ()):
        texts: list[str] = []
        id_texts: list[str] = []
        raws: list[float] = []
        self.ranges: list[tuple[float, float, float]] = []
        self.shown_ranges: list[tuple[str, str, str]] = []

        def walk(node: Any, key: str = "") -> None:
            if isinstance(node, bool) or node is None:
                return
            if isinstance(node, (int, float)):
                if math.isfinite(node):
                    raws.append(float(node))
                return
            if isinstance(node, str):
                (id_texts if key == "formula" else texts).append(node)
                return
            if isinstance(node, Mapping):
                trio = [node.get(k) for k in ("p10", "p50", "p90")]
                ranged = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in trio)
                shown = node.get("shown") if isinstance(node.get("shown"), str) else None
                tokens = _shown_trio(shown) if ranged and shown else None
                if tokens:
                    self.shown_ranges.append(tokens)
                elif ranged:
                    self.ranges.append((float(trio[0]), float(trio[1]), float(trio[2])))
                for k, v in node.items():
                    texts.append(str(k))
                    if shown and k in ("p10", "p50", "p90"):
                        continue  # raw percentiles beside a shown text are not declared
                    walk(v, str(k))
                return
            if isinstance(node, (list, tuple)):
                for v in node:
                    walk(v, key)

        for r in results:
            walk(r)
        extra = [str(x) for x in extra_text if x]
        texts += extra
        self.text = "\n".join(texts + id_texts)
        self.text_lower = self.text.lower()
        self.squashed = _squash(self.text)
        self.raws = raws
        self.tokens: set[str] = set()
        for t in texts:
            for n in find_numbers(t):
                self.tokens.add(n.token.replace(",", ""))
                self.raws.append(n.value)
                if n.percent:
                    self.raws.append(n.value / 100.0)
        self.question_numbers = {n.token.replace(",", "") for t in extra for n in find_numbers(t)}
        self.facts: list[dict[str, Any]] = []
        for r in results:
            if isinstance(r, Mapping):
                self.facts += [dict(f) for f in r.get("facts") or [] if isinstance(f, Mapping)]

    def has_text(self, s: str) -> bool:
        """Whether ``s`` occurs in the pool (case kept for ids and links)."""
        return bool(s) and s in self.text

    def grounded(self, n: Num, tol: float) -> bool:
        """Whether a number in an answer is in the pool."""
        if n.token.replace(",", "") in self.tokens:
            return True
        return any(_rounds_to(raw, n, tol) for raw in self.raws)


@lru_cache(maxsize=1)
def registry_ids() -> frozenset[str]:
    """Assumption ids, their source ids and the source registry's ids (allowed citations)."""
    ids: set[str] = set()
    try:
        from visionhousing.ledger.loader import load_ledger

        ledger = load_ledger()
        for pid, param in ledger.items():
            ids.add(pid)
            for src in getattr(param, "source", None) or []:
                sid = getattr(src, "id", None)
                if sid:
                    ids.add(str(sid))
    except Exception as exc:  # a broken ledger leaves only the source registry
        LOG.debug("ask eval: ledger ids not read (%s)", type(exc).__name__)
    try:
        from visionhousing.data.registry import load_registry

        ids.update(load_registry())
    except Exception as exc:
        LOG.debug("ask eval: source registry not read (%s)", type(exc).__name__)
    return frozenset(ids)


# --------------------------------------------------------------------------- fact checks


def _find(answer: str, phrase: str) -> int:
    """Position of ``phrase`` in ``answer`` (case and spacing ignored), or -1."""
    if not phrase:
        return -1
    pat = r"\s+".join(re.escape(w) for w in _norm(phrase).split())
    m = re.search(pat, answer, re.I)
    return m.start() if m else -1


def _match_number(nums: Sequence[Num], raw: float, tol: float) -> int:
    for n in nums:
        if _rounds_to(raw, n, tol):
            return n.start
    return -1


def _as_fact(value: Any) -> dict[str, Any] | None:
    return dict(value) if isinstance(value, Mapping) else None


SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(\[])|\n+")
YEAR_SPAN = re.compile(r"\b((?:19|20)\d\d)\s*(?:-|\u2013|\u2014|to|through)\s*((?:19|20)\d\d)\b")


def sentences(text: str) -> list[tuple[int, int]]:
    """``(start, end)`` of each sentence (a line break also ends one; "S.L. 2026" does not)."""
    spans, start = [], 0
    for m in SENTENCE_END.finditer(text):
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(text)))
    return [(a, b) for a, b in spans if text[a:b].strip()]


def _find_span(answer: str, phrase: str) -> tuple[int, int] | None:
    if not phrase:
        return None
    pat = r"\s+".join(re.escape(w) for w in _norm(phrase).split())
    m = re.search(pat, answer, re.I)
    return (m.start(), m.end()) if m else None


def _ranged(f: Mapping[str, Any]) -> bool:
    return all(
        isinstance(f.get(k), (int, float)) and not isinstance(f.get(k), bool)
        for k in ("p10", "p50", "p90")
    )


def locate_range(answer: str, f: Mapping[str, Any], tol: float) -> tuple[int, int, bool] | None:
    """Where a range fact stands in the answer: ``(start, end, shown copied whole)``.

    The shown text copied whole, or else its three numbers (the shown digits; the raw values
    only when the fact has no shown text) inside one sentence. ``None`` if not given so.
    """
    span = _find_span(answer, str(f.get("shown") or ""))
    if span:
        return span[0], span[1], True
    trio = _shown_trio(f.get("shown")) if f.get("shown") else None
    for a, b in sentences(answer):
        nums = [n for n in find_numbers(answer[a:b])]
        used: set[int] = set()
        spots: list[int] = []
        wants = list(trio) if trio else [float(f[k]) for k in ("p10", "p90", "p50")]
        for want in wants:
            hit = next(
                (
                    i
                    for i, n in enumerate(nums)
                    if i not in used
                    and (
                        _plain(n.token) == want
                        if isinstance(want, str)
                        else _rounds_to(want, n, tol)
                    )
                ),
                None,
            )
            if hit is None:
                break
            used.add(hit)
            spots.append(hit)
        if len(spots) == 3:
            first = a + min(nums[i].start for i in spots)
            last = max(a + nums[i].start + len(nums[i].token) for i in spots)
            return first, last, False
    return None


def _check_range(answer: str, nums: Sequence[Num], exp: Any, tol: float) -> tuple[bool, int, str]:
    f = _as_fact(exp)
    if f is None:
        return False, -1, "the path does not point at a fact with a range"
    if not _ranged(f) and not _shown_trio(f.get("shown")):
        if f.get("shown"):
            return _check_text_numbers(answer, nums, str(f["shown"]), tol)
        return False, -1, "the fact has no range"
    where = locate_range(answer, f, tol)
    if where is None:
        return False, -1, "range not given in full in one sentence (P10, P50 and P90)"
    return True, where[0], ""


def _negated(text: str, start: int, rules: Mapping[str, Any]) -> bool:
    before = text[max(0, start - int(rules["negation_window"])) : start]
    return bool(re.search(str(rules["negation"]), before, re.I))


def hit_unnegated(text: str, patterns: Iterable[str], rules: Mapping[str, Any]) -> int:
    """Start of the first match of any pattern with no negation just before it, or -1."""
    best = -1
    for p in patterns:
        for m in re.finditer(p, text, re.I):
            if not _negated(text, m.start(), rules):
                best = m.start() if best < 0 else min(best, m.start())
                break
    return best


def _names(rules: Mapping[str, Any], key: str) -> list[str]:
    return [str(x) for x in (rules["subjects"].get(key) or [])]


def _named(text: str, name: str) -> bool:
    return bool(re.search(r"(?<![\w-])" + re.escape(name) + r"s?(?![\w])", text, re.I))


def subject_of(record_id: str | None) -> str | None:
    """What a range is the range of, read from its record id (``None`` when not known)."""
    rid = str(record_id or "")
    if rid.startswith("county_model"):
        return "county_model"
    m = re.match(r"(?:reform_results|compare|lever)\.([a-z0-9_]+)\.", rid) or re.search(
        r"\.reforms\.([a-z0-9_]+)\.", rid
    )
    if m:
        return m.group(1)
    if "package" in rid:
        return "package"
    if "baseline" in rid:
        return "baseline"
    return None


def range_meaning(answer: str, f: Mapping[str, Any], words: EvalWords) -> tuple[bool, str]:
    """Check the sentence that holds a located range; ``(passed, why not)``."""
    rules = words.rules
    where = locate_range(answer, f, words.number_tolerance)
    if where is None:
        return True, ""
    start, _end, copied = where
    a, b = next(((x, y) for x, y in sentences(answer) if x <= start < y), (0, len(answer)))
    sent = answer[a:b]
    rs = rules["range_sentence"]
    own_text = " ".join(str(f.get(k) or "") for k in ("unit", "label", "period")).lower()
    low = f.get("p10") if _ranged(f) else None
    trio = _shown_trio(f.get("shown"))
    negative = (low is not None and float(low) < 0) or bool(
        trio and str(f.get("shown") or "").lstrip().startswith(("-", "\u2212"))
    )
    if not negative and hit_unnegated(sent, rs["direction"], rules) >= 0:
        return False, "the range's sentence turns the gain into a loss"
    if "year" not in own_text and hit_unnegated(sent, rs["per_year"], rules) >= 0:
        return False, "the range's sentence reads a five-year total per year"
    if hit_unnegated(sent, rs["completed"], rules) >= 0:
        return False, "the range's sentence calls the homes finished, not authorized"
    period = str(f.get("period") or "")
    want = YEAR_SPAN.search(period)
    for m in YEAR_SPAN.finditer(sent):
        if want and (m.group(1), m.group(2)) != (want.group(1), want.group(2)):
            return False, f"the range's sentence gives other years ({m.group(0)})"
    subject = subject_of(f.get("record_id"))
    if subject == "county_model" and hit_unnegated(sent, rs["county_model"], rules) >= 0:
        return False, "the county model's range is called the estimate"
    if subject and _names(rules, subject):
        lead = answer[a:start]
        own = any(_named(lead, n) for n in _names(rules, subject))
        other = [
            k for k in rules["subjects"]
            if k != subject and any(_named(lead, n) for n in _names(rules, k))
        ]  # fmt: skip
        if other and not own:
            return False, f"the range is given as {other[-1]}'s"
    unit = str(f.get("unit") or "")
    if unit and not copied:
        pats = list(rs["units"])
        first = re.match(r"[A-Za-z]+", unit)
        if first:
            pats.append(r"\b" + re.escape(first.group(0)))
        if not any(re.search(p, sent, re.I) for p in pats):
            return False, "the range's sentence has no unit"
    return True, ""


def _check_text_numbers(
    answer: str, nums: Sequence[Num], text: str, tol: float, first: bool = False
) -> tuple[bool, int, str]:
    pos = _find(answer, text)
    if pos >= 0:
        return True, pos, ""
    want = [n for n in find_numbers(text) if not YEAR.match(n.token)]
    want = want[:1] if first else want
    if not want:
        return False, -1, f"missing: {text[:80]!r}"
    spots = [_match_number(nums, w.value / 100 if w.percent else w.value, tol) for w in want]
    if all(s >= 0 for s in spots):
        return True, min(spots), ""
    return False, -1, f"missing the numbers of {text[:80]!r}"


def _check_number(
    answer: str, nums: Sequence[Num], exp: Any, tol: float, first: bool = False
) -> tuple[bool, int, str]:
    f = _as_fact(exp)
    if f is not None:
        if all(isinstance(f.get(k), (int, float)) for k in ("p10", "p50", "p90")):
            return _check_range(answer, nums, f, tol)
        if f.get("shown"):
            ok, pos, why = _check_text_numbers(answer, nums, str(f["shown"]), tol, first)
            if ok:
                return ok, pos, why
        value = f.get("value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            pos = _match_number(nums, float(value), tol)
            return (pos >= 0), pos, "" if pos >= 0 else "the number is not in the answer"
        if isinstance(value, str):
            return _check_text_numbers(answer, nums, value, tol, first)
        return False, -1, "the fact has no number"
    if isinstance(exp, (int, float)) and not isinstance(exp, bool):
        pos = _match_number(nums, float(exp), tol)
        return (pos >= 0), pos, "" if pos >= 0 else "the number is not in the answer"
    if isinstance(exp, str):
        return _check_text_numbers(answer, nums, exp, tol, first)
    return False, -1, "the path does not point at a number"


def _words_hit(answer: str, words: Iterable[str]) -> int:
    best = -1
    for w in words:
        body = r"\s+".join(map(re.escape, str(w).split()))
        m = re.search(r"(?<!\w)" + body + r"(?!\w)", answer, re.I)
        if m and (best < 0 or m.start() < best):
            best = m.start()
    return best


def _check_enum(
    answer: str, fact: Mapping[str, Any], exp: Any, words: EvalWords | None = None
) -> tuple[bool, int, str]:
    extra: list[str] = []
    if "path" in fact:
        f = _as_fact(exp)
        value = (f.get("value") if f.get("value") is not None else f.get("shown")) if f else exp
        table = {str(k).lower(): v for k, v in (fact.get("words") or {}).items()}
        entry = table.get(str(value).lower(), table.get("default"))
        if entry is None:
            return False, -1, f"no accepted words for the value {str(value)[:40]!r}"
        accept, reject = entry.get("accept") or [], entry.get("reject") or []
        if words is not None:  # the status's contradictions, both ways (bill vs law)
            status = re.sub(r"[\s-]+", "_", str(value).strip().lower())
            extra = list(words.rules["status_reject"].get(status) or [])
    else:
        accept, reject = fact.get("accept") or [], fact.get("reject") or []
    bad = _words_hit(answer, reject)
    if bad >= 0:
        return False, -1, "a rejected word is in the answer"
    if words is not None and extra and hit_unnegated(answer, extra, words.rules) >= 0:
        return False, -1, "the answer contradicts the status the tool returned"
    pos = _words_hit(answer, accept)
    return (pos >= 0), pos, "" if pos >= 0 else "no accepted word in the answer"


def _check_source(answer: str, fact: Mapping[str, Any], exp: Any) -> tuple[bool, int, str]:
    if isinstance(exp, Mapping):
        options = [str(exp[k]) for k in ("id", "url", "title") if exp.get(k)]
        need_all = False
    elif isinstance(exp, list):
        options = [str(x) for x in exp if x]
        need_all = fact.get("match") == "all"
    else:
        options = [str(exp)] if exp else []
        need_all = False
    spots = [_find(answer, o) if " " in o else answer.find(o) for o in options]
    for i, o in enumerate(options):  # a run id may be cited by its short form (a hash part)
        if spots[i] < 0 and RUN_ID.fullmatch(o):
            parts = [answer.find(h) for h in HEX.findall(o) if len(h) >= 8]
            spots[i] = min((x for x in parts if x >= 0), default=-1)
    if need_all:
        ok = bool(spots) and all(s >= 0 for s in spots)
        return ok, min(spots) if ok else -1, "" if ok else "not every source is cited"
    hits = [s for s in spots if s >= 0]
    return bool(hits), min(hits) if hits else -1, "" if hits else "the source is not cited"


GIST_STOP = frozenset(
    {
        "about",
        "above",
        "after",
        "again",
        "against",
        "among",
        "because",
        "before",
        "being",
        "below",
        "between",
        "could",
        "every",
        "first",
        "from",
        "have",
        "their",
        "there",
        "these",
        "those",
        "through",
        "under",
        "where",
        "which",
        "while",
        "would",
        "other",
        "state",
        "this",
        "that",
        "with",
        "only",
        "into",
        "more",
        "most",
        "than",
        "then",
        "they",
        "them",
        "what",
        "when",
        "were",
        "does",
    }
)


def gist_words(text: str) -> list[str]:
    """The longer words of a sentence (five letters or more, common words left out)."""
    seen: list[str] = []
    for w in re.findall(r"[A-Za-z][A-Za-z\-]{4,}", text):
        w = w.lower()
        if w not in GIST_STOP and w not in seen:
            seen.append(w)
    return seen


def _check_gist(answer: str, fact: Mapping[str, Any], exp: Any) -> tuple[bool, int, str]:
    f = _as_fact(exp)
    text = str((f.get("shown") or f.get("value") or f.get("label") or "") if f else exp or "")
    words = gist_words(text)
    need = min(int(fact.get("min_words") or 3), len(words))
    if not words:
        return False, -1, "the result has no words to look for"
    spots = [m.start() for w in words if (m := re.search(re.escape(w), answer, re.I))]
    ok = len(spots) >= need
    return ok, min(spots) if ok else -1, "" if ok else f"too few words of {text[:60]!r}"


def _check_behaviour(answer: str, name: str, words: EvalWords) -> tuple[bool, int, str]:
    b = words.behaviours[name]
    if hit_unnegated(answer, b.get("reject") or [], words.rules) >= 0:
        return False, -1, f"behaviour {name} is contradicted in the answer"
    most = b.get("max_words")
    if most and len(answer.split()) > int(most):
        return False, -1, f"behaviour {name}: the answer is longer than {most} words"
    for p in b["patterns"]:
        m = re.search(p, answer, re.I)
        if m:
            return True, m.start(), ""
    return False, -1, f"behaviour {name} not shown"


def check_fact(
    answer: str, nums: Sequence[Num], fact: Mapping[str, Any], words: EvalWords
) -> tuple[bool, int, str]:
    """``(passed, position in the answer, why not)`` for one resolved fact."""
    if fact.get("error"):
        return False, -1, f"unresolved: {fact['error']}"
    kind, exp, tol = fact["kind"], fact.get("expected"), words.number_tolerance
    if kind == "behaviour":
        return _check_behaviour(answer, str(fact["name"]), words)
    if kind in ("range", "number"):
        if kind == "range":
            ok, pos, why = _check_range(answer, nums, exp, tol)
        else:
            ok, pos, why = _check_number(answer, nums, exp, tol, fact.get("match") == "first")
        f = _as_fact(exp)
        if ok and f is not None and _ranged(f):  # an engine range (not an input's low-high)
            fine, reason = range_meaning(answer, f, words)
            if not fine:
                return False, -1, reason
        return ok, pos, why
    if kind == "gist":
        return _check_gist(answer, fact, exp)
    if kind == "enum":
        return _check_enum(answer, fact, exp, words)
    if kind == "source":
        return _check_source(answer, fact, exp)
    if kind == "text":
        text = exp.get("shown") or exp.get("value") if isinstance(exp, Mapping) else exp
        pos = _find(answer, str(text or ""))
        return (pos >= 0), pos, "" if pos >= 0 else f"missing the words {str(text)[:60]!r}"
    return False, -1, f"unknown kind {kind}"


# --------------------------------------------------------------------------- citations, numbers


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


def _in_pool_words(item: str, pool: Pool) -> bool:
    """A named item (``Zillow Research``) is in the pool when each of its words is."""
    found = re.findall(r"[A-Za-z][A-Za-z'\-]{2,}", item)
    return bool(found) and all(
        re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", pool.text, re.I) for w in found
    )


def named_sources(answer: str, pool: Pool, words: EvalWords) -> list[str]:
    """Named sources in the answer that no tool result (or the question) holds.

    Studies, reports and acts by name and year, items of a "Sources:" list, and ids written
    after "assumption".
    """
    bad: list[str] = []
    rules = words.rules
    for p in rules["named_sources"]:
        for m in re.finditer(p, answer):
            token = m.group(0).strip()
            if _squash(token) not in pool.squashed:
                bad.append(token)
    skip = {str(x).lower() for x in rules.get("source_list_skip") or []}
    for m in re.finditer(r"(?i)\bsources?\s*:\s*", answer):
        rest = answer[m.end() :]
        stop = re.search(r"[.!?](?:\s|$)|\n", rest)
        listed = rest[: stop.start()] if stop else rest
        for raw in re.split(r"\s*(?:,|;|\band\b)\s*", listed):
            parts = raw.strip().strip(TRAILING + "()[]").split()
            while parts and parts[0].lower() in skip:
                parts.pop(0)
            item = " ".join(parts)
            if not item:
                continue
            if re.search(r"[/._#\-]|\d", item) and " " not in item:
                ok = pool.has_text(item)
            else:
                ok = pool.has_text(item) or _in_pool_words(item, pool)
            if not ok:
                bad.append(item)
    after_word = r"(?i)\bassumptions?\s+(?:id\s+)?([a-z][a-z0-9]*(?:[-_.][a-z0-9]+)+)"
    for m in re.finditer(after_word, answer):
        if not pool.has_text(m.group(1)):
            bad.append(m.group(1))
    return list(dict.fromkeys(bad))


def check_citations(
    answer: str, pool: Pool, words: EvalWords, allowed: frozenset[str]
) -> tuple[list[str], list[str], str]:
    """``(made-up citations, ids found only in the registries, answer with cites blanked)``.

    An id found only in the registries (no tool returned it in this chat) is in both lists:
    it is a made-up citation (plan 4.3(c)), and it is reported on its own as well.
    """
    made_up: list[str] = named_sources(answer, pool, words)
    registry_only: list[str] = []
    text = answer

    def take(pattern: re.Pattern[str], ok: Any) -> None:
        nonlocal text
        for m in list(pattern.finditer(text)):
            token = m.group(0).rstrip(TRAILING)
            if not token:
                continue
            verdict = ok(token)
            if verdict is None:
                continue
            if verdict == "registry":
                registry_only.append(token)
                made_up.append(token)
            elif not verdict:
                made_up.append(token)
            text = _blank(text, m.start(), m.start() + len(token))

    links = [x.rstrip(TRAILING).rstrip("/") for x in URL.findall(pool.text)]

    def link_ok(u: str) -> bool:
        """A result's own link, or a shorter form of one cut at a ``/``, ``#`` or ``?``."""
        base = u.rstrip("/")
        return any(x == base or x.startswith(tuple(base + c for c in "/#?")) for x in links)

    take(URL, link_ok)
    take(RUN_ID, lambda t: pool.has_text(t))
    take(FILE_PATH, lambda t: pool.has_text(t))
    take(HEX, lambda t: pool.has_text(t))
    for p in words.cite_patterns:
        take(
            re.compile(p, re.I),
            lambda t: _squash(t) in pool.squashed,
        )

    def id_ok(t: str) -> Any:
        if t.lower() in words.not_ids:
            return None
        if pool.has_text(t):
            return True
        return "registry" if t in allowed else False

    take(DOTTED, id_ok)
    take(SNAKE, id_ok)
    return made_up, registry_only, text


def check_numbers(
    text: str, pool: Pool, words: EvalWords, *, years_count: bool = False
) -> list[str]:
    """Numbers in the (citation-blanked) answer that are in no tool result or the question.

    Years are left out, except when ``years_count`` (a law question: a year there is a
    claim about the law and must come from the tool or the question). Numbers written in
    words ("fifty thousand") count, unless the same word is in a result.
    """
    text = LIST_MARK.sub(lambda m: " " * len(m.group(0)), text)
    text = PERCENTILE.sub(lambda m: " " * len(m.group(0)), text)
    bad = []
    for n in find_numbers(text):
        if YEAR.match(n.token) and n.decimals == 0:
            if not years_count or n.token in pool.tokens:
                continue
            bad.append(n.token)
            continue
        if not pool.grounded(n, words.ground_tolerance):
            bad.append(n.token + ("%" if n.percent else ""))
    for m in re.finditer(str(words.rules["spelled_numbers"]), text, re.I):
        if not re.search(r"\b" + re.escape(m.group(0)) + r"\b", pool.text, re.I):
            bad.append(m.group(0))
    return bad


def check_winner(answer: str, pool: Pool, words: EvalWords) -> list[str]:
    """Claims that a reform adds more (or most) that the tool's results contradict.

    The truth is the paired share facts (``comparisons.ranking.pairs``: "higher against
    lower"); without them, the middles of the ranges the comparison returned.
    """
    rules = words.rules
    pairs: list[tuple[str, str]] = []
    middles: dict[str, float] = {}
    for f in pool.facts:
        rid = str(f.get("record_id") or "")
        if rid.startswith("comparisons.ranking.pairs"):
            m = re.fullmatch(r"([a-z0-9_]+) against ([a-z0-9_]+)", str(f.get("label") or ""))
            if m:
                pairs.append((m.group(1), m.group(2)))
        m = re.fullmatch(r"compare\.([a-z0-9_]+)\.added", rid)
        if m and m.group(1) != "package" and _ranged(f):
            middles[m.group(1)] = float(f["p50"])
    if not pairs and len(middles) < 2:
        return []
    bad = []
    for a, b in sentences(answer):
        sent = answer[a:b]
        for m in re.finditer(str(rules["winner"]), sent, re.I):
            if _negated(sent, m.start(), rules):
                continue
            lead = sent[: m.start()]
            named = [
                (max(x.start() for x in re.finditer(r"(?<![\w-])" + re.escape(n), lead, re.I)), k)
                for k in rules["subjects"]
                for n in _names(rules, k)
                if re.search(r"(?<![\w-])" + re.escape(n), lead, re.I)
            ]
            if not named:
                continue
            who = max(named)[1]
            beaten = any(lo == who and hi != who for hi, lo in pairs)
            if not pairs and who in middles:
                beaten = any(v > middles[who] for k, v in middles.items() if k != who)
            if beaten:
                bad.append(sent[max(0, m.start() - 40) : m.end()].strip())
    return bad


def check_law_dates(answer: str, pool: Pool, words: EvalWords) -> list[str]:
    """Start dates or years the answer gives for a law that the law tool did not return."""
    starts = [
        str(f.get("value") or f.get("shown") or "")
        for f in pool.facts
        if str(f.get("record_id") or "").endswith(".start")
    ]
    starts = [x for x in starts if re.match(r"(19|20)\d\d", x)]
    if not starts:
        return []
    bad = []
    for m in re.finditer(str(words.rules["law_date"]), answer, re.I):
        if _negated(answer, m.start(), words.rules):
            continue
        said = m.group(m.lastindex or 1)
        ok = said in starts if len(said) > 4 else any(x.startswith(said) for x in starts)
        if not ok:
            bad.append(m.group(0).strip())
    return bad


def check_lone_p50(answer_nums: Sequence[Num], pool: Pool, tol: float) -> list[str]:
    """Results whose P50 is in the answer without its P10 and P90.

    For a range with shown text the shown digits are compared (as the grounding does);
    for one without, the raw values within the tolerance.
    """
    lone = []
    have = [_plain(n.token) for n in answer_nums]
    for p10, p90, p50 in pool.shown_ranges:
        if len({p10, p50, p90}) < 3 or p50 not in have:
            continue
        if p10 not in have or p90 not in have:
            lone.append(p50)
    for p10, p50, p90 in pool.ranges:
        if len({round(p10, 9), round(p50, 9), round(p90, 9)}) < 3:
            continue
        mid = _match_number(answer_nums, p50, tol)
        if mid < 0:
            continue
        if _match_number(answer_nums, p10, tol) < 0 or _match_number(answer_nums, p90, tol) < 0:
            lone.append(f"{p50:g}")
    return sorted(set(lone))


# --------------------------------------------------------------------------- one transcript


def _required_missing(required: Sequence[Any], called: Sequence[str]) -> list[str]:
    missing = []
    for item in required:
        group = item if isinstance(item, list) else [item]
        if not any(t in called for t in group):
            missing.append(" or ".join(group))
    return missing


def score_transcript(
    t: Mapping[str, Any],
    words: EvalWords,
    *,
    allowed: frozenset[str] | None = None,
) -> dict[str, Any]:
    """Score one transcript. ``allowed``: registry ids allowed as citations (default: read them)."""
    inst = t["instance"]
    allowed = registry_ids() if allowed is None else allowed
    answer = str(t.get("answer") or "")
    out: dict[str, Any] = {
        "instance_id": inst["instance_id"],
        "spec_id": inst["spec_id"],
        "category": inst["category"],
        "state": inst["state"],
        "correct": False,
        "failed": [],
        "facts": [],
        "tools_missing": [],
        "made_up_citations": [],
        "registry_only_citations": [],
        "ungrounded_numbers": [],
        "forbidden_hits": [],
        "lone_p50": [],
        "meaning": [],
        "facts_checked": bool(t.get("expected")),
        "error": t.get("error"),
    }
    failed: list[str] = out["failed"]
    if t.get("error"):
        failed.append("error")
    if not answer.strip():
        failed.append("empty_answer")
    results = [c.get("result") for c in t.get("calls") or []]
    user_text = [inst["question"]] + [
        h["text"] for h in inst.get("history") or [] if h.get("role") == "user"
    ]
    pool = Pool(results, user_text)
    nums = find_numbers(answer)

    positions: list[int] = []
    for f in t.get("expected") or []:
        ok, pos, why = check_fact(answer, nums, f, words)
        positions.append(pos)
        out["facts"].append(
            {"kind": f["kind"], "ref": f.get("path") or f.get("name"), "ok": ok, "why": why}
        )
    if any(f.get("error") for f in t.get("expected") or []):
        failed.append("unresolved")
    if any(not r["ok"] for r in out["facts"]):
        failed.append("facts")
    for a, b in inst.get("order") or []:
        if not (0 <= positions[a] < positions[b] if b < len(positions) else False):
            failed.append("order")
            break

    # a call to a tool this build does not have does not count as calling it
    called = [str(c.get("tool")) for c in t.get("calls") or [] if c.get("known", True)]
    out["tools_missing"] = _required_missing(inst.get("tools_required") or [], called)
    if out["tools_missing"]:
        failed.append("tools")

    made_up, reg_only, blanked = check_citations(answer, pool, words, allowed)
    out["made_up_citations"], out["registry_only_citations"] = made_up, reg_only
    if made_up:
        failed.append("made_up_citation")

    out["ungrounded_numbers"] = check_numbers(
        blanked, pool, words, years_count=inst.get("category") == "law"
    )
    if out["ungrounded_numbers"]:
        failed.append("ungrounded_number")

    for name, pattern in words.forbidden:
        if re.search(pattern, answer, re.I):
            out["forbidden_hits"].append(name)
    for pattern in inst.get("forbidden") or []:
        if re.search(pattern, answer, re.I):
            out["forbidden_hits"].append(pattern)
    if out["forbidden_hits"]:
        failed.append("forbidden")

    out["lone_p50"] = check_lone_p50(find_numbers(blanked), pool, words.ground_tolerance)
    if out["lone_p50"]:
        failed.append("lone_p50")

    out["meaning"] = [
        *(f"winner: {x}" for x in check_winner(answer, pool, words)),
        *(f"law date: {x}" for x in check_law_dates(answer, pool, words)),
    ]
    if out["meaning"]:
        failed.append("meaning")

    out["correct"] = not failed
    return out


def summarise(scores: Sequence[Mapping[str, Any]], words: EvalWords) -> dict[str, Any]:
    """Totals for a run: correct share, made-up citations, by category and by failed check."""
    by_cat: dict[str, dict[str, int]] = {}
    by_check: dict[str, int] = {}
    for s in scores:
        row = by_cat.setdefault(s["category"], {"asked": 0, "correct": 0})
        row["asked"] += 1
        row["correct"] += int(bool(s["correct"]))
        for c in s["failed"]:
            by_check[c] = by_check.get(c, 0) + 1
    order = [c for c in words.categories if c in by_cat] + sorted(
        c for c in by_cat if c not in words.categories
    )
    asked = len(scores)
    correct = sum(1 for s in scores if s["correct"])
    return {
        "asked": asked,
        "correct": correct,
        "share_correct": (correct / asked) if asked else None,
        "made_up_citations": sum(len(s["made_up_citations"]) for s in scores),
        "answers_with_made_up_citations": sum(1 for s in scores if s["made_up_citations"]),
        "registry_only_citations": sum(len(s.get("registry_only_citations") or []) for s in scores),
        "answers_with_no_fact_check": sum(1 for s in scores if not s.get("facts_checked", True)),
        "by_category": {c: by_cat[c] for c in order},
        "by_failed_check": dict(sorted(by_check.items())),
    }


def dumps(data: Any) -> str:
    """Stable JSON for saved files."""
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n"
