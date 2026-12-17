"""Search the project's own public documents by plain word match (the Ask ``search_docs`` tool).

Plain-language summary
----------------------
The Ask assistant can look things up in the project's documents: the README, the disclosures,
the data provenance file and every page under ``docs/`` (methods, modules, user guide,
glossary). This module does that search. There is no model and no saved index.

1. **Which files.** Only the paths listed in ``assumptions/ask/docs_search.yaml`` (public,
   committed documents). Whatever that list says, a file is never read when it sits under a
   private or hidden folder (``nopush/``, ``.claude/``, any ``secrets`` folder), is an
   environment file (``.env``), is left out by ``.gitignore``, or is a link pointing outside
   the repository.
2. **Clean.** Before anything is cut, local file paths (a home folder, a mounted drive, a
   temporary folder), e-mail addresses and anything shaped like a key or a password are
   replaced by a short bracketed note, so they can never reach the model.
3. **Cut.** Each document is cut at its headings. A section longer than the passage size
   (about 1,600 characters) is cut again at blank lines, then at line ends; a cut table keeps
   its header row. Each passage keeps its file path, its heading path ("Page > Section") and
   the heading's link anchor (the ``#part`` a web page uses).
4. **Count.** Words are lower-cased, split at anything that is not a letter or digit, common
   words are dropped, and a plural ``s`` is folded (``ranges`` -> ``range``).
5. **Rank.** BM25, the standard word-match score: a passage scores higher when it holds the
   question's rarer words, holds them more often, and is not much longer than the average
   passage. Its two settings (``k1``, ``b``) live in the settings file. A passage counts only
   when it holds at least half of the question's distinct words. The documents written for
   readers of the tool (the user guide, the README, the model and method pages) carry a
   weight above 1 in the settings file, so when they match as well as a code module's note
   they come first. Ties go to the file path, then to the passage's place in the file, so the
   order never changes between runs.

The passages are built in memory the first time a question needs them and rebuilt whenever a
document is added or removed or its change time or size moves (the files are looked at again
at most once every ``recheck_seconds``, one second by default), so a stale index cannot last.
"""

from __future__ import annotations

import fnmatch
import itertools
import math
import re
import threading
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from visionhousing.ledger.loader import ROOT

__all__ = [
    "SETTINGS_DIR",
    "SETTINGS_FILE",
    "DocsIndex",
    "Hit",
    "Passage",
    "SearchSettings",
    "anchor_for",
    "corpus_files",
    "get_index",
    "load_search_settings",
    "pairs",
    "passage_terms",
    "scrub",
    "search",
    "split_passages",
    "tokenize",
    "weight_of",
]

SETTINGS_FILE = "docs_search.yaml"
"""The search settings file, in ``assumptions/ask/``."""

SETTINGS_DIR = ROOT / "assumptions" / "ask"
"""Where the settings file is (the corpus root is :data:`ROOT`, the repository)."""

PRIVATE_PARTS = frozenset({"nopush", "no-push", "secrets", "secret", "node_modules"})
"""Folder names whose files are never read, whatever the settings say."""


# --------------------------------------------------------------------------- settings


@dataclass(frozen=True)
class SearchSettings:
    """Search settings and words, read from ``assumptions/ask/docs_search.yaml``."""

    include: tuple[str, ...]
    max_chars: int
    recheck_seconds: float
    k1: float
    b: float
    default_k: int
    max_k: int
    min_matched_share: float
    stopwords: frozenset[str]
    weights: tuple[tuple[str, float], ...]
    say_exactly: str
    no_query: str
    how_to_answer: tuple[str, ...]
    ranked_note: str


