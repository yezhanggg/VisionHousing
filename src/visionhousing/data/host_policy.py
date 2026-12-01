"""Network manners: hosts the build does not read, and the pause between requests.

Plain-language summary
----------------------
Every download goes through :mod:`visionhousing.data.http`. This module reads
``assumptions/host_policy.yaml`` and answers two questions:

- :func:`gap_seconds`: how long to wait at least between two requests to the same
  host (one second by default; a host's own crawl delay where it asks for more).
- :func:`refusal`: whether a host's robots file disallows what the build would
  read for a state. Then the build requests nothing from it and leaves that input
  out with a note. The first four states' packs were built while two such hosts
  were read under an exception recorded in the disclosures; the file keeps that
  exception for those states only, so their packs rebuild the same way.

:func:`refused_error` makes the error a fetcher raises in that case: a
:class:`~visionhousing.data.http.FetchError` with status
:data:`~visionhousing.data.http.HOST_REFUSED` (451), which the steps whose input is
context only (construction wages, flood maps) treat as "left out".
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

__all__ = ["POLICY_PATH", "gap_seconds", "load_policy", "refusal", "refused_error"]

POLICY_PATH = Path(__file__).resolve().parents[3] / "assumptions" / "host_policy.yaml"


@lru_cache(maxsize=4)
def _load(path: str) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def load_policy(path: Path | str | None = None) -> dict[str, Any]:
    """``assumptions/host_policy.yaml`` (empty when the file is missing)."""
    return _load(str(path or POLICY_PATH))


def gap_seconds(host: str, policy: dict[str, Any] | None = None) -> float:
    """Least time between two requests to ``host``, in seconds."""
    pol = load_policy() if policy is None else policy
    own = (pol.get("hosts") or {}).get(str(host).lower()) or {}
    return float(own.get("gap_seconds", pol.get("min_gap_seconds", 0.0)) or 0.0)


def refusal(host: str, state: str, policy: dict[str, Any] | None = None) -> str:
    """Why ``host`` is not read for ``state`` ("" when it may be read)."""
    pol = load_policy() if policy is None else policy
    for row in pol.get("refused") or []:
        if str(row.get("host", "")).lower() != str(host).lower():
            continue
        if str(state).upper() in {str(s).upper() for s in row.get("exception_states") or ()}:
            return ""
        return f"not read: {row['host']} refuses scripts ({row.get('robots', 'robots file')})"
    return ""


def refused_error(host: str, state: str, policy: dict[str, Any] | None = None) -> Any:
    """The :class:`FetchError` (status 451) to raise for a refused host, or ``None``."""
    from visionhousing.data.http import HOST_REFUSED, FetchError

    why = refusal(host, state, policy)
    return FetchError(why, status=HOST_REFUSED) if why else None
