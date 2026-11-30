"""Pre-registration check: the county model runs on real data only if its fixed rules are unchanged.

Plain-language summary
----------------------
A rule chosen after seeing the answer proves little. So every rule of the
county model's test sits in one block, ``scoring``, of
``assumptions/context/county_model.yaml``, and the block's fingerprint was
written down in ``assumptions/context/county_model_prereg.yaml`` (and in the
team's decision log, with the time) before any fit on the real national
permit panel.

The fingerprint is the SHA-256 of the block written as canonical JSON (keys
sorted, no spaces), the same method as the baseline studies' pre-registration
(:mod:`visionhousing.validation.preregistration`, reused here). Comments and
layout do not count; any changed value does.

:func:`check` recomputes it and returns the provenance record that goes into
every result. :func:`require` raises :class:`PreregistrationMismatchError` when the
block has changed, so ``score`` and ``fit`` stop before reading the data.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from visionhousing.validation.preregistration import fingerprint

from .settings import PREREG_PATH, SETTINGS_PATH, load_settings

__all__ = ["BLOCK", "PreregistrationMismatchError", "check", "load_record", "require"]

BLOCK = "county_model_scoring"
"""The block's name in ``county_model_prereg.yaml``."""


class PreregistrationMismatchError(RuntimeError):
    """The ``scoring`` block differs from its recorded fingerprint, so nothing is fitted."""


def load_record(path: Path | str | None = None) -> dict[str, Any]:
    """Read ``assumptions/context/county_model_prereg.yaml``."""
    p = Path(path) if path is not None else PREREG_PATH
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def check(
    settings: Mapping[str, Any] | None = None, record: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Compare the ``scoring`` block with its recorded fingerprint.

    Returns:
        ``{"block", "file", "sha256", "expected", "recorded_on", "outcomes_seen",
        "verified"}``; ``verified`` is False on a mismatch or a missing record.
    """
    data = settings if settings is not None else load_settings(SETTINGS_PATH)
    rec = record if record is not None else load_record()
    entry = (rec.get("blocks") or {}).get(BLOCK) or {}
    got = fingerprint(data.get(entry.get("key", "scoring")))
    want = str(entry.get("sha256") or "")
    return {
        "block": BLOCK,
        "file": str(entry.get("file") or "assumptions/context/county_model.yaml"),
        "sha256": got,
        "expected": want,
        "recorded_on": str(entry.get("recorded_on") or ""),
        "outcomes_seen": str(entry.get("outcomes_seen") or ""),
        "verified": bool(want) and got == want,
    }


def require(
    settings: Mapping[str, Any] | None = None, record: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Like :func:`check`, but raise :class:`PreregistrationMismatchError` unless it matches."""
    res = check(settings, record)
    if not res["verified"]:
        want = res["expected"][:12] or "(none recorded)"
        raise PreregistrationMismatchError(
            f"county model: the scoring block of {res['file']} has changed since its "
            f"fingerprint was recorded on {res['recorded_on'] or '(never)'} "
            f"(expected {want}..., got {res['sha256'][:12]}...). Refusing to fit or test. "
            "A deliberate change needs a new entry in assumptions/context/county_model_prereg.yaml "
            "with its date and reason."
        )
    return res