def load_search_settings(folder: Path | str | None = None) -> SearchSettings:
    """Read the search settings (default folder ``assumptions/ask``).

    Raises:
        ValueError: The file is missing a value or a value is out of range.
    """
    root = Path(folder) if folder is not None else SETTINGS_DIR
    data = yaml.safe_load((root / SETTINGS_FILE).read_text(encoding="utf-8")) or {}
    try:
        corpus, passages, ranking, words = (
            data["corpus"], data["passages"], data["ranking"], data["words"]
        )  # fmt: skip
        out = SearchSettings(
            include=tuple(str(p) for p in corpus["include"]),
            max_chars=int(passages["max_chars"]),
            recheck_seconds=float(passages["recheck_seconds"]),
            k1=float(ranking["k1"]),
            b=float(ranking["b"]),
            default_k=int(ranking["default_k"]),
            max_k=int(ranking["max_k"]),
            min_matched_share=float(ranking["min_matched_share"]),
            stopwords=frozenset(str(data.get("stopwords") or "").split()),
            weights=tuple((str(k), float(v)) for k, v in (ranking.get("weights") or {}).items()),
            say_exactly=str(words["say_exactly"]),
            no_query=str(words["no_query"]),
            how_to_answer=tuple(str(x) for x in words["how_to_answer"]),
            ranked_note=str(words["ranked_note"]),
        )
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{SETTINGS_FILE}: missing or malformed value ({exc})") from None
    if out.max_chars < 200 or out.recheck_seconds < 0 or out.k1 < 0 or not 0 <= out.b <= 1:
        raise ValueError(f"{SETTINGS_FILE}: max_chars, k1 or b out of range")
    if not 1 <= out.default_k <= out.max_k or not 0 <= out.min_matched_share <= 1:
        raise ValueError(f"{SETTINGS_FILE}: default_k, max_k or min_matched_share out of range")
    if any(not 0 < w <= 3 for _, w in out.weights):
        raise ValueError(f"{SETTINGS_FILE}: a weight is out of range (above 0, at most 3)")
    return out


def weight_of(path: str, weights: Iterable[tuple[str, float]]) -> float:
    """A document's weight: the first pattern in ``weights`` its path matches, else 1."""
    for pattern, weight in weights:
        if fnmatch.fnmatchcase(path, pattern):
            return weight
    return 1.0


# --------------------------------------------------------------------------- which files


def _gitignore_rules(root: Path) -> list[tuple[bool, str]]:
    """``(negated, pattern)`` rules of the root ``.gitignore`` (none if there is no file)."""
    path = root / ".gitignore"
    if not path.is_file():
        return []
    rules = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        rules.append((negated, line[1:] if negated else line))
    return rules


def _rule_matches(pattern: str, parts: Sequence[str]) -> bool:
    """A plain reading of one ``.gitignore`` pattern against a file's path parts."""
    dir_only = pattern.endswith("/")
    pat = pattern.rstrip("/")
    anchored = "/" in pat
    pat = pat.lstrip("/")
    if anchored:
        # Match the path itself or any folder above it (``data/*`` covers ``data/x/y``).
        return any(fnmatch.fnmatchcase("/".join(parts[:i]), pat) for i in range(1, len(parts) + 1))
    names = parts[:-1] if dir_only else parts
    return any(fnmatch.fnmatchcase(name, pat) for name in names)


def _ignored(rules: list[tuple[bool, str]], parts: Sequence[str]) -> bool:
    ignored = False
    for negated, pattern in rules:
        if _rule_matches(pattern, parts):
            ignored = not negated
    return ignored


def _private(parts: Sequence[str]) -> bool:
    for part in parts:
        low = part.lower()
        if low.startswith(".") or low in PRIVATE_PARTS or low.startswith(".env"):
            return True
    return False


def corpus_files(root: Path | str | None = None, include: Iterable[str] = ()) -> list[str]:
    """The public documents the search may read, as sorted paths relative to ``root``."""
    base = Path(root) if root is not None else ROOT
    real_base = base.resolve()
    rules = _gitignore_rules(base)
    found: set[str] = set()
    for pattern in include:
        for path in base.glob(pattern):
            rel = path.relative_to(base)
            parts = rel.parts
            if not path.is_file() or path.suffix.lower() != ".md":
                continue
            if _private(parts) or _ignored(rules, parts):
                continue
            real = path.resolve()
            if not real.is_relative_to(real_base):
                continue  # a link that leads outside the repository
            # A link is judged by where it leads too: a file in docs/ that points into
            # nopush/, a hidden folder or an ignored path is not read.
            real_parts = real.relative_to(real_base).parts
            if _private(real_parts) or _ignored(rules, real_parts):
                continue
            found.add(rel.as_posix())
    return sorted(found)


