"""Score a bill: read a bill's text from an official legislature site, politely.

Plain-language summary
----------------------
:func:`official_source` decides whether an address may be read at all: it must be an
``https://`` address on one of the hosts listed in ``bill_score.yaml`` ``sources``, under one
of that host's listed paths, with no user name, password or unusual port, and the source
must say ``fetch: true``. Everything else is refused (no mirror, no other site). The robots
file and terms of every listed host were read in a separate step before the first fetch;
the verdicts are written next to each host in ``bill_score.yaml``.

:class:`BillFetcher` reads one page:

- at least ``gap_seconds`` (one second or more; 2.5 for a host that asks for a crawl delay)
  between two requests to the same host, for the whole server;
- a generic user agent with no personal details (the project's own,
  :data:`visionhousing.data.http.USER_AGENT`);
- the operating system's certificates (:func:`visionhousing.data.http.ssl_context`);
- no redirect is followed (a moved page is an error), at most ``max_page_bytes`` read, only
  HTML or plain text accepted;
- the text (:func:`visionhousing.ask.bill.text.html_to_text`) is kept in memory under its
  SHA-256 fingerprint, at most ``fetch_cache_entries`` pages, so a second request for the
  same page asks nothing of the site, and the browser can send the fingerprint instead of a
  long text. Nothing is written to disk.

This is a reader's request for one public document, not a data download, so it does not go
through the data fetcher's source registry; it follows the same rules (official sites only,
robots checked first, at most one request a second, generic user agent).
"""

from __future__ import annotations

import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from visionhousing.ask.bill.settings import BillSettings, Source
from visionhousing.ask.bill.text import html_to_text, text_sha256

__all__ = ["BillFetcher", "BillPage", "FetchRefused", "official_source"]


class FetchRefused(ValueError):  # noqa: N818 - a refusal, named as the reply says it
    """The page may not be read, or could not be. ``code`` is a short word for the reply."""

    def __init__(self, code: str, why: str = ""):
        super().__init__(why or code)
        self.code = code
        self.why = why


@dataclass(frozen=True)
class BillPage:
    """One fetched page: where from, its title, its plain text and fingerprint."""

    url: str
    state: str
    source: str
    title: str
    text: str
    sha256: str
    fetched_at: str

    def public(self, *, with_text: bool = True) -> dict[str, Any]:
        """The page as the web page sees it."""
        out = {
            "url": self.url,
            "state": self.state,
            "source": self.source,
            "title": self.title,
            "chars": len(self.text),
            "text_id": self.sha256,
            "fetched_at": self.fetched_at,
        }
        if with_text:
            out["text"] = self.text
        return out


def official_source(url: Any, settings: BillSettings) -> Source:
    """The official source an address belongs to; :class:`FetchRefused` if none may be read."""
    if not isinstance(url, str) or len(url) > 400 or any(c.isspace() for c in url):
        raise FetchRefused("not_official")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.username or parts.password:
        raise FetchRefused("not_official")
    if parts.port not in (None, 443):
        raise FetchRefused("not_official")
    host = (parts.hostname or "").lower()
    source = next((s for s in settings.sources if s.host == host), None)
    if source is None:
        raise FetchRefused("not_official")
    if not source.fetch:
        raise FetchRefused("no_fetch")
    path = urllib.parse.unquote(parts.path)
    if ".." in path.split("/") or not any(parts.path.startswith(p) for p in source.paths):
        raise FetchRefused("not_official")
    return source


def _title(raw: bytes) -> str:
    found = re.search(rb"(?is)<title[^>]*>(.*?)</title>", raw[:65536])
    if not found:
        return ""
    words = html_to_text(found.group(1).decode("utf-8", "replace"))
    return " ".join(words.split())[:160]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A moved page is an error: the fetcher never follows a redirect to another address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """No new request: the 3xx goes on to the error handler."""
        return None


def _default_opener() -> Any:
    from visionhousing.data.http import ssl_context

    return urllib.request.build_opener(
        _NoRedirect(), urllib.request.HTTPSHandler(context=ssl_context())
    )


