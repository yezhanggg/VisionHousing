"""The Ask assistant's settings and words, read from ``assumptions/ask/``.

Plain-language summary
----------------------
Every limit (rounds, tokens, result size, rate limit, daily cap), the model id, the model
service's address and every sentence the assistant is given live in two files:
``assumptions/ask/settings.yaml`` and ``assumptions/ask/prompt.yaml``. This module reads them
into one :class:`AskSettings` object. Nothing here is a number about housing.

The model id can be switched without editing a file: the ``VISIONHOUSING_ASK_MODEL``
environment variable, when set, replaces the id in ``settings.yaml``. The key is not a
setting: it is read from the environment at call time only (:mod:`visionhousing.ask.client`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

from visionhousing.ledger.loader import ROOT

__all__ = ["ASK_DIR", "MODEL_ENV", "AskSettings", "SettingsError", "load_settings"]

ASK_DIR = ROOT / "assumptions" / "ask"
"""Where the assistant's settings, prompt and tool descriptions live."""

MODEL_ENV = "VISIONHOUSING_ASK_MODEL"
"""Environment variable that switches the model id."""


class SettingsError(ValueError):
    """A settings file is missing a value or has one of the wrong kind."""


@dataclass(frozen=True)
class AskSettings:
    """Everything the assistant needs to know, read from ``assumptions/ask/``.

    Attributes are grouped as in ``settings.yaml``; ``system``, ``context_words``,
    ``final_round`` and ``messages`` come from ``prompt.yaml``.
    """

    model: str
    url: str
    api_version: str
    timeout_seconds: float
    retries: int
    retry_wait_seconds: float
    max_rounds: int
    max_output_tokens: int
    max_result_chars: int
    max_question_chars: int
    max_answer_chars: int
    max_past_turns: int
    asks_per_window: int
    window_seconds: float
    daily_model_requests: int
    max_concurrent_asks: int
    busy_retry_seconds: int
    routes: tuple[str, ...]
    system: str
    context_words: dict[str, str]
    final_round: str
    messages: dict[str, str]
    folder: Path = field(default=ASK_DIR)

    def message(self, key: str, **fill: Any) -> str:
        """One plain message from ``prompt.yaml`` ``messages``, with ``{name}`` filled."""
        text = self.messages[key]
        return text.format(**fill) if fill else text

    def with_changes(self, **changes: Any) -> AskSettings:
        """A copy with some values changed (tests use this to lower a limit)."""
        return replace(self, **changes)


def _read(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise SettingsError(f"missing settings file: {path.name}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SettingsError(f"{path.name} must hold a mapping")
    return data


def _get(data: dict[str, Any], dotted: str, kind: type | tuple[type, ...]) -> Any:
    node: Any = data
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            raise SettingsError(f"missing setting: {dotted}")
        node = node[part]
    if isinstance(node, bool) or not isinstance(node, kind):
        raise SettingsError(f"setting {dotted} has the wrong kind")
    return node


def _positive(data: dict[str, Any], dotted: str) -> int:
    value = _get(data, dotted, int)
    if value < 1:
        raise SettingsError(f"setting {dotted} must be at least 1")
    return value


def load_settings(folder: Path | str | None = None) -> AskSettings:
    """Read ``settings.yaml`` and ``prompt.yaml`` from ``folder`` (default ``assumptions/ask``).

    Raises:
        SettingsError: A file or a value is missing or of the wrong kind.
    """
    root = Path(folder) if folder is not None else ASK_DIR
    s = _read(root / "settings.yaml")
    p = _read(root / "prompt.yaml")
    words = _get(p, "context", dict)
    messages = _get(p, "messages", dict)
    model = os.environ.get(MODEL_ENV, "").strip() or _get(s, "model.id", str)
    if not _get(s, "model.url", str).startswith("https://"):
        raise SettingsError("setting model.url must be an https:// address")
    return AskSettings(
        model=model,
        url=_get(s, "model.url", str),
        api_version=str(_get(s, "model.api_version", (str, int))),
        timeout_seconds=float(_get(s, "model.timeout_seconds", (int, float))),
        retries=_get(s, "model.retries", int),
        retry_wait_seconds=float(_get(s, "model.retry_wait_seconds", (int, float))),
        max_rounds=_positive(s, "loop.max_rounds"),
        max_output_tokens=_positive(s, "loop.max_output_tokens"),
        max_result_chars=_positive(s, "loop.max_result_chars"),
        max_question_chars=_positive(s, "request.max_question_chars"),
        max_answer_chars=_positive(s, "request.max_answer_chars"),
        max_past_turns=_positive(s, "request.max_past_turns"),
        asks_per_window=_positive(s, "limits.asks_per_window"),
        window_seconds=float(_positive(s, "limits.window_seconds")),
        daily_model_requests=_positive(s, "limits.daily_model_requests"),
        max_concurrent_asks=_positive(s, "limits.max_concurrent_asks"),
        busy_retry_seconds=_positive(s, "limits.busy_retry_seconds"),
        routes=tuple(str(r) for r in _get(s, "request.routes", list)),
        system=_get(p, "system", str).strip(),
        context_words={str(k): str(v) for k, v in words.items()},
        final_round=_get(p, "final_round", str),
        messages={str(k): str(v) for k, v in messages.items()},
        folder=root,
    )