# --------------------------------------------------------------------------- cleaning

_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY[A-Z ]*-----.*?(?:-----END [A-Z0-9 ]*-----|\Z)", re.S
)
_KEYS = re.compile(
    r"\b(?:"
    r"(?:AKIA|ASIA)[0-9A-Z]{16}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|xox[abposr]-[A-Za-z0-9-]{10,}"
    r"|AIza[0-9A-Za-z_\-]{30,}"
    r"|[sr]k_(?:live|test)_[0-9A-Za-z]{16,}"
    r"|sk-[A-Za-z0-9_\-]{20,}"
    r"|npm_[A-Za-z0-9]{30,}"
    r"|pypi-[A-Za-z0-9_\-]{40,}"
    r")"
)
_ASSIGNED = re.compile(
    r"(?i)(?<![A-Za-z0-9])((?:[A-Za-z0-9]+[_-])*(?:api[_-]?key|access[_-]?key|secret|token|password|passwd))"
    r"(\s*[:=]\s*)['\"]?[^\s'\"`]{8,}"
)
_ENV_ASSIGNED = re.compile(r"\b([A-Z][A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD))(=)[^\s'\"`]+")
_AUTH_HEADER = re.compile(
    r"\b((?i:authorization)\s*:\s*)(?:(?i:bearer|basic|token)\s+[^\s'\"`]+|(?=\S*\d)[^\s'\"`]{6,})"
)
_BEARER = re.compile(r"\b(Bearer\s+)(?=[A-Za-z0-9._~+/=\-]*\d)[A-Za-z0-9._~+/=\-]{6,}")
_FILE_LINK = re.compile(r"(?i)\bfile://[^\s)\]>`'\"|,;]*")
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")
_PATH_REST = r"[^\s)\]>`'\"|,;]*(?: [^\s)\]>`'\"|,;/]+/[^\s)\]>`'\"|,;]*)*"
"""The rest of a path; a space is kept when the next word leads into a folder ("My Folder/x")."""
_LOCAL_PATH = re.compile(
    r"(?<![\w./~-])(?:/Users|/home|/Volumes|/private|/var/folders|/tmp|/mnt|/root)/"
    + _PATH_REST
    + r"|(?<![\w/])~(?:[A-Za-z][A-Za-z0-9._\-]*)?/"
    + _PATH_REST
    + r"|\b[A-Za-z]:\\(?:Users|Documents and Settings)\\[^\s)\]>`'\"|,;]*"
)
_URL_OR_TOKEN = re.compile(r"(https?://[^\s'\"<>)\]]+)|([A-Za-z0-9+/_\-=]{32,})")


def _token_or_url(m: re.Match[str]) -> str:
    if m.group(1):
        return m.group(1)
    token = m.group(2)
    mixed = (
        any(c.isupper() for c in token)
        and any(c.islower() for c in token)
        and any(c.isdigit() for c in token)
    )
    return "[token removed]" if mixed and _entropy(token) > 4.3 else token


def _entropy(text: str) -> float:
    """Bits per character: random keys sit above about 4.3, words and file names below."""
    n = len(text)
    return -sum(c / n * math.log2(c / n) for c in Counter(text).values())


