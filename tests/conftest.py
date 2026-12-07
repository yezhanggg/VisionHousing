"""Shared test settings.

The comparisons disk cache (``api.comparison_cache``) is switched off for every
test, so no test writes into ``data/cache``; the cache's own tests turn it on
in a temporary folder.

The real download log ``data/manifest.json`` must leave a test session
unchanged: its checksum is taken before the first test and compared after the
last. A test that downloads must pass ``manifest=None`` or a temporary path.
There is no check when the file is absent (a clean checkout) or when the
session ran a ``realdata`` test (those may download real files and log them).

CI splits a run into shards with ``VH_CI_SHARD=i/n`` (``tests/ci_shard.py``); unset, every
collected test runs.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from tests import ci_shard

REAL_MANIFEST = Path(__file__).resolve().parents[1] / "data" / "manifest.json"


def _checksum(path: Path) -> str | None:
    """SHA-256 of a file, or ``None`` when it does not exist."""
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    """After the -m selection: keep only this CI shard's tests when VH_CI_SHARD is set."""
    ci_shard.apply(config, items)


@pytest.fixture(autouse=True)
def _no_comparisons_disk_cache(monkeypatch):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", "none")


@pytest.fixture(autouse=True, scope="session")
def _real_manifest_unchanged(request):
    """Fail the session if any test wrote into the real ``data/manifest.json``."""
    before = _checksum(REAL_MANIFEST)
    yield
    if before is None:
        return
    if any(item.get_closest_marker("realdata") for item in request.session.items):
        return
    after = _checksum(REAL_MANIFEST)
    if after != before:
        pytest.fail(
            "a test wrote into the real data/manifest.json "
            f"(checksum {before[:12]} before, {(after or 'missing')[:12]} after); "
            "pass manifest=None or a temporary path",
            pytrace=False,
        )
