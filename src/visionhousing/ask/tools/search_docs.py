"""The ``search_docs`` tool: passages of the project's own public documents, ranked by word match.

Plain-language summary
----------------------
The assistant calls this tool for questions about the tool itself, its method, its words
("what is a likely range?") or its data. It hands the question's words to
:mod:`visionhousing.ask.docs_search`, which ranks passages of the README, the disclosures,
the data provenance file and the pages under ``docs/`` by plain word match (no model).

Each passage comes back as one fact: the label names its rank, file and heading, the value is
the passage text. Each passage is also a source the assistant may cite, with the id
``path#anchor`` (for example ``docs/methods/missing_middle.md#the-funnel``; rows of one table
share their section's link, so they share one source). If the passages do not fit the result
size limit, whole passages are dropped from the end, text and citation together. The result
tells the assistant to quote, not extend. When no passage holds enough of the question's words,
the result is ``not_found`` with the exact words "Not found in the project documents."

No number is worked out here; passage text is copied as it is in the document (after private
details were removed).
"""

from __future__ import annotations

from typing import Any

from visionhousing.ask import docs_search
from visionhousing.ask.tools.envelope import envelope, fact, not_found, size, source
from visionhousing.ask.tools.registry import ToolContext

__all__ = ["EXECUTORS", "MAX_QUERY_CHARS", "search_docs"]

MAX_QUERY_CHARS = 300
"""Longest search text read (the rest is ignored); a question is at most 500 characters."""


def _k(raw: Any, settings: docs_search.SearchSettings) -> int:
    if isinstance(raw, bool):
        return settings.default_k
    try:
        k = int(raw)
    except (TypeError, ValueError):
        return settings.default_k
    return max(1, min(k, settings.max_k))


def search_docs(args: dict[str, Any], tc: ToolContext | None = None) -> dict[str, Any]:
    """Ranked passages for ``args["query"]`` (at most ``args["k"]``, capped by the settings)."""
    settings = docs_search.load_search_settings()
    query = args.get("query")
    if not isinstance(query, str) or not query.strip():
        return not_found(settings.say_exactly, notes=[settings.no_query])
    query = query.strip()[:MAX_QUERY_CHARS]
    hits = docs_search.get_index(settings=settings).search(query, _k(args.get("k"), settings))
    if not hits:
        return not_found(settings.say_exactly)
    limit = tc.settings.max_result_chars if tc is not None else None
    while True:
        result = _result(hits, settings)
        # Drop whole passages (text and citation together) from the end until the result fits,
        # so the assistant is never offered a source whose text it did not get.
        if limit is None or len(hits) == 1 or size(result) <= limit:
            return result
        hits = hits[:-1]


def _result(hits: list[docs_search.Hit], settings: docs_search.SearchSettings) -> dict[str, Any]:
    facts = []
    sources = []
    for hit in hits:
        p = hit.passage
        facts.append(fact(f"Passage {hit.rank}: {p.path}, {p.heading}", value=p.text))
        if all(s["id"] != p.source_id for s in sources):  # rows of one table share a link
            sources.append(source(p.source_id, p.heading))
    return envelope(
        "ok",
        facts=facts,
        sources=sources,
        notes=[settings.ranked_note],
        how_to_answer=settings.how_to_answer,
    )


EXECUTORS = {"search_docs": search_docs}
