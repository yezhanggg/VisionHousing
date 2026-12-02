"""Bill text: an official page turned into plain text, and the word-for-word quote search.

Plain-language summary
----------------------
:func:`html_to_text` turns a legislature's HTML page into plain text with Python's own HTML
reader. It leaves out scripts, styles and the page head; words a bill strikes out (``<s>``,
``<strike>``, ``<del>`` and text styled ``line-through``), because they would stop being law;
and the line numbers, page footers and margin arrows of pages converted from print (marked
``data-islnnbr``, ``data-footer``, ``data-arrow-t``). Block ends become line breaks.

:class:`BillText` holds that text in a normalised form for searching, with a map back to
the original characters. Normalising changes only how a passage is typed, never its words:

- Unicode compatibility forms are folded (NFKC: a non-breaking space becomes a space, the
  "fi" ligature becomes "fi");
- curly quotes become straight quotes, the hyphen and dash characters become "-";
- soft hyphens and zero-width characters are dropped;
- every run of white space becomes one space, except after a hyphen inside a word that goes
  on in lower case ("single- family", a word broken at a line end in a page made from print,
  reads "single-family").

Capitals, spelling, digits and all other punctuation stay exactly as they are, so a
paraphrase, a changed number, a shortened passage ("...") or a passage from another bill is
not found. :meth:`BillText.find` returns every place a quote occurs, and
:meth:`BillText.original` gives the bill's own characters there, which is what the reader
is shown.
"""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser

__all__ = ["BillText", "Match", "html_to_text", "normalise", "text_sha256"]

_SKIP_TAGS = frozenset({"script", "style", "head", "s", "strike", "del", "noscript", "template"})
_SKIP_ATTRS = ("data-islnnbr", "data-footer", "data-arrow-t")
_BLOCK = frozenset(
    {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section",
     "article", "blockquote", "pre", "hr", "title", "td"}
)  # fmt: skip
_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
     "track", "wbr"}
)  # fmt: skip

_FOLD = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2015": "-",
    "\u2212": "-",
}  # fmt: skip
_DROP = frozenset({"\u00ad", "\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"})


class _Reader(HTMLParser):
    """Collects the text of a page, skipping struck-out words and print furniture."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[tuple[str, bool]] = []  # (tag, skips)
        self.skip = 0

    def _skips(self, tag: str, attrs: list[tuple[str, str | None]]) -> bool:
        if tag in _SKIP_TAGS:
            return True
        names = {k.lower() for k, _ in attrs}
        if any(a in names for a in _SKIP_ATTRS):
            return True
        style = " ".join((v or "") for k, v in attrs if k.lower() == "style").lower()
        return "line-through" in style.replace(" ", "")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _BLOCK and not self.skip:
            self.parts.append("\n")
        if tag in _VOID:
            return
        skips = self._skips(tag, attrs)
        self.stack.append((tag, skips))
        if skips:
            self.skip += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in _BLOCK and not self.skip:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _VOID:
            return
        # Close back to the matching open tag (pages are not always well formed).
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                for _, skips in self.stack[i:]:
                    if skips:
                        self.skip -= 1
                del self.stack[i:]
                break
        if tag in _BLOCK and not self.skip:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def _decode(raw: bytes, content_type: str = "") -> str:
    """Bytes to text with the charset the header or the page declares (else UTF-8)."""
    found = re.search(r"charset=[\"']?([A-Za-z0-9_\-]+)", content_type or "")
    if not found:
        found = re.search(rb"charset=[\"']?([A-Za-z0-9_\-]+)", raw[:4096])
    charset = found.group(1) if found else "utf-8"
    if isinstance(charset, bytes):
        charset = charset.decode("ascii", "replace")
    try:
        return raw.decode(charset, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def html_to_text(raw: bytes | str, content_type: str = "") -> str:
    """Plain text of an HTML page: struck-out words and print furniture left out.

    White space inside a line is collapsed; line breaks are kept between blocks; empty lines
    are dropped. Washington's "((" "))" deletion brackets left empty by a struck passage are
    removed.
    """
    text = raw if isinstance(raw, str) else _decode(raw, content_type)
    reader = _Reader()
    reader.feed(text)
    reader.close()
    out = html.unescape("".join(reader.parts)).replace("\u00a0", " ")
    out = re.sub(r"\(\(\s*\)\)", " ", out)
    lines = (" ".join(line.split()) for line in out.split("\n"))
    return "\n".join(line for line in lines if line)


def _fold_char(ch: str) -> str:
    if ch in _DROP:
        return ""
    if ch in _FOLD:
        return _FOLD[ch]
    folded = unicodedata.normalize("NFKC", ch)
    return "".join(_FOLD.get(c, c) for c in folded if c not in _DROP)


def normalise(text: str) -> str:
    """The search form of ``text`` (see the module notes); no map back."""
    return BillText(text).norm if text else ""


def text_sha256(text: str) -> str:
    """SHA-256 of the text as UTF-8 (the fingerprint a fetched page is kept under)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Match:
    """One place a quote was found: start and end in the original text."""

    start: int
    end: int


@dataclass
class BillText:
    """A bill's text with its normalised search form and the map back to the original."""

    text: str
    norm: str = field(init=False)
    _map: list[int] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        chars: list[str] = []
        where: list[int] = []
        space = False
        for i, ch in enumerate(self.text):
            for c in _fold_char(ch):
                if c.isspace():
                    space = bool(chars)  # no leading space
                    continue
                if space:
                    # "single- family" (a word broken at a line end in a page made from print)
                    # reads as "single-family": no space after a hyphen inside a word.
                    joined = len(chars) > 1 and chars[-1] == "-" and chars[-2].isalpha()
                    if not (joined and c.islower()):
                        chars.append(" ")
                        where.append(i)
                    space = False
                chars.append(c)
                where.append(i)
        self.norm = "".join(chars)
        self._map = where

    def find(self, quote: str) -> list[Match]:
        """Every place the normalised ``quote`` occurs in the normalised text (no overlap)."""
        needle = normalise(quote)
        if not needle:
            return []
        out: list[Match] = []
        at = self.norm.find(needle)
        while at >= 0:
            end = at + len(needle) - 1
            out.append(Match(self._map[at], self._map[end] + 1))
            at = self.norm.find(needle, at + len(needle))
        return out

    def original(self, match: Match) -> str:
        """The bill's own characters at ``match``, white space collapsed for display."""
        return " ".join(self.text[match.start : match.end].split())