def scrub(text: str) -> str:
    """``text`` with local paths, e-mail addresses and key-like strings replaced by notes."""
    text = _PRIVATE_KEY.sub("[private key removed]", text)
    text = _KEYS.sub("[key removed]", text)
    text = _ASSIGNED.sub(lambda m: f"{m.group(1)}{m.group(2)}[removed]", text)
    text = _ENV_ASSIGNED.sub(lambda m: f"{m.group(1)}{m.group(2)}[removed]", text)
    text = _AUTH_HEADER.sub(lambda m: f"{m.group(1)}[removed]", text)
    text = _BEARER.sub(lambda m: f"{m.group(1)}[removed]", text)
    text = _EMAIL.sub("[e-mail removed]", text)
    text = _FILE_LINK.sub("[local path removed]", text)
    text = _LOCAL_PATH.sub("[local path removed]", text)
    return _URL_OR_TOKEN.sub(_token_or_url, text)


# --------------------------------------------------------------------------- passages


@dataclass(frozen=True)
class Passage:
    """One passage: the text under one heading (or one piece of a long section)."""

    path: str
    """File path relative to the repository root, e.g. ``docs/glossary.md``."""
    heading: str
    """Heading path, e.g. ``Glossary > Words on the screens``."""
    anchor: str
    """The heading's link anchor (``""`` for text above the first heading)."""
    text: str
    """The passage text, cleaned."""
    order: int
    """Place of the passage in its file (0, 1, ...)."""

    @property
    def source_id(self) -> str:
        """``path#anchor``: what the assistant cites."""
        return f"{self.path}#{self.anchor}" if self.anchor else self.path


_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}")


def _plain_heading(text: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)  # links keep their words
    return text.replace("**", "").replace("__", "").replace("`", "").strip()


def anchor_for(heading: str) -> str:
    """The link anchor a Markdown page gives a heading.

    Lower case, punctuation dropped, each space a hyphen.
    """
    text = _plain_heading(heading).lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def _pieces(block: str, max_chars: int) -> list[str]:
    """Cut one paragraph into pieces of at most ``max_chars`` (tables keep their header)."""
    if len(block) <= max_chars:
        return [block]
    lines = block.split("\n")
    header: list[str] = []
    if len(lines) > 2 and lines[0].lstrip().startswith("|") and _TABLE_RULE.match(lines[1]):
        header, lines = lines[:2], lines[2:]
    out: list[str] = []
    current: list[str] = list(header)
    size = sum(len(x) + 1 for x in current)
    for line in lines:
        while len(line) > max_chars:  # one very long line: cut at a space
            cut = line.rfind(" ", 0, max_chars)
            cut = cut if cut > max_chars // 2 else max_chars
            if len(current) > len(header):
                out.append("\n".join(current))
                current, size = list(header), sum(len(x) + 1 for x in header)
            out.append(line[:cut].rstrip())
            line = line[cut:].lstrip()
        if size + len(line) + 1 > max_chars and len(current) > len(header):
            out.append("\n".join(current))
            current, size = list(header), sum(len(x) + 1 for x in header)
        current.append(line)
        size += len(line) + 1
    if len(current) > len(header) and "\n".join(current).strip():
        out.append("\n".join(current))
    return out


_TERM_ROW = re.compile(r"^\s*\|\s*\*\*([^*|]+)\*\*\s*\|")


def _definition_rows(block: str) -> list[str]:
    """Rows of a table of terms, each under the header; an empty list for any other block.

    A table of terms is one where most rows start with a bold term.
    """
    lines = block.split("\n")
    if len(lines) < 4 or not lines[0].lstrip().startswith("|") or not _TABLE_RULE.match(lines[1]):
        return []
    rows = lines[2:]
    if sum(1 for r in rows if _TERM_ROW.match(r)) * 2 < len(rows):
        return []
    return ["\n".join([*lines[:2], r]) for r in rows if _TERM_ROW.match(r)] + (
        ["\n".join([*lines[:2], *others])]
        if (others := [r for r in rows if r.strip() and not _TERM_ROW.match(r)])
        else []
    )


