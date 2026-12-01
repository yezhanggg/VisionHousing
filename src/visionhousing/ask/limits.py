"""The Ask assistant's two limits: asks per client address, and model requests per day.

Plain-language summary
----------------------
Two counters protect the model key from overuse:

- :class:`RateLimiter`: at most ``asks_per_window`` asks from one client address in any
  ``window_seconds`` (defaults 20 in 10 minutes). It is a sliding window: the server keeps the
  times of recent asks per address and forgets those older than the window.
- :class:`DailyCap`: at most ``daily_model_requests`` model requests a day for the whole
  server (default 500). Each round of an ask is one request, and so is the client's one
  retry of a failed request. The day turns at midnight, server time.

A third limit, the number of asks running at once (``max_concurrent_asks``), is a plain
semaphore kept by the web address (:mod:`visionhousing.ask.routes`); over it the reply is a
429 ``busy``.

Both live in memory, so a server restart resets them (the documents say so). Over a limit,
:class:`LimitError` says which one and how many seconds to wait; the web address turns it
into a 429 reply with a plain message and a ``Retry-After`` header. Neither counter keeps the
question or anything else about the ask.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta

__all__ = ["DailyCap", "LimitError", "RateLimiter"]


class LimitError(Exception):
    """Over a limit: ``code`` rate_limited, daily_cap or busy; ``retry_after`` in seconds."""

    def __init__(self, code: str, retry_after: int):
        super().__init__(code)
        self.code = code
        self.retry_after = max(1, int(retry_after))


class RateLimiter:
    """At most ``limit`` asks per client address in any ``window`` seconds.

    Args:
        limit: Asks allowed in one window.
        window: Window length in seconds.
        clock: Monotonic clock (tests pass a fake).
        max_clients: Addresses remembered at most; the oldest are dropped first.
    """

    def __init__(
        self,
        limit: int,
        window: float,
        clock: Callable[[], float] = time.monotonic,
        max_clients: int = 10_000,
    ):
        self.limit, self.window, self.clock = int(limit), float(window), clock
        self.max_clients = max_clients
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, client: str) -> None:
        """Count one ask from ``client``, or raise :class:`LimitError` without counting it."""
        now = self.clock()
        with self._lock:
            hits = self._hits.setdefault(client, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                raise LimitError("rate_limited", math.ceil(hits[0] + self.window - now))
            hits.append(now)
            if len(self._hits) > self.max_clients:
                for old in list(self._hits)[: len(self._hits) - self.max_clients]:
                    del self._hits[old]


class DailyCap:
    """At most ``limit`` model requests per calendar day (server time) for the whole server.

    Args:
        limit: Requests allowed in one day.
        now: Wall clock returning a ``datetime`` (tests pass a fake).
    """

    def __init__(self, limit: int, now: Callable[[], datetime] = datetime.now):
        self.limit, self.now = int(limit), now
        self._day = None
        self._used = 0
        self._lock = threading.Lock()

    def _roll(self, moment: datetime) -> None:
        if moment.date() != self._day:
            self._day, self._used = moment.date(), 0

    @property
    def used(self) -> int:
        """Requests counted today."""
        with self._lock:
            self._roll(self.now())
            return self._used

    def take(self) -> None:
        """Count one model request, or raise :class:`LimitError` when today's are used up."""
        moment = self.now()
        with self._lock:
            self._roll(moment)
            if self._used >= self.limit:
                midnight = datetime.combine(moment.date() + timedelta(days=1), datetime.min.time())
                if moment.tzinfo is not None:
                    midnight = midnight.replace(tzinfo=moment.tzinfo)
                raise LimitError("daily_cap", math.ceil((midnight - moment).total_seconds()))
            self._used += 1

    def remaining(self) -> int:
        """Requests left today."""
        return max(0, self.limit - self.used)
