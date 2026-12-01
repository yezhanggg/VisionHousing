"""The model service: one small interface and a standard-library client for it.

Plain-language summary
----------------------
The loop (:mod:`visionhousing.ask.loop`) talks to a model through one method,
:meth:`ModelClient.create`: it hands over the system text, the tool list, the messages so
far, which tools may be used and the most tokens the model may write, and gets back a
:class:`ModelReply` (text blocks and tool calls, why the model stopped, token counts).

:class:`AnthropicClient` is the real client. It posts JSON to Anthropic's Messages address
with Python's own ``urllib`` and the project's certificate context
(:func:`visionhousing.data.http.ssl_context`, the operating system's trust store). It adds no
dependency: the vendor's Python kit is not used because it pulls in packages under licences
the project does not accept. It is not a data download, so it does not go through the data
fetcher, its source registry or its host rules.

Keys and privacy:

- The key is read from the ``ANTHROPIC_API_KEY`` environment variable at the moment of each
  call, never stored on the object, never logged, never put in an error or a reply.
- Errors say only what kind of failure it was (status code, the service's error type, a
  timeout). Every error text passes through :func:`redact` first.
- One retry on "too many requests", "overloaded" or a server error, after a short wait. The
  retry is a second model request, so it is counted in the daily cap like any other
  (``before_retry``).
- Only an ``https://`` address is used, checked before the key is read, and a redirect is
  never followed: a 301/302/303/307/308 answer becomes a plain error. (The standard opener
  would follow it and send the key header along, also to another host or to plain http.)

:class:`visionhousing.ask.fake.FakeModel` implements the same interface for tests.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from visionhousing.ask.settings import AskSettings

__all__ = [
    "KEY_ENV",
    "RETRY_STATUSES",
    "USAGE_KEYS",
    "AnthropicClient",
    "ModelClient",
    "ModelError",
    "ModelReply",
    "build_request",
    "has_key",
    "parse_reply",
    "redact",
]

KEY_ENV = "ANTHROPIC_API_KEY"
"""The environment variable that holds the model key (never read from a file here)."""

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504, 529})
"""Service answers worth one more try: too many requests, server errors, overloaded."""

USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)
"""Token counts kept from each reply (the last two show whether prompt caching worked)."""

_HIDDEN = "[hidden]"


def has_key() -> bool:
    """Whether the server's environment holds a non-empty model key (the key is not returned)."""
    return bool(os.environ.get(KEY_ENV, "").strip())


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    """Remove the key (and any other given secret) and key-like strings from ``text``."""
    out = str(text)
    for secret in [*secrets, os.environ.get(KEY_ENV, "")]:
        secret = (secret or "").strip()
        if len(secret) >= 8:
            out = out.replace(secret, _HIDDEN)
    out = re.sub(r"\bsk-[A-Za-z0-9_\-]{8,}", _HIDDEN, out)
    return re.sub(r"(?i)(x-api-key|authorization)\s*[:=]\s*\S+", r"\1: " + _HIDDEN, out)


class ModelError(RuntimeError):
    """The model service failed. ``kind`` is a short code; the message never holds the key."""

    def __init__(self, kind: str, message: str, status: int | None = None):
        super().__init__(redact(message))
        self.kind = kind
        self.status = status


@dataclass(frozen=True)
class ModelReply:
    """One model reply.

    Attributes:
        content: Blocks in order: ``{"type": "text", "text": ...}`` or
            ``{"type": "tool_use", "id": ..., "name": ..., "input": {...}}``.
        stop_reason: Why the model stopped (``end_turn``, ``tool_use``, ``max_tokens``, ...).
        model: The model id the service answered with.
        usage: Token counts (:data:`USAGE_KEYS`), zero when the service gave none.
    """

    content: list[dict[str, Any]]
    stop_reason: str
    model: str
    usage: dict[str, int] = field(default_factory=dict)

    @property
    def text(self) -> str:
        """The text blocks joined (tool calls left out)."""
        return "\n\n".join(
            b["text"] for b in self.content if b.get("type") == "text" and b.get("text")
        ).strip()

    @property
    def tool_calls(self) -> list[dict[str, Any]]:
        """The tool-call blocks, in order."""
        return [b for b in self.content if b.get("type") == "tool_use"]


class ModelClient(Protocol):
    """What the loop needs from a model: one request in, one reply out."""

    def create(
        self,
        *,
        system: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        messages: list[dict[str, Any]],
        tool_choice: dict[str, Any] | None,
        max_tokens: int,
    ) -> ModelReply:
        """Send one request and return the reply (raise :class:`ModelError` on failure)."""
        ...


def build_request(
    model: str,
    *,
    system: list[dict[str, Any]],
    tools: Sequence[dict[str, Any]],
    messages: list[dict[str, Any]],
    tool_choice: dict[str, Any] | None,
    max_tokens: int,
) -> dict[str, Any]:
    """The JSON body of one Messages request (tools and tool choice left out when no tools)."""
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": int(max_tokens),
        "system": system,
        "messages": messages,
    }
    if tools:
        body["tools"] = list(tools)
        if tool_choice is not None:
            body["tool_choice"] = tool_choice
    return body


