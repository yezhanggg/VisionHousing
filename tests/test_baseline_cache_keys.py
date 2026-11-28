"""The baseline's in-process caches follow the context's calibration fingerprint.

A running server keeps place info, the place breakdown and county notes in
memory. Their keys carry ``ctx.calibration_hash``, so an edit to an assumption
file that can change a number (for example ``assumptions/backtest.yaml``) is
never answered from an older entry.
"""

from __future__ import annotations

import dataclasses

from visionhousing.baseline import contest, places
from visionhousing.engine.context import PACK_FOLDER_KEY, load_context


def _twin(ctx, fingerprint: str):
    other = dataclasses.replace(ctx, calibration_hash=fingerprint)
    if PACK_FOLDER_KEY in ctx.derived:
        other.derived[PACK_FOLDER_KEY] = ctx.derived[PACK_FOLDER_KEY]
    return other


def test_place_info_cache_is_keyed_on_the_calibration_hash():
    ctx = load_context("TL")
    contest.place_info_for_context(ctx)
    keys = set(contest._INFO)
    contest.place_info_for_context(_twin(ctx, "edited-backtest"))
    new = set(contest._INFO) - keys
    assert len(new) == 1
    assert "edited-backtest" in next(iter(new))
    assert any(ctx.calibration_hash in k for k in keys)


def test_place_breakdown_cache_is_keyed_on_the_calibration_hash():
    ctx = load_context("TL")
    places.place_backtest_for_context(ctx, "last_3_mean")
    keys = set(places._CACHE)
    places.place_backtest_for_context(_twin(ctx, "edited-backtest"), "last_3_mean")
    new = set(places._CACHE) - keys
    assert len(new) == 1
    assert "edited-backtest" in next(iter(new))
