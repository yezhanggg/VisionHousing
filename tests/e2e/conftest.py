"""Shared set-up for the browser tests.

The right panel has two forms: Preview (a narrow column of summary cards, the default a
reader sees) and Expanded (the full detail: tabs, cards, tables). Most browser tests check the
full detail, so every browser context opens with the panel Expanded (the same choice a reader
makes with the "Expand" button, kept for the browser tab in sessionStorage). A test module
that checks the default Preview sets ``PREVIEW_PANEL = True`` at its top
(tests/e2e/test_panels_layout.py, tests/e2e/test_load_shift.py).

The left panel's "Map" section is folded by default (under the scenario's own controls). Most
browser tests switch map layers, so every browser context also opens with that section open
(the reader's own choice, kept for the browser tab). A module that checks the folded default
sets ``MAP_FOLDED = True`` (tests/e2e/test_panels_layout.py, tests/e2e/test_load_shift.py).

The Methods & GitHub page shows each part as a short card with its full detail behind a closed
"Details" fold. Most browser tests read that detail, so every context also opens with "Open all
details" on (the reader's own choice, kept for the browser tab). A module that checks the folded
default sets ``METHOD_FOLDED = True`` (tests/e2e/test_panels_layout.py).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Browser

WIDE_KEY = "visionhousing.panel.wide"
MAP_OPEN_KEY = "visionhousing.map.open"
METHOD_OPEN_KEY = "visionhousing.method.details"


@pytest.fixture(autouse=True)
def _full_detail_panel(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    keys = []
    if not getattr(request.module, "PREVIEW_PANEL", False):
        keys.append(WIDE_KEY)
    if not getattr(request.module, "MAP_FOLDED", False):
        keys.append(MAP_OPEN_KEY)
    if not getattr(request.module, "METHOD_FOLDED", False):
        keys.append(METHOD_OPEN_KEY)
    if not keys:
        return
    plain = Browser.new_context
    script = " ".join(f"sessionStorage.setItem('{k}', '1');" for k in keys)

    def new_context(self, *args, **kwargs):
        context = plain(self, *args, **kwargs)
        context.add_init_script(f"try {{ {script} }} catch (e) {{}}")
        return context

    monkeypatch.setattr(Browser, "new_context", new_context)