def parse_reply(data: Any) -> ModelReply:
    """Turn the service's JSON reply into a :class:`ModelReply` (unknown block kinds dropped)."""
    if not isinstance(data, dict) or not isinstance(data.get("content"), list):
        raise ModelError("bad_reply", "the model service sent a reply without content")
    content: list[dict[str, Any]] = []
    for block in data["content"]:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            content.append({"type": "text", "text": str(block.get("text") or "")})
        elif block.get("type") == "tool_use":
            args = block.get("input")
            content.append(
                {
                    "type": "tool_use",
                    "id": str(block.get("id") or ""),
                    "name": str(block.get("name") or ""),
                    "input": args if isinstance(args, dict) else {},
                }
            )
    raw_usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    usage = {
        k: int(raw_usage.get(k) or 0)
        for k in USAGE_KEYS
        if isinstance(raw_usage.get(k) or 0, int | float)
    }
    return ModelReply(
        content=content,
        stop_reason=str(data.get("stop_reason") or "end_turn"),
        model=str(data.get("model") or ""),
        usage=usage,
    )


def _error_type(raw: bytes) -> str:
    """The service's error type word (for example ``not_found_error``), nothing else."""
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
        kind = data.get("error", {}).get("type", "")
    except (ValueError, AttributeError):
        return ""
    return kind if isinstance(kind, str) and re.fullmatch(r"[a-z_]{1,40}", kind) else ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuses every redirect: the 3xx answer goes on as an error (the key is never resent)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """No new request: the 3xx goes on to the error handler."""
        return None


def _default_opener() -> Any:
    from visionhousing.data.http import ssl_context

    return urllib.request.build_opener(
        _NoRedirect(), urllib.request.HTTPSHandler(context=ssl_context())
    )


class AnthropicClient:
    """The Messages API over ``urllib`` (no third-party package).

    Args:
        settings: The assistant's settings (model id, address, version, timeout, retries).
        opener: Anything with ``open(request, timeout=...)``; tests pass a fake, so no test
            ever reaches the network. Default: a ``urllib`` opener with the system's
            certificates.
        sleep: The wait function used before a retry (tests pass a no-op).
        before_retry: Called before the retry is sent (the server passes the daily cap's
            ``take``, so a retry counts as one more model request; it may raise
            :class:`~visionhousing.ask.limits.LimitError`, and then nothing more is sent).
    """

    def __init__(
        self,
        settings: AskSettings,
        *,
        opener: Any = None,
        sleep: Callable[[float], None] = time.sleep,
        before_retry: Callable[[], None] | None = None,
    ):
        self.settings = settings
        self._opener = opener
        self._sleep = sleep
        self._before_retry = before_retry

    @property
    def model(self) -> str:
        """The model id this client asks for."""
        return self.settings.model

    def create(
        self,
        *,
        system: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        messages: list[dict[str, Any]],
        tool_choice: dict[str, Any] | None,
        max_tokens: int,
    ) -> ModelReply:
        """Send one request; one retry on a busy or failing service.

        Raises:
            ModelError: Not an https address, no key, a refused request or a redirect, a
                timeout, or a reply that is not JSON.
            LimitError: The daily cap is used up before the retry (from ``before_retry``).
        """
        if urllib.parse.urlsplit(self.settings.url).scheme != "https":
            raise ModelError("config", "the model address must start with https://")
        key = os.environ.get(KEY_ENV, "").strip()
        if not key:
            raise ModelError("no_key", "no model key in the server's environment")
        body = build_request(
            self.settings.model,
            system=system,
            tools=tools,
            messages=messages,
            tool_choice=tool_choice,
            max_tokens=max_tokens,
        )
        data = json.dumps(body).encode("utf-8")
        opener = self._opener or _default_opener()
        attempts = 1 + max(0, self.settings.retries)
        for attempt in range(attempts):
            last = attempt == attempts - 1
            request = urllib.request.Request(  # noqa: S310 - https address checked by settings
                self.settings.url,
                data=data,
                method="POST",
                headers={
                    "content-type": "application/json",
                    "anthropic-version": self.settings.api_version,
                    "x-api-key": key,
                },
            )
            try:
                with opener.open(request, timeout=self.settings.timeout_seconds) as resp:
                    raw = resp.read()
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                try:
                    kind = _error_type(exc.read() or b"")
                except Exception:  # a broken error body changes nothing
                    kind = ""
                if status in RETRY_STATUSES and not last:
                    self._sleep(self.settings.retry_wait_seconds)
                    if self._before_retry is not None:
                        self._before_retry()
                    continue
                words = f"the model service answered {status}" + (f" ({kind})" if kind else "")
                raise ModelError("http", words, status) from None
            except TimeoutError:
                raise ModelError("timeout", "the model service did not answer in time") from None
            except (urllib.error.URLError, OSError) as exc:
                reason = type(getattr(exc, "reason", exc)).__name__
                raise ModelError(
                    "network", f"could not reach the model service ({reason})"
                ) from None
            try:
                return parse_reply(json.loads(raw.decode("utf-8")))
            except ValueError:
                raise ModelError(
                    "bad_reply", "the model service sent a reply that is not JSON"
                ) from None
        raise ModelError("http", "the model service did not answer")  # pragma: no cover