class BillFetcher:
    """Reads official bill pages: polite gaps per host, an in-memory cache, no redirects.

    Args:
        settings: Sources and limits.
        opener: Anything with ``open(request, timeout=...)``; tests pass a fake, so no test
            reaches the network.
        clock: Monotonic clock; sleep: the wait function (tests pass fakes).
    """

    def __init__(
        self,
        settings: BillSettings,
        *,
        opener: Any = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings
        self._opener = opener
        self._clock = clock
        self._sleep = sleep
        self._last: dict[str, float] = {}
        self._host_lock = threading.Lock()
        self._cache: OrderedDict[str, BillPage] = OrderedDict()
        self._by_url: dict[str, str] = {}
        self._cache_lock = threading.Lock()
        self.requests = 0

    # ---------------------------------------------------------------- cache

    def remember(self, page: BillPage) -> None:
        """Keep a page (oldest dropped past the limit)."""
        with self._cache_lock:
            self._cache[page.sha256] = page
            self._cache.move_to_end(page.sha256)
            self._by_url[page.url] = page.sha256
            while len(self._cache) > self.settings.limit("fetch_cache_entries"):
                _, gone = self._cache.popitem(last=False)
                self._by_url.pop(gone.url, None)

    def cached(self, text_id: Any) -> BillPage | None:
        """A kept page by its fingerprint, or ``None``."""
        if not isinstance(text_id, str) or not re.fullmatch(r"[0-9a-f]{64}", text_id):
            return None
        with self._cache_lock:
            return self._cache.get(text_id)

    def _cached_url(self, url: str) -> BillPage | None:
        with self._cache_lock:
            sha = self._by_url.get(url)
            return self._cache.get(sha) if sha else None

    # ---------------------------------------------------------------- network

    def _wait_turn(self, source: Source) -> None:
        """Hold the host until ``gap_seconds`` have passed since its last request."""
        with self._host_lock:
            last = self._last.get(source.host)
            if last is not None:
                wait = source.gap_seconds - (self._clock() - last)
                if wait > 0:
                    self._sleep(wait)
            self._last[source.host] = self._clock()

    def fetch(self, url: str) -> BillPage:
        """Read one official page (or return the kept copy).

        Raises:
            FetchRefused: ``not_official`` / ``no_fetch`` (address not allowed), ``failed``
                (status, timeout, a redirect, too large, not HTML or text, no text).
        """
        source = official_source(url, self.settings)
        kept = self._cached_url(url)
        if kept is not None:
            return kept
        from visionhousing.data.http import USER_AGENT

        self._wait_turn(source)
        self.requests += 1
        request = urllib.request.Request(  # noqa: S310 - https on a listed host, checked above
            url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain"}
        )
        limit = self.settings.limit("max_page_bytes")
        opener = self._opener or _default_opener()
        try:
            with opener.open(request, timeout=self.settings.limit("fetch_timeout_seconds")) as resp:
                ctype = str(resp.headers.get("Content-Type") or "")
                raw = resp.read(limit + 1)
        except urllib.error.HTTPError as exc:
            raise FetchRefused("failed", f"the site answered {int(exc.code)}") from None
        except TimeoutError:
            raise FetchRefused("failed", "the site did not answer in time") from None
        except (urllib.error.URLError, OSError) as exc:
            reason = type(getattr(exc, "reason", exc)).__name__
            raise FetchRefused("failed", f"could not reach the site ({reason})") from None
        if len(raw) > limit:
            raise FetchRefused("failed", "the page is too large")
        kind = ctype.split(";")[0].strip().lower()
        if kind not in ("text/html", "text/plain", "application/xhtml+xml", ""):
            raise FetchRefused("failed", "the page is not HTML or text")
        text = html_to_text(raw, ctype) if kind != "text/plain" else raw.decode("utf-8", "replace")
        if not text.strip():
            raise FetchRefused("failed", "the page holds no text")
        page = BillPage(
            url=url,
            state=source.state,
            source=source.name,
            title=_title(raw) if kind != "text/plain" else "",
            text=text,
            sha256=text_sha256(text),
            fetched_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        self.remember(page)
        return page