def _chunks(body: str, max_chars: int) -> list[tuple[str, str | None]]:
    """Cut a section's text at blank lines into chunks of at most about ``max_chars``.

    Returns ``(text, term)`` pairs; ``term`` is the defined term of a term-table row, else None.
    """
    blocks = [b.strip("\n") for b in re.split(r"\n\s*\n", body) if b.strip()]
    out: list[tuple[str, str | None]] = []
    current = ""
    for block in blocks:
        rows = _definition_rows(block)
        if rows:  # a table of terms: one passage per term, each with the header
            if current:
                out.append((current, None))
                current = ""
            for row in rows:
                term = _plain_heading(_TERM_ROW.match(row.split("\n")[2]).group(1))  # type: ignore[union-attr]
                out.extend((p, term) for p in _pieces(row, max_chars))
            continue
        for piece in _pieces(block, max_chars):
            if current and len(current) + 2 + len(piece) > max_chars:
                out.append((current, None))
                current = piece
            else:
                current = f"{current}\n\n{piece}" if current else piece
    if current:
        out.append((current, None))
    return out


def split_passages(path: str, text: str, max_chars: int) -> list[Passage]:
    """Cut one cleaned Markdown document into passages (by heading, then by size)."""
    text = _COMMENT.sub("", text.replace("\r\n", "\n"))
    sections: list[tuple[list[str], str, list[str]]] = []  # (heading path, anchor, lines)
    stack: list[tuple[int, str]] = []
    seen: Counter[str] = Counter()
    current: tuple[list[str], str, list[str]] = ([], "", [])
    in_fence = False
    for line in text.split("\n"):
        if _FENCE.match(line):
            in_fence = not in_fence
        m = None if in_fence else _HEADING.match(line)
        if m is None:
            current[2].append(line)
            continue
        sections.append(current)
        level, title = len(m.group(1)), _plain_heading(m.group(2))
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        base = anchor_for(m.group(2))
        anchor = base if seen[base] == 0 else f"{base}-{seen[base]}"
        seen[base] += 1
        current = ([t for _, t in stack], anchor, [])
    sections.append(current)
    passages: list[Passage] = []
    for titles, anchor, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        heading = " > ".join(titles) if titles else path
        for chunk, term in _chunks(body, max_chars):
            named = f"{heading} > {term}" if term else heading
            passages.append(Passage(path, named, anchor, chunk, len(passages)))
    return passages


# --------------------------------------------------------------------------- words

_WORD = re.compile(r"[^\W_]+")


