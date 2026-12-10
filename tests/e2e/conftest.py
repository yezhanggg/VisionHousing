"""Shared set-up for the browser tests.

The Look closer views (Compare, Place) show a short view first; "Expand" at its end opens
the full detail under it in the same panel (the panel keeps its width). Most browser tests
check the full detail, so every browser context opens with it open (the same choice a reader
makes with "Expand", kept for the browser tab in sessionStorage under the key below). A test
module that checks the short view sets ``PREVIEW_PANEL = True`` at its top
(tests/e2e/test_panels_layout.py, tests/e2e/test_load_shift.py).

The left panel's "3 Map" section is always open now; ``MAP_FOLDED`` and its key are kept so
older modules still run (the key does nothing).

The Methods & GitHub page shows each part as a short card with its full detail behind a closed
"Details" fold. Most browser tests read that detail, so every context also opens with "Open all
details" on (the reader's own choice, kept for the browser tab). A module that checks the folded
default sets ``METHOD_FOLDED = True`` (tests/e2e/test_panels_layout.py).

On a wide screen the map legend starts folded into its one-line bar, so the results get the
right column's full height (ui/legend-bar.js). Most browser tests read the legend's rows, so
every context also opens with the legend open (the reader's own choice, "0" under the key
below, kept for the browser tab; a phone shows the legend open either way). A module that
checks the folded default sets ``LEGEND_FOLDED = True`` (tests/e2e/test_legend_and_phone_head.py).
"""

from __future__ import annotations

import os

import pytest
from playwright.sync_api import Browser, expect

# On GitHub's runner (CI=true) the engine, the test server and a software-WebGL Chromium share
# a few slow cores, so a screen can take longer than Playwright's default 5 s to settle. There,
# every check without its own timeout waits up to 15 s. Only the waiting changes: each check
# still has to hold, and a passing check returns as soon as it holds.
CI_EXPECT_TIMEOUT_MS = 15_000
if os.environ.get("CI", "").strip().lower() in ("1", "true", "yes"):
    expect.set_options(timeout=CI_EXPECT_TIMEOUT_MS)

WIDE_KEY = "visionhousing.panel.wide"
MAP_OPEN_KEY = "visionhousing.map.open"
METHOD_OPEN_KEY = "visionhousing.method.details"
LEGEND_KEY = "visionhousing.legend.min"


@pytest.fixture(autouse=True)
def _full_detail_panel(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    keys = []
    if not getattr(request.module, "PREVIEW_PANEL", False):
        keys.append((WIDE_KEY, "1"))
    if not getattr(request.module, "MAP_FOLDED", False):
        keys.append((MAP_OPEN_KEY, "1"))
    if not getattr(request.module, "METHOD_FOLDED", False):
        keys.append((METHOD_OPEN_KEY, "1"))
    if not getattr(request.module, "LEGEND_FOLDED", False):
        keys.append((LEGEND_KEY, "0"))
    if not keys:
        return
    plain = Browser.new_context
    script = " ".join(f"sessionStorage.setItem('{k}', '{v}');" for k, v in keys)

    def new_context(self, *args, **kwargs):
        context = plain(self, *args, **kwargs)
        context.add_init_script(f"try {{ {script} }} catch (e) {{}}")
        return context

    monkeypatch.setattr(Browser, "new_context", new_context)
