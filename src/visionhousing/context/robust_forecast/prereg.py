"""Fingerprint a registration file, so a rule changed after registration is noticed.

Plain-language summary
----------------------
A study that fixes its rules in advance writes them in one file and records
that file's fingerprint (a SHA-256 of its content) with the date, before any
model is fitted. :func:`fingerprint` reads the file as data and hashes a
canonical form of it (keys sorted, fixed separators), so a change of comment or
spacing does not count but any changed value does. :func:`check` refuses to go
on when the file no longer matches the recorded fingerprint.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

__all__ = ["RegistrationChangedError", "canonical", "check", "fingerprint"]


class RegistrationChangedError(RuntimeError):
    """The registration file no longer matches its recorded fingerprint."""


def canonical(data: Any) -> bytes:
    """Return the canonical bytes of ``data``: JSON with sorted keys and no spaces."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str).encode()


def fingerprint(path: Path | str) -> str:
    """SHA-256 of the canonical form of the YAML (or JSON) file at ``path``."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return hashlib.sha256(canonical(data)).hexdigest()


def check(path: Path | str, recorded: str) -> str:
    """Return the fingerprint, or raise :class:`RegistrationChangedError` if it differs."""
    now = fingerprint(path)
    if now != recorded:
        raise RegistrationChangedError(
            f"registration changed: recorded {recorded[:12]}, now {now[:12]}"
        )
    return now