def _fold(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenize(text: str, stopwords: frozenset[str] = frozenset()) -> list[str]:
    """Plain words of ``text``.

    Lower case, letters and digits only, common words dropped, plural ``s`` folded.
    """
    out = []
    for word in _WORD.findall(text.lower()):
        if word in stopwords or (len(word) < 2 and not word.isdigit()):
            continue
        word = _fold(word)
        if word not in stopwords:
            out.append(word)
    return out


def pairs(words: Sequence[str]) -> list[str]:
    """Neighbouring word pairs (``likely range``).

    A phrase of the question that stands together in a passage counts for more than its two
    words apart.
    """
    return [f"{a} {b}" for a, b in itertools.pairwise(words)]


_BOLD = re.compile(r"\*\*(.+?)\*\*")


def passage_terms(passage: Passage, stopwords: frozenset[str]) -> list[str]:
    """Every counted term of a passage.

    Its words and word pairs, line by line, plus those of its own heading and bold terms once
    more (a passage that names a term defines it).
    """
    out: list[str] = []
    keys = [passage.heading.split(" > ")[-1], *_BOLD.findall(passage.text)]
    for line in [passage.heading, *passage.text.split("\n"), *keys]:
        words = tokenize(line, stopwords)
        out.extend(words)
        out.extend(pairs(words))
    return out


# --------------------------------------------------------------------------- the index


@dataclass(frozen=True)
class Hit:
    """One ranked passage."""

    passage: Passage
    score: float
    rank: int


class DocsIndex:
    """BM25 over the passages of the public documents (built in memory)."""

    def __init__(self, passages: Sequence[Passage], settings: SearchSettings, stamp: Any = None):
        self.passages = list(passages)
        self.settings = settings
        self.stamp = stamp
        self._tf: list[Counter[str]] = []
        self._len: list[int] = []
        self._postings: dict[str, list[int]] = {}
        for i, p in enumerate(self.passages):
            words = passage_terms(p, settings.stopwords)
            counts = Counter(words)
            self._tf.append(counts)
            self._len.append(len(words))
            for word in counts:
                self._postings.setdefault(word, []).append(i)
        n = len(self.passages)
        self._weight = [weight_of(p.path, settings.weights) for p in self.passages]
        self._avg = (sum(self._len) / n) if n else 0.0
        self._idf = {
            w: math.log(1.0 + (n - len(ids) + 0.5) / (len(ids) + 0.5))
            for w, ids in self._postings.items()
        }

    @classmethod
    def build(cls, root: Path | str | None = None, settings: SearchSettings | None = None):
        """Read, clean and cut every corpus file under ``root`` (default: the repository)."""
        base = Path(root) if root is not None else ROOT
        settings = settings or load_search_settings()
        files = corpus_files(base, settings.include)
        passages: list[Passage] = []
        for rel in files:
            text = scrub((base / rel).read_text(encoding="utf-8", errors="replace"))
            passages.extend(split_passages(rel, text, settings.max_chars))
        return cls(passages, settings, stamp=_stamp(base, files))

    def search(self, query: str, k: int | None = None) -> list[Hit]:
        """The best ``k`` passages for ``query`` (empty when nothing counts)."""
        s = self.settings
        k = max(1, min(int(k or s.default_k), s.max_k))
        words = list(dict.fromkeys(tokenize(query, s.stopwords)))
        if not words or not self.passages:
            return []
        need = max(1, math.ceil(s.min_matched_share * len(words) - 1e-9))
        terms = words + list(dict.fromkeys(pairs(tokenize(query, s.stopwords))))
        scores: dict[int, float] = {}
        matched: Counter[int] = Counter()
        for term in terms:
            idf = self._idf.get(term)
            if idf is None:
                continue
            for i in self._postings[term]:
                tf = self._tf[i][term]
                norm = s.k1 * (1.0 - s.b + s.b * self._len[i] / self._avg)
                scores[i] = scores.get(i, 0.0) + idf * tf * (s.k1 + 1.0) / (tf + norm)
                if " " not in term:
                    matched[i] += 1
        scores = {i: v * self._weight[i] for i, v in scores.items()}
        ranked = sorted(
            (i for i, v in scores.items() if v > 0 and matched[i] >= need),
            key=lambda i: (
                -round(scores[i], 9), self.passages[i].path, self.passages[i].order
            ),
        )  # fmt: skip
        return [
            Hit(self.passages[i], round(scores[i], 6), rank)
            for rank, i in enumerate(ranked[:k], start=1)
        ]


def _stamp(base: Path, files: Sequence[str]) -> tuple:
    out = []
    for rel in files:
        st = (base / rel).stat()
        out.append((rel, st.st_mtime_ns, st.st_size))
    return tuple(out)


_LOCK = threading.Lock()
_CACHE: dict[str, tuple[DocsIndex, float]] = {}  # root -> (index, when its files were checked)


def get_index(root: Path | str | None = None, settings: SearchSettings | None = None) -> DocsIndex:
    """The index for ``root``, built at first use and rebuilt when a document changes."""
    base = Path(root) if root is not None else ROOT
    settings = settings or load_search_settings()
    key = str(base.resolve())
    with _LOCK:
        index, checked = _CACHE.get(key, (None, 0.0))
        now = time.monotonic()
        if index is not None and index.settings == settings:
            if now - checked < settings.recheck_seconds:
                return index
            if index.stamp == _stamp(base, corpus_files(base, settings.include)):
                _CACHE[key] = (index, now)
                return index
        index = DocsIndex.build(base, settings)
        _CACHE[key] = (index, time.monotonic())
        return index


def search(query: str, k: int | None = None, root: Path | str | None = None) -> list[Hit]:
    """Search the public documents under ``root`` (default: the repository)."""
    return get_index(root).search(query, k)
