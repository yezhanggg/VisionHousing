"""End-to-end: the built front end in a real browser (Chromium through Playwright).

It builds web/ with Vite into a temporary folder (``npm run build``), serves that build with
the real FastAPI app on Testland in a background thread, opens every route on a desktop and a
phone viewport, and checks that:
- there are no console errors, page errors or requests to other hosts (so the Content
  Security Policy and the bundled MapLibre worker work together);
- there is no top bar: the back button and the four screen tabs sit at the top of the left
  column, and "Map shows" is the bar at the top centre of the one map, which stays mounted when
  the mode changes; Method & data is not a tab (it is on the home page) but its old route still
  opens; the scenario's one "Share and export" menu (Share link, Open
  slides and the four exports) sits in the right panel's header on every mode, and is
  reachable by keyboard;
- the floating zones (both panels, chat box, legend, camera row) never overlap, at 1440 x 900,
  at 1280 x 720 and on a phone; the county search is in the left panel, not over the map; a
  panel folds into a small box and back, the right panel expands and collapses, and a picked
  county sits at the middle of the map's free area;
- the bare address shows the intro page, and its button opens the tool; the back button goes
  back to it, and "Why and limits" links to its Method & data section;
- the slides move with the arrow keys and print one slide per page;
- the Share and export menu (menu button: arrows, Home/End, Esc returns focus, Tab leaves), the
  glossary popover and Share link work by keyboard, and on a phone the menu's targets are 44 px;
- the scenario codec keeps good input, maps old reform ids and drops bad input (run in Node);
- every screen shows the engine's numbers: each value on State, Reform, Compare, Method and
  the slides equals the text the API sends for the same scenario (consistency);
- the county table equals the map reply, and a county opened on the Answer shades its tracts
  (under its Expand);
- a custom assumption is marked "Yours" and changes the run;
- a keyboard-only path works from the State screen to an explained number on Compare;
- no screen scrolls sideways on a phone;
- a county opened on the Answer (and an old Place link, which opens it there) loads a
  Testland county profile from the API; the left panel has no tract pick, and an old link to
  a tract opens that tract's county;
- the static build (``npm run build:static``) reads exported Testland files with no server,
  on every screen, and its numbers equal the exported files;
- the Results panel's tabs work by keyboard, the top counties list the server's ranking and a
  row lights the county on the map, its Brief tab shows the live slide cards and a card opens
  the Slides view at that slide;
- the place profile's charts (pie, bars, stack, ranks) draw from the API's chart schema, with
  a table twin (checked with a fixture profile answered by the test);
- the optional basemap falls back to the plain map, with no page error, when its host fails;
- the Reform screen leads with the decision view (five steps, the frequency sentence, the years,
  the binding constraint), the paired readouts and the fee cost row, and "What would narrow the
  range" under the drivers, each equal to the API reply; the legend switches the shading to
  evidence coverage, with the county table as its twin; Method shows the baseline rule contest;
- Tab moves through the zones in reading order (modes, left panel, map, map controls, right
  panel, legend, chat) and back; the map steps through counties by key and names them; 3D and
  the funnel's stages and Play work by keyboard alone (the map has no year slider);
- at 390 x 844, 360 x 740, 1280 x 720 and 1366 x 768 no widget overlaps another, nothing scrolls
  sideways, every phone target is at least 44 px and every mode name shows whole; the phone
  sheet follows a drag.
The builds start with the basemap off (``VITE_BASEMAP=off``), so no test needs the internet.

Screenshots go to a git-ignored local folder so the layout can be reviewed.
Node and the web packages must be installed first (``make setup``).
"""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn
from colour_picker import expect_colour, pick_colour
from playwright.sync_api import Browser, Page, expect, sync_playwright

from visionhousing.api import create_app
from visionhousing.export_static import SharedPool, export_static, unpack

# The one line the static site shows for anything it cannot run (web/js/lib/api.js LOCAL_LINE).
LOCAL_LINE = "Runs in the local app only (make app); not on this public site."

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
# Screenshots go to the folder VH_SHOTS names; with none set, to a throwaway temp folder.
SHOTS_SET = bool(os.environ.get("VH_SHOTS"))
SHOTS = Path(os.environ.get("VH_SHOTS") or Path(tempfile.gettempdir()) / "vh-shots")
SCENARIO = "v=1&s=TL&r=adu,fees"
PACKAGE = ["adu", "missing_middle", "tod", "parking", "fees"]
ROUTES = {
    "state": "#/state",
    "reform": "#/reform/adu",
    "compare": "#/compare",
    "method": "#/method",
    "slides": "#/slides",
}
# The results' tabs at the top of the Results panel (ui/controls.js RESULT_TABS), in order:
# the reforms on, by name (two short names joined while they fit), then Why. Compare is not a
# tab: it opens from the header's "Compare with other reforms" (no tab is in view there).
TABS = ["ADUs + Fees", "Why"]
SCREEN_ROW = {"state": "answer", "reform": "why"}
BUTTONS = ["Share and export"]
MENU_ITEMS = [
    "Share link",
    "Open slides",
    "Full record (HTML)",
    "Slides (PDF)",
    "Table (CSV)",
    "Hearing brief (PDF)",
]
DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}
# Software WebGL so MapLibre can draw in a headless browser and in CI.
GL_ARGS = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]


def npm() -> str:
    found = shutil.which("npm")
    assert found, "npm not found: install Node 22.12+ and run make setup"
    assert (WEB / "node_modules" / "vite").is_dir(), "web packages missing: run make setup"
    return found


def vite_build(script: str, out: Path, env: dict[str, str] | None = None) -> Path:
    """Build web/ with an npm script into ``out`` (never touches web/dist).

    Static builds leave the hosted assistant (``/api/ask``) out unless ``env`` turns it on:
    the plain file server here has no such function.
    """
    subprocess.run(  # noqa: S603 (fixed command, no shell)
        [npm(), "run", script, "--", "--outDir", str(out), "--emptyOutDir", "--logLevel", "warn"],
        cwd=WEB,
        check=True,
        timeout=300,
        # The basemap (a third-party tile host) starts off, so the tests stay offline.
        env={
            **os.environ,
            "VITE_DATA_MODE": "static" if script.endswith("static") else "",
            "VITE_BASEMAP": "off",
            "VISIONHOUSING_HOSTED_ASK": "off",
            **(env or {}),
        },
    )
    assert (out / "index.html").is_file()
    return out


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def base_url(tmp_path_factory) -> Iterator[str]:
    """The live build, served by the FastAPI app (engine on Testland) on a free port."""
    dist = vite_build("build", tmp_path_factory.mktemp("dist"))
    app = create_app(web_dir=dist, packs_dir=tmp_path_factory.mktemp("packs"))
    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", server_header=False)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "the test server did not start"
    yield f"http://127.0.0.1:{port}/"
    server.should_exit = True
    thread.join(timeout=10)


class QuietHandler(SimpleHTTPRequestHandler):
    """Static file handler with explicit module MIME types and no request log."""

    extensions_map = {  # noqa: RUF012 (class attribute read by the base class)
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".css": "text/css",
        ".json": "application/json",
    }

    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="module")
def static_url(tmp_path_factory) -> Iterator[str]:
    """The static build plus an exported Testland, served as plain files (no engine)."""
    dist = vite_build("build:static", tmp_path_factory.mktemp("dist-static"))
    # The build copies whatever web/public/data holds (a real state export can be
    # 25 MB+); clear it so Testland is measured against the size limit on its own.
    shutil.rmtree(dist / "data", ignore_errors=True)
    # The Methods page's "How sure" card reads the site-wide how-sure.json (not one state's
    # export; every build carries it from web/public/data), so it goes back in.
    (dist / "data").mkdir()
    if (WEB / "public" / "data" / "how-sure.json").is_file():
        shutil.copy2(WEB / "public" / "data" / "how-sure.json", dist / "data" / "how-sure.json")
    # As the command line exports: tract pages keep their static sections only.
    export_static(
        "TL", dist / "data", packs_dir=tmp_path_factory.mktemp("packs"), draws=100,
        tract_sections="static",
    )  # fmt: skip
    handler = functools.partial(QuietHandler, directory=str(dist))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=GL_ARGS)
        yield browser
        browser.close()


BUSY_LINE = "the server responded with a status of 503"


class Watch:
    """Collects console errors, page errors and off-site requests for one page.

    A full run queue answers ``503 busy`` and the screens ask again (``retrying`` in
    web/js/lib/api.js). Chromium still logs "Failed to load resource: ... 503" for the first
    answer, so that one line is dropped when the same address later answered without an
    error; a 503 the screen never got past stays a problem.
    """

    def __init__(self, page: Page, base: str):
        self._problems: list[str] = []
        self._busy: list[tuple[str, str]] = []  # (address, console line) of 503 lines
        self._ok: set[str] = set()  # addresses that later answered without an error
        page.on("console", self._console)
        page.on("response", lambda r: r.status < 400 and self._ok.add(r.url))
        page.on("pageerror", lambda e: self._problems.append(f"page error: {e}"))
        page.on(
            "request",
            lambda r: (
                not r.url.startswith((base, "data:", "blob:"))
                and self._problems.append(f"off-site request: {r.url}")
            ),
        )
        page.on("requestfailed", lambda r: self._problems.append(f"failed: {r.url}"))
        # Requests in flight, for `quiet` (a request leaves when it finishes or fails).
        self._flying: set = set()
        page.on("request", lambda r: self._flying.add(r))
        page.on("requestfinished", lambda r: self._flying.discard(r))
        page.on("requestfailed", lambda r: self._flying.discard(r))
        self._page = page

    def _console(self, m) -> None:
        if m.type != "error":
            return
        line = f"console: {m.text}"
        if BUSY_LINE in m.text and m.location.get("url"):
            self._busy.append((m.location["url"], line))
        else:
            self._problems.append(line)

    @property
    def problems(self) -> list[str]:
        """Every problem so far (a busy answer the screen asked past is not one)."""
        return self._problems + [line for url, line in self._busy if url not in self._ok]

    def quiet(self, still_ms: int = 1000, timeout_ms: int = 120000) -> None:
        """Wait until no request has been in flight for ``still_ms`` (before a reload).

        A reload cuts off what is still loading, and that would be listed as failed. A wait
        for "networkidle" is not enough: it returns at once once the page has been idle a
        first time, even when a later request (the deferred district check, the ranking, the
        tiny maps) has started since.
        """
        page = self._page
        waited = 0
        still = 0
        while still < still_ms:
            if waited >= timeout_ms:
                raise AssertionError(f"still loading: {sorted(r.url for r in self._flying)}")
            page.wait_for_timeout(100)
            waited += 100
            still = still + 100 if not self._flying else 0


API_BUSY_RETRIES = 8
API_BUSY_WAIT_MAX = 15.0


def api(base: str, path: str, body: dict | None = None) -> dict:
    """Ask the same server the page uses, so both see the same (cached) run.

    Like the screens (``retrying`` in web/js/lib/api.js), a full run queue (``503 busy``,
    left by runs that earlier pages of the module started) is asked again after the
    server's ``Retry-After`` wait, a few times; any other error, or a queue that stays
    full, still fails the test.
    """
    data = None if body is None else json.dumps(body).encode()
    for attempt in range(API_BUSY_RETRIES + 1):
        req = urllib.request.Request(  # noqa: S310 (a local test server)
            f"{base}api/v1/{path}",
            data=data,
            headers={"content-type": "application/json", "accept": "application/json"},
            method="POST" if body is not None else "GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as reply:  # noqa: S310
                return json.loads(reply.read())
        except urllib.error.HTTPError as err:
            if err.code != 503 or attempt == API_BUSY_RETRIES:
                raise
            try:
                code = json.loads(err.read()).get("error")
            except (ValueError, AttributeError):
                code = None
            if code != "busy":
                raise
            wait = float(err.headers.get("Retry-After") or 2)
            time.sleep(min(max(wait, 1.0), API_BUSY_WAIT_MAX))
    raise AssertionError("unreachable")


def run_of(base: str, reforms: list[str], **extra) -> dict:
    """POST /run the way the screens ask for it (seed 0, default draws, with explanation)."""
    body = {"state": "TL", "reforms": reforms, "overrides": {}, "seed": 0, "explain": True}
    return api(base, "run", {**body, "drivers": False, **extra})


def static_file(base: str, path: str) -> dict:
    """An exported file as the screens read it (packed files unpacked, as api.js does)."""
    with urllib.request.urlopen(f"{base}data/{path}", timeout=30) as reply:  # noqa: S310
        value = json.loads(reply.read())
    if isinstance(value, dict) and value.get("$shared"):
        st = path.split("/")[0]
        with urllib.request.urlopen(f"{base}data/{st}/pool.json", timeout=30) as reply:  # noqa: S310
            return unpack(value, SharedPool(json.loads(reply.read())))
    return unpack(value)


def open_variants(page) -> None:
    """Open the Reform screen's closed Variants section ("never the headline").

    The Alternatives sheet, the "How much reform?" dial and Budget and target now sit there.
    """
    fold = page.get_by_test_id("variants")
    expect(fold).to_be_attached(timeout=120000)
    if fold.get_attribute("open") is None:
        fold.locator("summary").first.click()
    expect(fold).to_have_attribute("open", "")


def wait_results(page: Page) -> None:
    """Wait until the screen shows engine numbers (no loading line left).

    Up to two minutes: on GitHub's runner the slowest card (the lever card's variant runs)
    can take longer than 30 s. The State screen's results draw their numbers as plain text
    under the headline card (``pv-lead``); the other screens draw number buttons.
    """
    expect(page.locator(".num-btn, [data-zone=right] [data-testid=pv-lead]").first).to_be_visible(
        timeout=120000
    )
    expect(page.locator(".status-line[role=status]")).to_have_count(0, timeout=120000)


def open_expand(page: Page) -> None:
    """Press the right panel's "Expand" (ui/preview.js `LookMore`) unless it is open already.

    Why and Compare are short by default; the steps, the evidence, the full decision view and
    Compare's detail show in place under Expand, one level (no fold inside it).
    """
    btn = page.locator('[data-zone="right"]').get_by_test_id("look-expand")
    expect(btn).to_be_visible(timeout=120000)
    if btn.get_attribute("aria-expanded") != "true":
        btn.click()
    expect(btn).to_have_attribute("aria-expanded", "true")


def lead_details(page: Page):
    """Open the State headline card's "Details" (closed by default) and return its panel.

    The card shows its label, number, range, bar and key rows only; Details holds the rest (the
    unit line and grade chip with a reform on, how it was got, then the checks: the back-test,
    one reform's plausibility strip and the folded baseline card with its tags).
    """
    lead = page.locator('[data-zone="right"]').get_by_test_id("pv-lead")
    toggle = lead.get_by_test_id("xp-toggle").first
    expect(toggle).to_contain_text("Details", timeout=60000)
    if toggle.get_attribute("aria-expanded") != "true":
        toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    return lead.locator(".xp-panel").first


def county_detail(page: Page) -> None:
    """The open county's detail: shown at once under its facts, with no Expand to press."""
    section = page.get_by_test_id("county-answer")
    expect(section.get_by_test_id("county-detail")).to_be_visible(timeout=120000)
    expect(section.get_by_test_id("look-expand")).to_have_count(0)


def wait_screen(page: Page, route: str) -> None:
    """Wait until a route has drawn what it loads from the engine."""
    if route == "slides":
        # Narrower than 600 px the slides open as a page; wider, as slides.
        narrow = (page.viewport_size or {}).get("width", 1440) < 600
        first = ".slides-text-item" if narrow else ".slide-frame"
        expect(page.locator(first).first).to_be_attached(timeout=30000)
        expect(page.get_by_role("button", name="Read as page")).to_have_attribute(
            "aria-pressed", "true" if narrow else "false"
        )
        expect(page.locator(".slide-frame" if narrow else ".slides-text-item")).to_have_count(0)
    elif route == "method":
        expect(page.locator("#report-card tbody tr").first).to_be_visible(timeout=30000)
        expect(page.locator(".status-line[role=status]")).to_have_count(0, timeout=30000)
    elif "place" in route or "c=" in route:
        # An old Place link opens the Answer with the county open: its headline and facts are
        # drawn (the key figures wait under its Expand).
        expect(page.get_by_test_id("county-answer").locator(".county-answer-body")).to_be_visible(
            timeout=30000
        )
    else:
        wait_results(page)


def open_route(
    browser: Browser,
    base: str,
    route: str,
    viewport: dict,
    query: str = SCENARIO,
    *,
    before: Callable[[Page], None] | None = None,
    **ctx,
):
    """Open a route on a new page; ``before(page)`` runs first (a reply the test answers)."""
    context = browser.new_context(viewport=viewport, **ctx)
    page = context.new_page()
    watch = Watch(page, base)
    if before is not None:
        before(page)
    page.goto(f"{base}{ROUTES.get(route, route)}?{query}")
    expect(page.locator(".site-bar")).to_be_visible()
    if route not in ("slides", "method"):
        # The results panel; its row of tabs only while a reform is on.
        expect(page.locator('[data-zone="right"]')).to_be_attached()
        if re.search(r"(?:^|&)r=", query):
            expect(page.locator(".result-tabs")).to_be_attached()
    expect(page.locator("main#main")).to_be_visible()
    if route == "state":
        # The canvas comes with the map library's own chunk: on a busy runner (a test before
        # this one may leave the server running its runs) that can take longer than 15 s, as
        # the map's own load below can (30 s).
        expect(page.locator(".map-canvas canvas")).to_have_count(1, timeout=30000)
        expect(page.locator(".map-area")).not_to_have_attribute(
            "data-map-status", "loading", timeout=30000
        )
    return context, page, watch


# The colours of "Colour by" (a list box) and the map modes that are switches, in 3 Map.
COLOUR_VALUES = {
    "Homes added": "homes",
    "What the law changes": "law",
    "Evidence coverage": "coverage",
}
SWITCH_LAYERS = {
    "Districts": "layer-districts",
}


def map_layer(page: Page, name: str) -> None:
    """Pick what the map shows in the left panel's "3 Map".

    A colour in "Colour by" (a list box), or the Districts switch.
    """
    section = page.locator(".map-section")
    if name in SWITCH_LAYERS:
        section.get_by_test_id(SWITCH_LAYERS[name]).check()
    else:
        pick_colour(section, COLOUR_VALUES[name])


def open_controls(page: Page) -> None:
    """Open the controls on a phone, where they fold into the sheet's "Change" line.

    A no-op on a wide screen, where the left panel is always open.
    """
    change = page.get_by_test_id("phone-change")
    if change.count() and change.get_attribute("aria-expanded") != "true":
        change.click()
        expect(change).to_have_attribute("aria-expanded", "true")


def camera(page: Page):
    """The camera row under the legend (zoom, fit, 2D / 3D, north)."""
    return page.locator(".camera-stack")


def shoot(page: Page, name: str) -> None:
    """A screenshot when VH_SHOTS names a folder (none by default)."""
    if not SHOTS_SET:
        return
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(250)
    page.screenshot(path=str(SHOTS / f"{name}.png"))


def no_sideways_scroll(page: Page, width: int) -> None:
    scroll = page.evaluate("document.documentElement.scrollWidth")
    assert scroll <= width, f"horizontal scroll: {scroll}px"


ZONES_JS = """() => [...document.querySelectorAll('.hud [data-zone]')]
  .filter((el) => el.offsetParent && getComputedStyle(el).visibility !== 'hidden')
  // A zone inside another zone (the "Map" section inside the left panel) is part of it.
  .filter((el) => !el.parentElement.closest('[data-zone]'))
  .map((el) => { const r = el.getBoundingClientRect();
    return { zone: el.dataset.zone, l: r.left, t: r.top, r: r.right, b: r.bottom }; })"""


SETTLE_JS = """(ms) => Promise.race([
  Promise.all(document.getAnimations()
    .filter((a) => a.playState === "running"
      && a.effect?.getComputedTiming().iterations !== Infinity)
    .map((a) => a.finished.catch(() => null))),
  new Promise((done) => setTimeout(done, ms)),
])"""


def settle(page: Page, ms: int = 3000) -> None:
    """Wait for running finite animations to end, but never longer than ``ms``.

    A paused or idle animation never finishes, so only running ones are awaited, and a timer
    caps the wait (an unbounded wait once hung a whole test run).
    """
    page.evaluate(SETTLE_JS, ms)


def no_overlaps(page: Page, skip: tuple[str, ...] = ()) -> list[str]:
    """Every floating zone is inside the window and clear of every other zone."""
    page.wait_for_timeout(600)  # let the panels' entrance settle
    # A loaded machine can run the entrance slower than that: also wait for the finite
    # animations still running (endless ones, such as a spinner, are skipped), at most 3 s.
    settle(page)
    zones = [z for z in page.evaluate(ZONES_JS) if z["zone"] not in skip]
    size = page.viewport_size
    seen = [z["zone"] for z in zones]
    for z in zones:
        assert z["l"] >= -1 and z["t"] >= -1, z
        assert z["r"] <= size["width"] + 1 and z["b"] <= size["height"] + 1, z
    for i, a in enumerate(zones):
        for b in zones[i + 1 :]:
            apart = (
                a["r"] <= b["l"] + 1
                or b["r"] <= a["l"] + 1
                or a["b"] <= b["t"] + 1
                or b["b"] <= a["t"] + 1
            )
            assert apart, f"{a['zone']} overlaps {b['zone']}: {a} {b}"
    return seen


@pytest.mark.parametrize("route", list(ROUTES))
def test_route_loads_cleanly_on_desktop(browser, base_url, route):
    context, page, watch = open_route(browser, base_url, route, DESKTOP)
    # The site's top menu bar is on every page; the screens are the Results panel's tabs (the
    # slides view covers the tool).
    expect(page.locator(".site-bar")).to_be_visible()
    if route not in ("slides", "method"):
        tabs = page.get_by_role("navigation", name="Results views").locator(".result-tab")
        expect(tabs).to_have_text(TABS)
    if route != "method":
        where = ".dock-right .scenario-actions" if route != "slides" else ".scenario-actions"
        actions = page.locator(where).first
        for label in BUTTONS:
            expect(actions.get_by_role("button", name=label)).to_be_visible()
    if route in SCREEN_ROW:
        expect(page.locator('.result-tab[aria-current="page"]')).to_have_attribute(
            "data-tab", SCREEN_ROW[route]
        )
    if route == "compare":
        expect(page.locator('.result-tab[aria-current="page"]')).to_have_count(0)
        expect(page.get_by_test_id("compare-button")).to_have_class(re.compile(r"\bis-on\b"))
    if route == "method":
        # Methods & GitHub is a plain page: no map, no panels; the bar marks it.
        expect(page.get_by_test_id("method-page")).to_be_visible()
        expect(page.locator(".hud, .map-canvas")).to_have_count(0)
        expect(page.locator('.site-link[aria-current="page"]')).to_have_attribute(
            "data-page", "method"
        )
    wait_screen(page, route)
    if route not in ("slides", "method"):
        # Testland has county outlines, so the map draws them and shows no message.
        expect(page.locator(".map-area")).to_have_attribute("data-map-status", "ready")
        zones = no_overlaps(page)
        assert {"left", "right", "chat", "legend", "camera"} <= set(zones)
        # The county search is a control: it is in the left panel (Place has its own there),
        # and nothing floats over the map but the key, the camera row and the notes.
        expect(page.locator(".hud-tools input, .hud-controls")).to_have_count(0)
        # The "Map" section is inside the left panel; the panels start under the bar.
        left = page.locator('[data-zone="left"]').bounding_box()
        layers = page.locator('[data-zone="layers"]').bounding_box()
        assert (
            left["x"] <= layers["x"]
            and layers["x"] + layers["width"] <= left["x"] + left["width"] + 1
        )
        # The panels start in the bar's row (its top edge), and where a panel reaches under the
        # bar (the wide Expanded panel), no word of its header is under the bar.
        bar = page.locator(".site-pill").bounding_box()
        right = page.locator('[data-zone="right"]').bounding_box()
        assert abs(left["y"] - bar["y"]) <= 1 and abs(right["y"] - bar["y"]) <= 1, (
            bar,
            left,
            right,
        )
        for w in page.locator(
            ".hud [data-zone] > .dock-head :is(.dock-icon, .dock-title, .dock-sub, .btn)"
        ).all():
            b = w.bounding_box()
            if not b:
                continue
            apart = (
                b["x"] + b["width"] <= bar["x"]
                or bar["x"] + bar["width"] <= b["x"]
                or b["y"] >= bar["y"] + bar["height"]
            )
            assert apart, (b, bar)
    shoot(page, f"desktop-{route}")
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("route", [*ROUTES, "#/place/99001"])
def test_route_loads_cleanly_on_phone(browser, base_url, route):
    context, page, watch = open_route(
        browser, base_url, route, PHONE, is_mobile=True, has_touch=True, device_scale_factor=2
    )
    expect(page.locator(".site-bar")).to_be_visible()
    if route not in ("slides", "method"):
        expect(page.get_by_role("button", name="Open the controls and results")).to_be_visible()
    wait_screen(page, route)
    page.wait_for_timeout(300)
    no_sideways_scroll(page, PHONE["width"])
    if route not in ("slides", "method"):
        # The panels scroll inside the bottom sheet; the zones over the map stay clear.
        assert {"chat", "legend", "camera"} <= set(no_overlaps(page, skip=("left", "right")))
    shoot(page, f"phone-{route.strip('#/').replace('/', '-')}")
    if route == "state":
        # The right panel's table button pulls the sheet up with the table in it.
        page.get_by_role("button", name="All counties (table)").click()
        expect(page.get_by_role("button", name="Back to the map")).to_be_visible()
        expect(page.locator(".county-table tbody tr")).to_have_count(4)
        # While the sheet is up, the chat box and the legend step aside.
        expect(page.locator(".chat")).to_be_hidden()
        no_sideways_scroll(page, PHONE["width"])
        shoot(page, "phone-state-sheet-open")
        page.get_by_role("button", name="Back to the map").click()
        # The Share and export menu sits in the Results panel at the top of the sheet.
        actions = page.locator(".dock-right .scenario-actions")
        for label in BUTTONS:
            expect(actions.get_by_role("button", name=label)).to_be_visible()
        nav = page.get_by_role("navigation", name="Results views")
        expect(nav.locator(".result-tab")).to_have_text(TABS)
    assert watch.problems == []
    context.close()


def test_top_bar_is_keyboard_reachable_in_order(browser, base_url):
    context, page, watch = open_route(browser, base_url, "compare", DESKTOP)
    wait_results(page)
    page.locator("body").focus()
    page.evaluate("document.activeElement.blur()")
    seen = []
    name = (
        "(document.activeElement.getAttribute('aria-label')"
        " || document.activeElement.innerText).trim()"
    )
    # Skip link, the top menu bar's links (the page in view is not a link), then the left
    # panel (1 State, 2 Reforms, 3 Map), then the right panel: "Compare with other reforms",
    # its Share and export button, then its row of tabs, one Tab stop (on Compare no tab is
    # in view, so the first one; a tablist: the arrows move along).
    for _ in range(140):
        page.keyboard.press("Tab")
        seen.append(page.evaluate(name))
    bar = ["Home", "Methods & GitHub"]
    order = [s for s in seen if s in bar]
    assert order[: len(bar)] == bar, seen
    later = [s for s in seen if s in BUTTONS]
    assert later[: len(BUTTONS)] == BUTTONS, seen
    assert "Compare with other reforms" in seen, seen
    assert seen.index("Compare with other reforms") < seen.index(BUTTONS[-1]), seen
    tabs = [s for s in seen[seen.index(BUTTONS[-1]) :] if s in TABS]
    assert tabs and set(tabs) == {TABS[0]}, seen
    # Right / Left (round the ends), Home and End move along the row; only Enter opens.
    row = page.locator(".result-tabs")
    row.get_by_role("tab", name=TABS[0], exact=True).focus()
    walked = []
    for _ in range(len(TABS)):
        page.keyboard.press("ArrowRight")
        walked.append(page.evaluate(name))
    assert walked == ["Why", TABS[0]], walked
    page.keyboard.press("End")
    assert page.evaluate(name) == TABS[-1]
    page.keyboard.press("Home")
    assert page.evaluate(name) == TABS[0]
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    # A focused tab shows a visible focus ring.
    page.locator(".result-tabs").get_by_role("tab", name="Why", exact=True).focus()
    ring = page.evaluate(
        "(() => { const s = getComputedStyle(document.activeElement);"
        " return s.outlineStyle !== 'none' || s.boxShadow !== 'none'; })()"
    )
    assert ring
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"#/reform/adu\?v=1&s=TL&r=adu,fees$"))
    wait_results(page)
    assert watch.problems == []
    context.close()


def test_keyboard_only_path(browser, base_url):
    """Switch a reform on, open a county, move to Compare and explain a number: keys only."""
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL")
    wait_results(page)

    def tab_to(test: str, limit: int = 60) -> None:
        for _ in range(limit):
            page.keyboard.press("Tab")
            if page.evaluate(f"(() => {{ const el = document.activeElement; return {test}; }})()"):
                return
        raise AssertionError(f"Tab never reached {test}")

    tab_to("el.matches('.switch') && el.innerText.startsWith('Accessory dwelling units')")
    page.keyboard.press("Space")
    expect(page).to_have_url(re.compile(r"r=adu$"))
    expect(page.locator("[data-testid=pv-lead] .lead-number")).to_be_visible(timeout=30000)
    tab_to("el.innerText.trim() === 'All counties (table)'", 200)
    page.keyboard.press("Enter")
    # The table opens in the right panel and takes the focus.
    tab_to("el.matches('.county-table .link-btn')")
    page.keyboard.press("Enter")
    # The county opens on the Answer (the tab stays on Answer), its name takes the focus.
    expect(page.get_by_test_id("county-answer")).to_be_visible()
    expect(page.locator("#county-title")).to_be_focused()
    expect(page.get_by_test_id("place-result-value")).to_be_visible(timeout=30000)
    # Back up from the county section to the row of result tabs: one Tab stop, on the tab in
    # view (the reform's); Right moves to Why.
    for _ in range(80):
        page.keyboard.press("Shift+Tab")
        if page.evaluate("document.activeElement.matches('.result-tab')"):
            break
    expect(page.locator(".result-tab[data-tab=answer]")).to_be_focused()
    page.keyboard.press("ArrowRight")
    expect(page.locator(".result-tab[data-tab=why]")).to_be_focused()
    # Compare is the header's "Compare with other reforms": its menu's boxes, then Compare.
    for _ in range(10):
        page.keyboard.press("Shift+Tab")
        if page.evaluate("document.activeElement.matches('[data-testid=compare-button]')"):
            break
    expect(page.get_by_test_id("compare-button")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("compare-all")).to_be_focused()
    page.keyboard.press("Space")
    expect(page.get_by_test_id("compare-all")).to_be_checked()
    tab_to("el.matches('[data-testid=compare-go]')", 12)
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    wait_results(page)
    expect(page.locator(".bar-row .num-btn").first).to_be_visible(timeout=30000)
    tab_to("el.matches('.num-btn')", 200)
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Formula")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    shoot(page, "desktop-keyboard-path")
    assert watch.problems == []
    context.close()


def test_state_numbers_equal_the_api(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    run = run_of(base_url, ["adu", "fees"])
    e = run["explanation"]
    nums = {x["key"]: x["shown"] for x in e["headline"]["numbers"]}
    lead = page.get_by_test_id("pv-lead")
    expect(lead.locator(".lead-number")).to_have_text(
        f"{nums['added']['p10']} to {nums['added']['p90']}"
    )
    expect(lead.get_by_test_id("headline-middle")).to_have_text(f"middle {nums['added']['p50']}")
    expect(lead.get_by_test_id("pv-facts")).to_contain_text(nums["pct_change"]["p50"])
    # Each reform's verdict word, as a short bullet.
    why = page.get_by_test_id("pv-why")
    for v in e["verdicts"].values():
        expect(why).to_contain_text(v["word"])
    # The county table is the map's twin: the same rows and the same text.
    page.get_by_role("button", name="All counties (table)").click()
    query = "r=adu,fees&s=TL"
    reply = api(base_url, f"states/TL/map?{query}")
    rows = page.locator(".county-table tbody tr")
    expect(rows).to_have_count(len(reply["counties"]))
    for c in reply["counties"]:
        row = page.locator(f'.county-table tr[data-fips="{c["fips"]}"]')
        b, a = c["baseline"]["shown"], c["added"]["shown"]
        cells = row.locator(".num-btn")
        expect(cells).to_have_text(
            [
                f"{b['p10']} to {b['p90']}",
                f"{a['p10']} to {a['p90']}",
                c["change"]["shown"]["p50"],
            ]
        )
    # No per-1,000 column: the table follows the map's two units.
    expect(page.locator(".county-table thead")).not_to_contain_text("Per 1,000")
    # Sorting by the change puts the largest first (a number column sorts high to low first).
    page.get_by_role("button", name=re.compile("^Change, middle")).click()
    top = max(reply["counties"], key=lambda c: c["change"]["p50"])
    expect(rows.first).to_have_attribute("data-fips", top["fips"])
    shoot(page, "desktop-state-table")
    assert watch.problems == []
    context.close()


def test_county_on_the_answer_shades_tracts(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    page.get_by_role("button", name="All counties (table)").click()
    page.locator(".county-table .link-btn").first.click()
    panel = page.get_by_test_id("county-answer")
    expect(panel).to_be_visible()
    fips = panel.get_attribute("data-geoid")
    expect(page).to_have_url(re.compile(rf"#/state\?.*&c={fips}$"))
    # The tracts are part of the county's full profile, shown at once.
    county_detail(page)
    county = api(base_url, f"states/TL/counties/{fips}?s=TL&r=adu,fees")
    tracts = county["tract_results"]["reforms"]["adu"]["tracts"]
    expect(panel.locator(".tract-map path")).to_have_count(len(county["tracts"]), timeout=30000)
    expect(panel.locator(".tract-key .key-label")).to_have_text(
        ["None", *county["tract_results"]["labels"]]
    )
    # The tract table is in view: most homes first, the first ten rows of a long list, then
    # "Show all N tracts"; each row its middle (the figure colour) over its likely range.
    table = panel.get_by_test_id("tract-table")
    rows = table.locator("tbody tr")
    more = table.get_by_test_id("tract-show-all")
    if len(tracts) > 12:
        expect(rows).to_have_count(10)
        expect(more).to_have_text(f"Show all {len(tracts)} tracts")
        more.click()
    else:
        expect(more).to_have_count(0)
    expect(rows).to_have_count(len(tracts))
    best = max(tracts, key=lambda t: t["p50"])
    expect(rows.first.locator("th")).to_have_text(best["geoid"])
    expect(rows.first.locator(".fig")).to_have_text(best["shown"]["p50"])
    expect(rows.first.locator(".num-btn")).to_have_text(
        f"{best['shown']['p10']} to {best['shown']['p90']}"
    )
    shoot(page, "desktop-county-panel")
    # The way back to the state's results is first in the section and names the state.
    back = panel.get_by_test_id("county-back")
    expect(back).to_have_text(re.compile(r"^Back to Testland"))
    back.click()
    expect(panel).to_have_count(0)
    expect(page).not_to_have_url(re.compile(r"[?&]c="))
    assert watch.problems == []
    context.close()


def test_reform_screen_equals_the_api(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP)
    wait_results(page)
    e = run_of(base_url, ["adu"], drivers=True)["explanation"]
    steps = e["funnels"]["adu"]["steps"]
    head = {x["key"]: x["shown"] for x in e["headline"]["numbers"]}
    # The short view: the likely range once (the headline), its middle as a number button.
    expect(page.locator("#headline .lead-number")).to_have_text(
        f"{head['added']['p10']} to {head['added']['p90']}"
    )
    expect(page.locator("#headline .num-btn")).to_have_text([head["added"]["p50"]])
    # Expand (open for this module): the steps and the numbers list with their sources.
    open_expand(page)
    expect(page.locator(".funnel-step .funnel-value .num-btn")).to_have_text(
        [f"{s['shown']['p10']} to {s['shown']['p90']}" for s in steps]
    )
    nums = page.locator(".reform-numbers .num-btn")
    expect(nums).to_have_text(
        [f"{head[k]['p10']} to {head[k]['p90']}" for k in ("added", "pct_change")]
    )
    drivers = e["drivers"]["adu"]["items"]
    # Each driver's sentence is its bar's name (no second line repeats it under the bar).
    expect(page.locator(".tornado-row")).to_have_count(len(drivers), timeout=60000)
    expect(page.locator(".tornado-row .funnel-help")).to_have_count(0)
    labels = page.locator(".tornado-row .tornado-bar").evaluate_all(
        "els => els.map((e) => e.getAttribute('aria-label'))"
    )
    assert labels == [d["text"]["text"] for d in drivers], labels
    limits = [t["text"] for t in e["limits"]["reforms"]["adu"]["items"]]
    for text in limits:
        expect(page.locator("#limits")).to_contain_text(text)
    detail = api(base_url, "reforms/adu")
    expect(page.locator("#assumptions tbody tr")).to_have_count(len(detail["parameters"]))
    evidence = api(base_url, "evidence?reform=adu")["entries"]
    cards = [
        x for x in evidence if "evidence_card" in x["used_for"] or x["entry_type"] == "outcome"
    ]
    page.locator(".why-jump").get_by_role("link", name="Evidence", exact=True).click()
    expect(page.locator(".ev-card")).to_have_count(len(cards))
    # The explain panel of a funnel step shows the engine's formula (the Steps part).
    page.locator(".why-jump").get_by_role("link", name="Steps", exact=True).click()
    page.locator(".funnel-step .explain-btn").first.click()
    num = e["numbers"][steps[0]["ref"]]
    expect(page.get_by_role("dialog")).to_contain_text(num["formula"][:60])
    page.keyboard.press("Escape")
    shoot(page, "desktop-reform")
    assert watch.problems == []
    context.close()


def test_custom_assumption_is_marked_and_changes_the_run(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    pid = "adu.takeup_feasible_annual"
    # The assumptions are controls: they sit in the left panel's closed Advanced fold, the
    # run's top drivers first and every assumption one fold away ("All assumptions").
    advanced = page.locator('[data-zone="left"]').get_by_test_id("ctl-advanced")
    expect(advanced).not_to_have_attribute("open", "")
    advanced.locator(":scope > summary").click()
    page.locator('[data-zone="left"]').get_by_test_id("assumptions-all").locator(
        ":scope > summary"
    ).click()
    rows = page.locator('[data-zone="left"] #assumptions tbody tr')
    row = rows.filter(has=page.locator(f"code:text-is('{pid}')"))
    row.get_by_role("button", name="High", exact=True).click()
    expect(page).to_have_url(re.compile(rf"a={re.escape(pid)}~h"))
    expect(row.locator(".tag-yours")).to_have_text("Yours")
    body = {"state": "TL", "reforms": ["adu"], "overrides": {pid: "h"}, "seed": 0}
    e = api(base_url, "run", {**body, "explain": True, "drivers": False})["explanation"]
    head = {x["key"]: x["shown"] for x in e["headline"]["numbers"]}
    expect(page.locator("#headline .lead-number")).to_have_text(
        f"{head['added']['p10']} to {head['added']['p90']}", timeout=30000
    )
    row.locator("input").fill("0.02")
    row.get_by_role("button", name="Set custom").click()
    expect(page).to_have_url(re.compile(rf"a={re.escape(pid)}~0.02"))
    body["overrides"] = {pid: 0.02}
    e = api(base_url, "run", {**body, "explain": True, "drivers": False})["explanation"]
    head = {x["key"]: x["shown"] for x in e["headline"]["numbers"]}
    expect(page.locator("#headline .lead-number")).to_have_text(
        f"{head['added']['p10']} to {head['added']['p90']}", timeout=30000
    )
    expect(row.locator(".tag-yours")).to_have_text("Yours")
    page.get_by_role("button", name=re.compile(r"^Reset all")).click()
    expect(page).to_have_url(re.compile(r"#/reform/adu\?v=1&s=TL&r=adu$"))
    assert watch.problems == []
    context.close()


def test_compare_screen_equals_the_api(browser, base_url):
    context, page, watch = open_route(browser, base_url, "compare", DESKTOP)
    wait_results(page)
    run = run_of(base_url, PACKAGE)
    e = run["explanation"]
    bills = {k: run_of(base_url, [k])["explanation"] for k in ("pa_hb2186", "pa_sb1346")}

    def middle(rec: dict) -> str:
        # A reform measured and found to add none reads "0 (measured)", never a bare zero.
        zero = (rec["p10"], rec["p50"], rec["p90"]) == (0, 0, 0)
        return "0 (measured)" if zero else rec["shown"]["p50"]

    expected = [middle(e["numbers"][f"reform_results.{k}.added"]) for k in PACKAGE]
    expected += [middle(bills[k]["numbers"][f"reform_results.{k}.added"]) for k in bills]
    expect(page.locator(".bar-row .num-btn")).to_have_text(expected, timeout=30000)
    rows = page.locator("#table tbody tr")
    expect(rows).to_have_count(len(expected))
    for k in PACKAGE:
        sh = e["numbers"][f"reform_results.{k}.added"]["shown"]
        expect(page.locator(f'#table tr[data-key="{k}"] .num-btn').nth(0)).to_have_text(sh["p10"])
        expect(page.locator(f'#table tr[data-key="{k}"] .num-btn').nth(2)).to_have_text(sh["p90"])
        expect(page.locator(f'#table tr[data-key="{k}"] td').last).to_have_text(
            e["verdicts"][k]["word"]
        )
    steps = e["waterfall"]["steps"]
    expect(page.locator(".waterfall-step .num-btn")).to_have_text(
        [f"{s['shown']['p10']} to {s['shown']['p90']}" for s in steps]
    )
    assert [s["kind"] for s in steps] == ["start", "minus", "plus", "total"]
    # The table and its download sit in Compare's Expand, one level (no "More detail" fold).
    open_expand(page)
    expect(page.get_by_test_id("cmp-detail")).to_have_count(0)
    with page.expect_download() as down:
        page.get_by_role("button", name="Download CSV").click()
    path = down.value.path()
    header = Path(path).read_text(encoding="utf-8").splitlines()[0]
    assert header.startswith("scope,geography,reform,measure,p10,p50,p90")
    shoot(page, "desktop-compare")
    assert watch.problems == []
    context.close()


def test_method_screen_equals_the_api(browser, base_url):
    context, page, watch = open_route(browser, base_url, "method", DESKTOP)
    expect(page.locator("#report-card tbody tr").first).to_be_visible(timeout=30000)
    card = api(base_url, "report-card?state=TL")
    expect(page.locator("#report-card tbody tr")).to_have_count(len(card["inputs"]))
    prov = api(base_url, "provenance?state=TL")
    expect(page.locator("#provenance tbody tr")).to_have_count(len(prov["sources"]))
    val = api(base_url, "validation?state=TL")
    expect(page.locator("#validation tbody tr")).to_have_count(len(val["rows"]))
    used = next(r for r in val["contest_view"]["rules"] if r["used"])
    expect(page.locator("#validation tr.is-picked th")).to_have_text(
        f"{used['name']} (used){val['chosen_rule']}"
    )
    search = page.get_by_role("searchbox", name="Search the ledger")
    search.fill("takeup")
    led = api(base_url, "ledger?q=takeup&state=TL")
    expect(page.locator("#ledger p.card-sub[role=status]")).to_have_text(
        re.compile(rf"^{led['count']} of {led['total']} assumptions")
    )
    expect(page.locator("#ledger tbody tr")).to_have_count(min(led["count"], 200))
    shoot(page, "desktop-method")
    assert watch.problems == []
    context.close()


def test_slides_move_with_arrow_keys(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    run = run_of(base_url, ["adu", "fees"])
    slides = run["explanation"]["slides"]
    total = len(slides)
    assert total >= 3
    page.get_by_role("button", name="Share and export").click()
    page.get_by_role("menuitem", name="Open slides").click()
    count = page.locator(".slides-count")
    expect(count).to_have_text(f"Slide 1 of {total}", timeout=30000)
    expect(page.locator(".slide-frame:not(.is-off) .slide-title")).to_have_text(
        slides[0]["title"]["text"]
    )
    expect(page.locator(".slide-frame:not(.is-off) .slide-big-value")).to_have_text(
        slides[0]["big"]["text"]["text"]
    )
    stamp = run["explanation"]["stamp"]
    # The fingerprints are not on screen: the footer's `.slide-ids` holds them
    # for print only.
    foot = page.locator(".slide-frame:not(.is-off) .slide-foot")
    ids = foot.locator(".slide-ids")
    expect(ids).to_be_hidden()
    for key in ("code", "data", "assumptions"):
        expect(ids).to_contain_text(stamp[key][:12])
        assert stamp[key][:12] not in foot.inner_text()
    page.keyboard.press("ArrowRight")
    expect(count).to_have_text(f"Slide 2 of {total}")
    expect(page.locator(".slide-frame:not(.is-off) .slide-title")).to_have_text(
        slides[1]["title"]["text"]
    )
    shoot(page, "desktop-slides-2")
    page.keyboard.press("End")
    expect(count).to_have_text(f"Slide {total} of {total}")
    page.keyboard.press("ArrowLeft")
    expect(count).to_have_text(f"Slide {total - 1} of {total}")
    page.keyboard.press("Home")
    expect(count).to_have_text(f"Slide 1 of {total}")
    expect(page.locator(".slide-frame:not(.is-off)")).to_have_count(1)
    page.get_by_role("button", name="Read as page").click()
    expect(page.locator(".slides-text-item")).to_have_count(total)
    shoot(page, "desktop-slides-text")
    page.keyboard.press("Escape")
    expect(page).to_have_url(re.compile(r"#/state\?"))
    assert watch.problems == []
    context.close()


def test_slides_print_one_slide_per_page(browser, base_url):
    context, page, watch = open_route(browser, base_url, "slides", DESKTOP)
    total = len(run_of(base_url, ["adu", "fees"])["explanation"]["slides"])
    expect(page.locator(".slide-frame")).to_have_count(total, timeout=30000)
    pdf = page.pdf(width="13.333in", height="7.5in", print_background=True)
    pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf))
    assert pages == total
    assert watch.problems == []
    context.close()


def test_share_link_copies_the_address(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "reform", DESKTOP, permissions=["clipboard-read", "clipboard-write"]
    )
    page.get_by_role("button", name="Share and export").click()
    page.get_by_role("menuitem", name="Share link").click()
    expect(page.get_by_role("status").filter(has_text="Link copied")).to_have_text("Link copied")
    assert page.evaluate("navigator.clipboard.readText()") == page.url
    wait_results(page)
    assert watch.problems == []
    context.close()


def test_export_menu_works_by_keyboard(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, permissions=["clipboard-read", "clipboard-write"]
    )
    wait_results(page)
    button = page.get_by_role("button", name="Share and export")
    expect(button).to_have_count(1)
    expect(button).to_have_attribute("aria-haspopup", "menu")
    expect(button).to_have_attribute("aria-expanded", "false")
    button.focus()
    page.keyboard.press("Enter")
    expect(button).to_have_attribute("aria-expanded", "true")
    menu = page.get_by_role("menu")
    expect(menu).to_have_id(button.get_attribute("aria-controls") or "")
    items = page.get_by_role("menuitem")
    expect(items).to_have_count(len(MENU_ITEMS))
    expect(items.locator(".menu-label")).to_have_text(MENU_ITEMS)
    expect(items.first).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(items.nth(1)).to_be_focused()
    shoot(page, "desktop-export-menu")
    page.keyboard.press("End")
    expect(items.last).to_be_focused()
    page.keyboard.press("ArrowDown")  # wraps to the first
    expect(items.first).to_be_focused()
    page.keyboard.press("ArrowUp")  # and back to the last
    expect(items.last).to_be_focused()
    page.keyboard.press("Home")
    expect(items.first).to_be_focused()
    # Esc closes and returns focus to the button.
    page.keyboard.press("Escape")
    expect(menu).to_have_count(0)
    expect(button).to_be_focused()
    # Up on the button opens the menu on its last item.
    page.keyboard.press("ArrowUp")
    expect(items.last).to_be_focused()
    page.keyboard.press("Escape")
    # Down opens on the first: Share link copies the address, focus comes back.
    page.keyboard.press("ArrowDown")
    expect(items.first).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("status").filter(has_text="Link copied")).to_have_text("Link copied")
    assert page.evaluate("navigator.clipboard.readText()") == page.url
    expect(button).to_be_focused()
    # Table (CSV) by keyboard.
    page.keyboard.press("Enter")
    for _ in range(MENU_ITEMS.index("Table (CSV)")):
        page.keyboard.press("ArrowDown")
    expect(items.nth(MENU_ITEMS.index("Table (CSV)"))).to_be_focused()
    with page.expect_download() as down:
        page.keyboard.press("Enter")
    text = Path(down.value.path()).read_text(encoding="utf-8")
    assert text.splitlines()[0].startswith("scope,geography,reform")
    run = run_of(base_url, ["adu", "fees"])
    assert run["hashes"]["data"] in text
    expect(button).to_be_focused()
    # The brief, by pointer.
    page.keyboard.press("Enter")
    with page.expect_download() as down:
        items.nth(MENU_ITEMS.index("Full record (HTML)")).click()
    assert "<html" in Path(down.value.path()).read_text(encoding="utf-8").lower()
    # Tab leaves the menu and closes it.
    page.keyboard.press("Enter")
    expect(items.first).to_be_focused()
    page.keyboard.press("Tab")
    expect(menu).to_have_count(0)
    expect(button).to_have_attribute("aria-expanded", "false")
    # Open slides is a real link to the Slides view of this scenario; Space follows it.
    button.focus()
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowDown")
    slides = items.nth(MENU_ITEMS.index("Open slides"))
    expect(slides).to_be_focused()
    href = slides.get_attribute("href") or ""
    assert href.startswith("#/slides?") and "r=adu,fees" in href, href
    page.keyboard.press("Space")
    expect(page.locator(".slides-count")).to_be_visible(timeout=30000)
    # In the Slides view the menu has no Open slides item.
    page.get_by_role("button", name="Share and export").click()
    labels = [m for m in MENU_ITEMS if m != "Open slides"]
    expect(page.get_by_role("menuitem").locator(".menu-label")).to_have_text(labels)
    page.keyboard.press("Escape")
    assert watch.problems == []
    context.close()


def test_share_menu_fits_a_phone(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "state", PHONE, is_mobile=True, has_touch=True, device_scale_factor=2
    )
    wait_screen(page, "state")
    button = page.locator(".dock-right .scenario-actions").get_by_role(
        "button", name="Share and export"
    )
    expect(button).to_be_visible()
    assert button.bounding_box()["height"] >= 44
    button.tap()
    menu = page.get_by_role("menu")
    expect(menu).to_be_visible()
    page.wait_for_timeout(300)  # the opening pop
    items = menu.get_by_role("menuitem")
    expect(items).to_have_count(len(MENU_ITEMS))
    box = menu.bounding_box()
    # Half a pixel of slack: the sheet's slide-in leaves sub-pixel offsets (-0.02 seen).
    assert box["x"] >= -0.5 and box["x"] + box["width"] <= PHONE["width"] + 0.5, box
    for i in range(len(MENU_ITEMS)):
        item = items.nth(i).bounding_box()
        assert item["height"] >= 44, (MENU_ITEMS[i], item)
    no_sideways_scroll(page, PHONE["width"])
    shoot(page, "phone-share-menu")
    page.keyboard.press("Escape")
    expect(menu).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_glossary_and_explain_popovers_work_by_keyboard(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    # The baseline's glossary word (the headline's unit line holds another term before it).
    term = page.locator(".dock-right .term", has_text="Baseline").first
    term.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("current law")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(term).to_be_focused()
    # A number's own popover (formula and sources), from the county table by keyboard.
    page.get_by_role("button", name="All counties (table)").click()
    # The table takes the focus once it has drawn (ui/county-table.js); wait for that, or it
    # would take the focus back from the number below.
    expect(page.locator(".county-table")).to_be_focused()
    num = page.locator(".county-table .num-btn").first
    num.focus()
    expect(num).to_be_focused()
    page.keyboard.press("Space")
    expect(dialog).to_contain_text("Formula")
    expect(dialog).to_contain_text("Sources")
    shoot(page, "desktop-explain")
    page.keyboard.press("Escape")
    assert watch.problems == []
    context.close()


def test_reform_switch_writes_the_scenario_to_the_address(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    switch = page.get_by_role("button", name=re.compile("^Parking reduction"))
    expect(switch).to_have_attribute("aria-pressed", "false")
    switch.click()
    expect(switch).to_have_attribute("aria-pressed", "true")
    expect(page).to_have_url(re.compile(r"r=adu,parking,fees$"))
    # A Pennsylvania bill reaches the same lots as the ADU reform, so it replaces it. The bills
    # wait in the left panel's closed "More scenarios" fold, inside the closed More.
    page.get_by_test_id("ctl-more").locator("summary").first.click()
    page.get_by_test_id("extra-scenarios").locator("summary").click()
    page.get_by_role("button", name=re.compile("^PA House Bill 2186")).click()
    expect(page).to_have_url(re.compile(r"r=parking,fees,pa_hb2186$"))
    page.get_by_role("button", name="Back to baseline").click()
    expect(page).to_have_url(re.compile(r"#/state\?v=1&s=TL$"))
    page.get_by_role("button", name="All five reforms").click()
    expect(page).to_have_url(re.compile(r"r=adu,missing_middle,tod,parking,fees$"))
    wait_results(page)
    assert watch.problems == []
    context.close()


def test_old_share_links_still_open(browser, base_url):
    """`middle` was the old id of Missing middle; links that use it keep working."""
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/reform/middle?v=1&s=TL&r=middle")
    expect(page).to_have_url(re.compile(r"#/reform/missing_middle\?v=1&s=TL&r=missing_middle$"))
    pick = page.get_by_test_id("why-picker").locator('.pill[aria-current="page"]')
    expect(pick).to_have_attribute("data-reform", "missing_middle")
    expect(pick).to_have_text("Missing middle")
    wait_results(page)
    assert watch.problems == []
    context.close()


CODEC_CHECK = """
const c = await import(process.argv[1]);
const known = { states: ['PA', 'NY'], reforms: ['adu', 'missing_middle', 'fees'],
  aliases: { middle: 'missing_middle' } };
const out = {};
const link = 'v=1&s=NY&r=fees,adu&a=adu.takeup~h,fees.cut~0.5&p=policymaker';
const good = c.decodeScenario(link, known);
out.good = good.scenario;
out.goodDropped = good.dropped;
out.encoded = c.encodeScenario(good.scenario, known);
out.alias = c.decodeScenario('r=middle,fees', known);
out.bad = c.decodeScenario('s=XX&r=adu,nope&a=Bad~h,ok.key~1e99,x~l~h&p=$$&z=1', known);
out.future = c.decodeScenario('v=9&s=NY', known).scenario.state;
out.long = c.decodeScenario('r=' + 'adu,'.repeat(600), known).dropped;
out.route = c.parseRoute('#/reform/adu?v=1');
out.unknown = c.parseRoute('#/nowhere').name;
const cyc = c.decodeScenario('v=1&s=NY&r=adu&preset=high', known);
out.cycle = [cyc.scenario.preset, cyc.dropped, c.encodeScenario(cyc.scenario, known)];
const central = c.decodeScenario('v=1&s=NY&preset=central', known).scenario;
out.cycleCentral = c.encodeScenario(central, known);
out.cycleBad = c.decodeScenario('v=1&s=NY&preset=extreme', known);
out.county = [c.parseRoute('#/state?v=1&s=PA&c=42003').county,
  c.parseRoute('#/state?v=1&s=PA&c=42003020100').county, c.parseRoute('#/state?c=4200').county,
  c.parseRoute('#/compare?v=1&c=42003').county, c.parseRoute('#/place/42003?v=1').param,
  c.parseRoute('#/place/42003020100?v=1').param];
out.countyKept = c.decodeScenario('v=1&s=PA&c=42003', known).dropped;
out.countyBad = c.decodeScenario('v=1&s=PA&c=4200x', known).dropped;
console.log(JSON.stringify(out));
"""


def test_scenario_codec_keeps_good_input_and_drops_bad_input():
    """The codec is pure JavaScript, so Node runs it straight from the source file."""
    node = shutil.which("node")
    assert node, "node not found: install Node 22.12+"
    codec = (WEB / "js" / "state" / "codec.js").as_uri()
    done = subprocess.run(  # noqa: S603 (fixed command, no shell)
        [node, "--input-type=module", "-e", CODEC_CHECK, codec],
        capture_output=True, text=True, check=True, timeout=60,
    )  # fmt: skip
    out = json.loads(done.stdout)
    assert out["good"] == {
        "state": "NY",
        "reforms": ["adu", "fees"],
        "overrides": {"adu.takeup": "h", "fees.cut": "0.5"},
        "preset": "central",
    }
    # The retired view preset is left out of the scenario and reported, never kept silently.
    assert out["goodDropped"] == ["view preset (no longer used; the view is the same without it)"]
    assert out["encoded"] == "v=1&s=NY&r=adu,fees&a=adu.takeup~h,fees.cut~0.5"
    assert out["alias"]["scenario"]["reforms"] == ["missing_middle", "fees"]
    assert out["alias"]["dropped"] == []
    bad = out["bad"]
    assert bad["scenario"] == {
        "state": "PA",
        "reforms": ["adu"],
        "overrides": {},
        "preset": "central",
    }
    assert len(bad["dropped"]) == 7
    assert out["future"] == "PA"
    assert out["long"] == ["the link is too long"]
    assert out["route"] == {
        "name": "reform",
        "param": "adu",
        "county": "",
        "query": "v=1",
        "known": True,
    }
    # The county open on the Answer (`c=`, #/state only): a county code, never part of the
    # scenario; an older link's tract code opens its county (tracts have no page); a bad code
    # is dropped and said; the old Place address keeps its county the same way.
    assert out["county"] == ["42003", "42003", "", "", "42003", "42003"]
    assert out["countyKept"] == []
    assert out["countyBad"] == ["county 4200x"]
    assert out["unknown"] == "state"
    # The housing-cycle preset round-trips; central is the default and is not written.
    assert out["cycle"] == ["high", [], "v=1&s=NY&r=adu&preset=high"]
    assert out["cycleCentral"] == "v=1&s=NY"
    assert out["cycleBad"]["scenario"]["preset"] == "central"
    assert out["cycleBad"]["dropped"] == ["housing cycle extreme"]


def check_place(page: Page) -> None:
    """A Testland county on the Answer, an old tract link, then the county search.

    An old Place link opens it there. The left panel has no tract pick; a link to a tract
    opens that tract's county.
    """
    section = page.get_by_test_id("county-answer")
    expect(section).to_be_visible(timeout=30000)
    expect(page).to_have_url(re.compile(r"#/state\?.*&c=99001$"))
    # No reform on here: no row of tabs (with one on, the county sits under the reform's tab).
    if re.search(r"[?&]r=", page.evaluate("location.hash")):
        expect(page.locator('.result-tab[aria-selected="true"]')).to_have_attribute(
            "data-tab", "answer"
        )
    else:
        expect(page.locator(".result-tabs")).to_have_count(0)
    title = section.locator("#county-title")
    expect(title).to_have_text(re.compile(r"\S"))
    county_detail(page)
    expect(section.locator(".place-card").first).to_be_visible(timeout=15000)
    # The sources sit in the profile's one "More detail" fold.
    page.get_by_test_id("place-detail").locator("summary").first.click()
    expect(page.locator(".place-sources li").first).to_be_visible()
    expect(page.locator("link[data-screen=place]")).to_have_attribute("href", re.compile(r"\.css$"))
    expect(page.locator("link[data-screen=place]")).to_have_attribute("media", "print")
    county = title.inner_text()
    # No tract pick: the county is the smallest place with a page (its tracts are on the map).
    left = page.locator("[data-zone=left]")
    expect(left.get_by_text(re.compile("census tract", re.I))).to_have_count(0)
    expect(
        left.locator(".place-tracts, [data-testid=ctl-place], [data-testid=no-tracts]")
    ).to_have_count(0)
    # An older link to one of its tracts opens the county itself, with the address rewritten.
    page.evaluate("location.hash = '#/state?v=1&s=TL&c=99001000100'")
    expect(page).to_have_url(re.compile(r"#/state\?.*&c=99001$"))
    expect(section).to_have_attribute("data-geoid", "99001")
    expect(title).to_have_text(county)
    # The left panel's "Find a county" (the same search as on every screen) is the only one;
    # a county found there opens on the Answer, in the county section.
    search = page.get_by_role("combobox", name=re.compile("^Find a county"))
    expect(page.locator("[data-zone=left] input[type=search]")).to_have_count(1)
    # Typing shows a short list of matching counties under the field (no browser list);
    # a click on one opens it.
    expect(page.locator("#map-find-list, [data-zone=left] datalist")).to_have_count(0)
    search.fill("county")
    options = page.get_by_test_id("county-find-list").get_by_role("option")
    expect(options.first).to_be_visible(timeout=15000)
    assert 1 <= options.count() <= 8
    other = options.last
    name = other.inner_text()
    other.click()
    expect(page).to_have_url(re.compile(r"#/state\?.*&c=990\d\d$"))
    expect(title).to_contain_text(name)


def test_place_route_loads_a_testland_profile(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/place/99001?v=1&s=TL")
    check_place(page)
    shoot(page, "desktop-place")
    assert watch.problems == []
    context.close()


def test_app_serves_the_build_with_its_security_headers(browser, base_url):
    context = browser.new_context()
    page = context.new_page()
    reply = page.goto(base_url)
    headers = reply.headers
    assert "script-src 'self'" in headers["content-security-policy"]
    assert headers["x-frame-options"] == "DENY"
    assert '<script type="importmap">' not in page.content()
    context.close()


STATIC_VIEWS = {
    "baseline": "v=1&s=TL",
    "adu": "v=1&s=TL&r=adu",
    "pa_hb2186": "v=1&s=TL&r=pa_hb2186",
    "package": "v=1&s=TL&r=adu,missing_middle,tod,parking,fees",
}


@pytest.mark.parametrize("view", list(STATIC_VIEWS))
def test_static_state_screen_equals_the_exported_files(browser, static_url, view):
    context, page, watch = open_route(
        browser, static_url, "state", DESKTOP, query=STATIC_VIEWS[view]
    )
    expect(page.locator(".static-note")).to_have_count(0)
    wait_results(page)
    run = static_file(static_url, f"TL/runs/{view}.json")
    e = run["explanation"]
    nums = {x["key"]: x for x in e["headline"]["numbers"]}
    lead = nums.get("added") or nums["baseline"]
    want = lead["shown"]
    expect(page.locator("[data-testid=pv-lead] .lead-number")).to_have_text(
        f"{want['p10']} to {want['p90']}" if lead["key"] == "added" else want["p50"]
    )
    page.get_by_role("button", name="All counties (table)").click()
    expect(page.locator(".county-table tbody tr")).to_have_count(4)
    page.locator(".county-table .link-btn").first.click()
    section = page.get_by_test_id("county-answer")
    expect(section).to_be_visible()
    expect(section.get_by_test_id("place-result-value")).to_be_visible(timeout=15000)
    expect(section.locator(".status-line")).to_have_count(0, timeout=15000)
    shoot(page, f"static-state-{view}")
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("route", ["reform", "compare", "method", "slides"])
def test_static_screens_work_with_no_server(browser, static_url, route):
    # Compare and Why need a reform on (with none, they open the Answer).
    query = "v=1&s=TL&r=adu" if route in ("reform", "compare") else "v=1&s=TL"
    context, page, watch = open_route(browser, static_url, route, DESKTOP, query=query)
    if route == "slides":
        total = len(static_file(static_url, "TL/runs/baseline.json")["explanation"]["slides"])
        expect(page.locator(".slide-frame")).to_have_count(total, timeout=15000)
    elif route == "method":
        expect(page.locator("#report-card tbody tr").first).to_be_visible(timeout=15000)
        expect(page.locator("#validation tbody tr").first).to_be_visible()
        page.get_by_role("searchbox", name="Search the ledger").fill("takeup")
        expect(page.locator("#ledger [role=status]")).to_contain_text("assumptions")
    else:
        wait_results(page)
    if route == "reform":
        e = static_file(static_url, "TL/runs/adu.json")["explanation"]
        steps = e["funnels"]["adu"]["steps"]
        expect(page.locator(".funnel-step .funnel-value .num-btn")).to_have_text(
            [f"{s['shown']['p10']} to {s['shown']['p90']}" for s in steps]
        )
        expect(page.locator(".tornado-row")).to_have_count(len(e["drivers"]["adu"]["items"]))
        # The static site: the assumptions (in the closed Advanced fold) show their ranges with
        # no choice buttons and no note about it.
        expect(page.locator("#assumptions .seg")).to_have_count(0)
        expect(page.locator("#assumptions .static-inline")).to_have_count(0)
        expect(page.locator("#assumptions .as-choice .tag").first).to_have_text(
            re.compile(r"^(Range|Fixed)$")
        )
    if route == "compare":
        e = static_file(static_url, "TL/runs/package.json")["explanation"]
        expected = [e["numbers"][f"reform_results.{k}.added"]["shown"]["p50"] for k in PACKAGE]
        expect(page.locator(".bar-row .num-btn")).to_have_count(len(PACKAGE) + 2)
        expect(page.locator(".bar-row .num-btn").nth(0)).to_have_text(expected[0])
        open_expand(page)
        expect(page.get_by_test_id("cmp-detail")).to_have_count(0)
        with page.expect_download() as down:
            page.get_by_role("button", name="Download CSV").click()
        assert Path(down.value.path()).read_text(encoding="utf-8").startswith("scope,")
    shoot(page, f"static-{route}")
    assert watch.problems == []
    context.close()


def test_static_site_says_what_needs_the_local_app(browser, static_url):
    context, page, watch = open_route(browser, static_url, "state", DESKTOP, query="v=1&s=TL")
    page.goto(f"{static_url}#/place/99001?v=1&s=TL")
    check_place(page)
    shoot(page, "static-place")
    # The screen files share one pool per state (data/TL/pool.json): the run, county and
    # profile files above were put back from it with no console error.
    shared = json.loads(urllib.request.urlopen(f"{static_url}data/TL/runs/adu.json").read())  # noqa: S310
    assert shared.get("$shared") == 1 and static_file(static_url, "TL/runs/adu.json")["reforms"]
    # An old link to a tract's page (tracts had pages once) opens its county, with every
    # section of the county page and no tract card; no tract profile file is asked for.
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url))
    tract = static_file(static_url, "TL/places/tracts-99001.json")["places"][0]["geoid"]
    page.goto(f"{static_url}#/place/{tract}?v=1&s=TL")
    expect(page).to_have_url(re.compile(r"#/state\?.*&c=99001$"))
    expect(page.get_by_test_id("county-answer")).to_have_attribute("data-geoid", "99001")
    county_detail(page)
    expect(page.locator(".place-card").first).to_be_visible(timeout=15000)
    expect(page.get_by_test_id("local-sections")).to_have_count(0)
    assert not [u for u in asked if "/profiles/tract" in u or "/places/tracts-" in u], asked
    page.goto(f"{static_url}#/state?v=1&s=TL&a=adu.takeup~h")
    expect(page.locator(".static-note")).to_contain_text(LOCAL_LINE)
    page.goto(f"{static_url}#/state?v=1&s=TL&r=adu,fees")
    expect(page.locator(".dock-right .status-line")).to_contain_text(LOCAL_LINE)
    shoot(page, "static-note")
    assert watch.problems == []
    context.close()


def test_results_show_the_ranked_counties_at_once(browser, base_url):
    """The top counties are in view at once (no tab): the map reply's own ranking, with values.

    Pointing at one lights it on the map; "All counties (table)" opens every county.
    """
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu", reduced_motion="reduce"
    )
    wait_results(page)
    # The only tabs are the Results panel's four views; the top counties are not behind one.
    expect(page.locator(".result-tabs [role=tab]")).to_have_count(len(TABS))
    assert (
        page.locator("[role=tab]").evaluate_all(
            "(els) => els.filter((e) => !e.closest('.result-tabs')).length"
        )
        == 0
    )
    ranking = api(base_url, "states/TL/map?s=TL&r=adu")["rankings"]
    top = page.get_by_test_id("pv-top-counties")
    rows = top.locator("li")
    want = ranking[0]["rows"][:5]
    expect(rows).to_have_count(len(want))
    expect(rows.locator(".pv-rank-name")).to_have_text([r["name"] for r in want])
    expect(rows.locator(".pv-rank-value")).to_have_text([r["value"]["shown"]["p50"] for r in want])
    for i, r in enumerate(want):
        expect(rows.nth(i)).to_have_attribute("data-fips", r["fips"])
    rows.first.locator(".pv-rank-row").hover()
    expect(page.locator("[data-testid=pv-top-counties] li.is-hot")).to_have_count(1)
    expect(page.locator(".map-hover")).to_be_visible()
    top.get_by_role("button", name="All counties (table)").click()
    expect(page.locator(".county-table tbody tr")).to_have_count(
        len(api(base_url, "states/TL/map?s=TL&r=adu")["counties"])
    )
    shoot(page, "desktop-state-top-counties")
    assert watch.problems == []
    context.close()


def test_basemap_falls_back_to_the_plain_map(browser, base_url):
    """With the basemap on and its host unreachable, the map keeps the plain look."""
    context = browser.new_context(viewport=DESKTOP)
    context.add_init_script("localStorage.setItem('visionhousing.basemap', 'on')")
    context.route("https://tiles.openfreemap.org/**", lambda route: route.abort())
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    area = page.locator(".map-area")
    expect(area).to_have_attribute("data-map-status", "ready", timeout=15000)
    expect(area).to_have_attribute("data-basemap", "failed", timeout=15000)
    expect(page.locator(".basemap-credit")).to_have_count(0)
    # The basemap is a check box in the left panel's "Map" section.
    box = page.get_by_role("checkbox", name="Basemap (unavailable)")
    expect(box).to_be_visible()
    box.click()
    expect(area).to_have_attribute("data-basemap", "off")
    expect(
        page.get_by_role("checkbox", name="Basemap: streets and place names")
    ).not_to_be_checked()
    assert errors == []
    context.close()


def test_bare_address_shows_the_intro_and_opens_the_tool(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(base_url)
    expect(page.locator("main.intro")).to_be_visible()
    expect(page.locator(".result-tabs")).to_have_count(0)
    page.get_by_role("link", name="Open the tool").first.click()
    expect(page).to_have_url(re.compile(r"#/state\?"))
    expect(page.locator('[data-zone="right"]')).to_be_visible()
    # No reform on yet: no row of tabs.
    expect(page.locator(".result-tabs")).to_have_count(0)
    # The address names a state (s=), so the state is picked: the results show at once,
    # never "Pick a state on the left" under a left panel that names the state.
    expect(page.get_by_test_id("results-wait")).to_have_count(0, timeout=30000)
    expect(page.locator('[data-zone="right"] .dock-sub')).not_to_have_text("Nothing picked yet")
    # A deep link skips the intro.
    page.goto(f"{base_url}#/compare?v=1&s=TL&r=adu")
    expect(page.locator("main.intro")).to_have_count(0)
    expect(page.locator(".result-tabs")).to_be_visible()
    # The top menu bar's Home link goes back to the home page.
    expect(page.locator(".brand")).to_have_count(0)
    page.locator(".site-bar").get_by_role("link", name="Home").click()
    expect(page.locator("main.intro")).to_be_visible()
    expect(page.locator(".result-tabs")).to_have_count(0)
    context.close()


def test_method_lives_on_the_home_page(browser, base_url):
    """No Method tab; the bar and Why and limits link to the Methods & GitHub screen."""
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    nav = page.get_by_role("navigation", name="Results views")
    expect(nav.get_by_role("link", name="Method & data")).to_have_count(0)
    # The top menu bar links Method & data to its own screen.
    expect(page.locator('.site-link[data-page="method"]')).to_have_attribute(
        "href", re.compile(r"^#/method")
    )
    link = page.locator('[data-zone="right"]').get_by_test_id("how-sure-link")
    expect(link).to_have_attribute("href", re.compile(r"^#/method\?"))
    assert watch.problems == []
    link.click()
    expect(page.get_by_test_id("code-card")).to_be_visible(timeout=30000)
    # The old home-page address "#method" opens the same screen (old links keep working).
    page.goto(f"{base_url}#method")
    expect(page).to_have_url(re.compile(r"#/method\?"))
    expect(page.get_by_test_id("method-page")).to_be_visible()
    # The map stays mounted, hidden, so the bar's Tool link brings it back with no new map.
    page.locator(".map-canvas canvas").evaluate("el => { el.dataset.kept = 'yes'; }")
    page.locator('.site-link[data-page="tool"]').click()
    expect(page.locator(".map-canvas canvas")).to_have_attribute("data-kept", "yes")
    context.close()


def test_one_key_press_puts_the_hover_card_on_its_county(browser, base_url):
    """One Left / Right press on the map: the 2D hover card sits by the county it names.

    The card's placement classes are part of its rendered class, so the re-render that a
    new county brings cannot drop them and leave the card off its county.
    """
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    ranked = sorted(reply["counties"], key=lambda c: c["added"]["p50"], reverse=True)
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu", reduced_motion="reduce"
    )
    wait_results(page)
    canvas = page.locator(".map-canvas")
    page.wait_for_function(
        """() => Object.keys(JSON.parse(
            document.querySelector('.map-canvas').dataset.countyPoints || '{}')).length > 0""",
        timeout=30000,
    )
    page.wait_for_timeout(600)  # the opening frame has settled
    card = page.locator(".map-hover").first
    for presses, want in ((1, ranked[0]), (2, ranked[1])):
        page.locator(".map-canvas canvas").focus()
        page.keyboard.press("ArrowRight")
        expect(card.locator(".map-hover-name")).to_have_text(want["name"])
        expect(card).to_have_class(re.compile(r"\bis-at\b"))
        page.wait_for_timeout(200)  # one re-render and a few animation frames
        expect(card).to_have_class(re.compile(r"\bis-at\b"))
        pts = canvas.evaluate("(el) => JSON.parse(el.dataset.countyPoints || '{}')")
        x, y = pts[want["fips"]]
        at = canvas.bounding_box()
        px, py = at["x"] + x, at["y"] + y
        b = card.bounding_box()
        pad = 24  # the card sits 16 px off the point it follows
        assert b["x"] - pad <= px <= b["x"] + b["width"] + pad, (presses, px, b)
        assert b["y"] - pad <= py <= b["y"] + b["height"] + pad, (presses, py, b)
    shoot(page, "desktop-hover-card-on-county")
    assert watch.problems == []
    context.close()


def test_panels_fold_resize_and_the_map_stays(browser, base_url):
    """Fold both panels into boxes and back, collapse and expand the right one, switch modes."""
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    # Fold the left panel: it becomes a box with its title; the box opens it again.
    page.get_by_role("button", name="Minimise Controls").click()
    box = page.locator(".dock-left .dock-chip")
    expect(box).to_contain_text("Controls")
    expect(box).to_contain_text("2 reforms on")
    assert no_overlaps(page)
    page.get_by_role("button", name="Minimise Results").click()
    expect(page.locator(".dock-right .dock-chip")).to_be_visible()
    shoot(page, "desktop-panels-folded")
    # The first load's requests (the ranking check behind the Reforms rows is slow on a cold
    # server) may still be in flight; a reload would cut them off and Watch would list them.
    watch.quiet()
    page.reload()
    # Folded stays folded in this browser.
    expect(page.locator(".dock-left .dock-chip")).to_be_visible()
    page.locator(".dock-left .dock-chip").click()
    page.locator(".dock-right .dock-chip").click()
    expect(page.locator(".dock-left .switch").first).to_be_visible()
    page.wait_for_timeout(700)  # the boxes grow back into panels
    settle(page)  # under load the 420 ms morph can outlast the fixed wait; measure after it
    # The State screen's results are one form: no Expand or Collapse in the header.
    expect(page.get_by_test_id("panel-expand")).to_have_count(0)
    assert no_overlaps(page)
    shoot(page, "desktop-right-results")
    wait_results(page)
    # A picked county sits at the middle of the map's free area (between the two panels).
    first = page.locator("[data-testid=pv-top-counties] li").first
    fips = first.get_attribute("data-fips")
    first.locator(".pv-rank-row").click()
    expect(page.get_by_test_id("county-answer")).to_be_visible()
    page.wait_for_timeout(1400)
    # Where the map draws the county's middle, in window pixels: the middle of the free area
    # between the two panels.
    x, _y = page.locator(".map-canvas").evaluate(
        f"el => JSON.parse(el.dataset.countyPoints)['{fips}']"
    )
    lb = page.locator('[data-zone="left"]').bounding_box()
    rb = page.locator('[data-zone="right"]').bounding_box()
    mid = (lb["x"] + lb["width"] + rb["x"]) / 2
    assert abs(x - mid) <= 40, (x, mid, lb, rb)
    shoot(page, "desktop-county-centred")
    page.keyboard.press("Escape")
    # Changing mode keeps the same map canvas (it is never drawn again from scratch).
    page.locator(".map-canvas canvas").evaluate("el => { el.dataset.kept = 'yes'; }")
    for name in ["Why", TABS[0]]:
        page.locator(".result-tabs").get_by_role("tab", name=name, exact=True).click()
        expect(page.locator(".map-canvas canvas")).to_have_attribute("data-kept", "yes")
    page.get_by_test_id("compare-button").click()
    page.get_by_test_id("compare-all").check()
    page.get_by_test_id("compare-go").click()
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    expect(page.locator(".map-canvas canvas")).to_have_attribute("data-kept", "yes")
    assert watch.problems == []
    context.close()


def test_layout_has_no_overlaps_on_a_small_laptop(browser, base_url):
    for route in ["state", "reform", "compare"]:
        context, page, watch = open_route(browser, base_url, route, {"width": 1280, "height": 720})
        wait_screen(page, route)
        assert {"left", "right", "chat", "legend", "camera"} <= set(no_overlaps(page))
        no_sideways_scroll(page, 1280)
        shoot(page, f"laptop-{route}")
        assert watch.problems == []
        context.close()


PROFILE_CHARTS = [
    {"id": "tenure", "kind": "pie", "title": "Who rents", "unit": "households",
     "items": [{"label": "Owners", "value": 600, "share": 0.6, "moe": None},
               {"label": "Renters", "value": 400, "share": 0.4, "moe": None}],
     "total": 1000, "compare": None, "source_ids": ["acs5_summary_file"], "vintage": "test",
     "note": ""},
    {"id": "types", "kind": "bar", "title": "Homes by type", "unit": "units",
     "items": [{"label": "Detached", "value": 700, "share": 0.7, "moe": None},
               {"label": "Apartments", "value": 300, "share": 0.3, "moe": None}],
     "total": 1000, "compare": None, "source_ids": [], "vintage": "test", "note": ""},
    {"id": "age", "kind": "stack", "title": "Age of homes", "unit": "units",
     "items": [{"label": "Before 1950", "value": 500, "share": 0.5, "moe": None},
               {"label": "Since 1950", "value": 500, "share": 0.5, "moe": None}],
     "total": 1000, "compare": None, "source_ids": [], "vintage": "test", "note": ""},
]  # fmt: skip


def test_place_charts_draw_from_the_api_schema(browser, base_url):
    """A fixture profile with charts, summary points, a headline and ranks draws them all."""
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    real = api(base_url, "profile/TL/99001")
    people = next(s for s in real["sections"] if s["status"] == "ok")
    people.update(
        charts=PROFILE_CHARTS,
        headline={"label": "Fixture", "text": "headline", "words": ""},
        summary_points=["Point one", "Point two"],
    )
    real["ranks"] = [{"label": "Homes added", "text_rank": "2nd of 4", "direction": "highest"}]

    def answer(route):
        route.fulfill(status=200, content_type="application/json", body=json.dumps(real))

    page.route("**/api/v1/profile/TL/99001", answer)
    page.goto(f"{base_url}#/state?v=1&s=TL&c=99001")
    # The section cards are the county's full profile, shown at once.
    county_detail(page)
    sec = page.locator(f"#sec-{people['key']}")
    expect(sec.locator(".place-headline")).to_have_text("Fixture: headline")
    expect(sec.locator(".place-points li")).to_have_text(["Point one", "Point two"])
    expect(sec.locator(".chart")).to_have_count(3)
    expect(sec.locator(".donut-arc")).to_have_count(2)
    expect(sec.locator(".chart-donut .chart-draw")).to_have_attribute(
        "aria-label", "Who rents: Owners 60%, Renters 40%."
    )
    expect(sec.locator(".hbar")).to_have_count(2)
    expect(sec.locator(".stack-part")).to_have_count(2)
    sec.locator(".chart-donut .chart-table-btn").click()
    expect(sec.locator(".chart-donut .chart-table tbody tr")).to_have_count(2)
    expect(page.locator(".place-ranks .rank-word-value")).to_contain_text("2nd of 4")
    shoot(page, "desktop-place-charts")
    assert watch.problems == []
    context.close()


def test_decision_view_equals_the_api(browser, base_url):
    """Reform leads with the decision view; every value is the API's own text."""
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    view = page.get_by_test_id("decision-view")
    expect(view).to_be_visible(timeout=120000)
    run = run_of(base_url, ["adu"])
    ro = run["explanation"]["readouts"]["adu"]
    d = api(base_url, "states/TL/map?s=TL&r=adu")["decision"]
    expect(view.locator("[data-step]")).to_have_count(5)
    # What the as-of date tests: the server's words beside the date (run contract).
    if d["question"].get("as_of") and d["question"].get("as_of_tests_text"):
        assert d["question"]["as_of_tests_text"] == run["contract"]["as_of_tests_text"]
        expect(page.get_by_test_id("as-of-tests")).to_have_text(d["question"]["as_of_tests_text"])
    expect(page.get_by_test_id("frequency")).to_have_text(ro["frequency"]["text"])
    if d["annual"]:
        expect(view.locator(".year-value")).to_have_text(
            [y["shown"]["p50"] for y in d["annual"]["years"]]
        )
    b = d["binding"]["binding"]
    expect(view.locator("[data-step=where]")).to_contain_text(b["name"])
    expect(view.locator("[data-step=change]")).to_contain_text(b["question"])
    # The binding-constraint card: the API's sentence and one bar per stage with its loss.
    card = page.get_by_test_id("binding")
    expect(card).to_contain_text(b["sentence"])
    stages = [x for x in d["binding"]["stages"] if x["kind"] == "loss"]
    expect(card.locator(".hbar-value")).to_have_text([f"{x['lost_text']} lost" for x in stages])
    # How sure: the chances as the API wrote them, and the share of the baseline.
    sure = page.get_by_test_id("readouts")
    shown = [c["text"]["cites"][-1]["shown"] + "%" for c in ro["chances"]]
    expect(sure.locator(".step-labels strong")).to_have_text(shown)
    sb = ro["share_of_baseline"]["shown"]
    expect(sure.locator("[data-readout=share_of_baseline]")).to_contain_text(
        f"{sb['p10']} to {sb['p90']}"
    )
    expect(page.get_by_test_id("cost-framing")).to_have_text(ro["cost"]["framing"]["text"])
    # Drivers: what would narrow the range, with the research-agenda sentence.
    page.locator(".why-jump").get_by_role("link", name="Drivers and limits", exact=True).click()
    n = run["explanation"]["narrowing"]["adu"]
    expect(page.get_by_test_id("agenda")).to_have_text(n["agenda"][0]["text"])
    expect(page.get_by_test_id("narrowing").locator(".hbar")).to_have_count(len(n["items"]))
    # (i) About this chart opens the source words.
    about = page.get_by_test_id("narrowing").locator("summary.about-sum")
    about.click()
    expect(page.get_by_test_id("narrowing").locator(".about-body")).to_contain_text(
        n["lead"]["text"]
    )
    shoot(page, "desktop-decision-view")
    assert watch.problems == []
    context.close()


def test_fee_cost_row_equals_the_api(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "#/reform/fees", DESKTOP, query="v=1&s=TL&r=fees"
    )
    row = page.get_by_test_id("cost-row")
    expect(row).to_be_visible(timeout=120000)
    cost = run_of(base_url, ["fees"])["explanation"]["readouts"]["fees"]["cost"]
    for name in ("revenue_given_up", "cost_per_added_home"):
        t = next(x for x in cost["texts"] if x["cites"][0]["ref"].endswith(name))
        p50 = next(c for c in t["cites"] if c["field"] == "p50")
        expect(row.locator(f"[data-readout={name}] .cost-value")).to_have_text(p50["shown"])
    expect(row.locator(".hbar")).to_have_count(len(cost["targeted"]))
    assert watch.problems == []
    context.close()


def test_legend_switches_to_evidence_coverage(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    cov = next(m for m in reply["measures"] if m["id"] == "coverage")
    key = page.locator(".map-legend")
    map_layer(page, "Evidence coverage")
    expect(key.locator(".key-title")).to_have_text(cov["title"])
    expect(key.get_by_test_id("key-layer")).to_have_text("Evidence coverage · by county")
    expect(key.locator(".key-range")).to_have_text([c["label"] for c in cov["classes"]])
    # The table twin: coverage comes first, with the API's words.
    page.get_by_test_id("county-table-button").click()
    for c in reply["counties"]:
        cell = page.locator(f'.county-table tr[data-fips="{c["fips"]}"] .cov-cell .class-chip')
        expect(cell).to_have_text(c["coverage"]["word"])
    added = next(m for m in reply["measures"] if m["id"] == "added")
    map_layer(page, "Homes added")
    units = page.locator(".map-section").get_by_test_id("map-units")
    # Two units only: % of baseline and the number of homes (no per 1,000).
    expect(units.get_by_role("radio")).to_have_count(2)
    expect(units.locator(".ms-chip")).to_have_text(["% of baseline", "Number of homes"])
    units.get_by_role("radio", name="Number of homes").check()
    expect(key.locator(".key-title")).to_have_text(added["title"])
    expect(key.get_by_test_id("key-layer")).to_have_text(
        "Homes added · Number of homes · by county"
    )
    expect(key).not_to_contain_text("per 1,000")
    shoot(page, "desktop-coverage-map")
    assert watch.problems == []
    context.close()


def test_method_shows_the_baseline_contest(browser, base_url):
    context, page, watch = open_route(browser, base_url, "method", DESKTOP)
    wait_screen(page, "method")
    contest = api(base_url, "validation?state=TL")["contest"]
    table = page.get_by_test_id("contest-table")
    expect(table.locator("tbody tr")).to_have_count(len(contest["rules"]))
    expect(table.locator("tr.is-picked")).to_have_attribute("data-rule", contest["winner"])
    expect(page.get_by_test_id("contest-winner")).to_contain_text(contest["winner_name"])
    expect(page.get_by_test_id("stress").locator("li")).to_have_count(len(contest["stress"]))
    for x in contest["stress"]:
        expect(page.get_by_test_id("stress")).to_contain_text(x["sentence"])
    assert watch.problems == []
    context.close()


PITCH_AT_LEAST = "(p) => Number(document.querySelector('.map-canvas').dataset.pitch) >= p"
PITCH_UNDER = "(p) => Number(document.querySelector('.map-canvas').dataset.pitch) < p"


IDLE_AFTER = "(n) => Number(document.querySelector('.map-canvas').dataset.idle || 0) > n"


def wait_map_rest(page, cond: str, arg: float, timeout: int = 15000) -> None:
    """Wait for the map to come to rest (its own `idle` event, `data-idle`) with `cond` true."""
    page.wait_for_function(
        f"(a) => ({cond})(a[0])"
        " && Number(document.querySelector('.map-canvas').dataset.idle || 0) > a[1]",
        arg=[arg, -1],
        timeout=timeout,
    )


def idle_count(page) -> int:
    return int(page.evaluate("Number(document.querySelector('.map-canvas').dataset.idle || 0)"))


def test_3d_switch_tilts_the_map_and_back(browser, base_url):
    """The map opens tilted; 3D raises the counties and shows the column key; 2D lays it flat.

    Every camera check waits for the map's own rest (its `idle` event), never for a time.
    """
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    key = page.locator(".map-legend")
    tilted = camera(page).get_by_role("button", name="Tilted", exact=True)
    flat = camera(page).get_by_role("button", name="2D", exact=True)
    three = camera(page).get_by_role("button", name="3D", exact=True)
    expect(tilted).to_have_attribute("aria-pressed", "true")
    expect(flat).to_have_attribute("aria-pressed", "false")
    expect(three).to_have_attribute("aria-pressed", "false")
    wait_map_rest(page, PITCH_AT_LEAST, 30)
    n = idle_count(page)
    three.click()
    expect(three).to_have_attribute("aria-pressed", "true")
    expect(tilted).to_have_attribute("aria-pressed", "false")
    page.wait_for_function(IDLE_AFTER, arg=n, timeout=15000)
    wait_map_rest(page, PITCH_AT_LEAST, 30)
    expect(camera(page).get_by_role("button", name="Show range")).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(key.locator(".col-patch svg")).to_be_visible()
    # The patch names the tallest column of the level in view (Testland is small enough to
    # open at tract zoom): a county with the API's own text, or a tract by its id.
    cap = key.locator(".col-patch-cap")
    if key.locator(".col-legend").get_attribute("data-level") == "county":
        reply = api(base_url, "states/TL/map?s=TL&r=adu")
        top = max(reply["counties"], key=lambda c: c["added"]["p90"])
        expect(cap).to_contain_text(top["name"])
        expect(cap).to_contain_text(top["added"]["shown"]["p90"])
    else:
        tracts = api(base_url, "states/TL/tracts?s=TL&r=adu")
        p90 = tracts["added"]["p90"]
        expect(cap).to_contain_text(f"Tract {tracts['geoids'][p90.index(max(p90))]}")
    shoot(page, "desktop-3d")
    n = idle_count(page)
    flat.click()
    page.wait_for_function(IDLE_AFTER, arg=n, timeout=15000)
    wait_map_rest(page, PITCH_UNDER, 1)
    expect(flat).to_have_attribute("aria-pressed", "true")
    # Tilted leans it back again.
    tilted.click()
    wait_map_rest(page, PITCH_AT_LEAST, 30)
    assert watch.problems == []
    context.close()


def test_reduced_motion_skips_the_3d_fly_in_and_play(browser, base_url):
    """With less motion asked for, 3D arrives at once and no Play button is offered."""
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu", reduced_motion="reduce"
    )
    wait_results(page)
    camera(page).get_by_role("button", name="3D", exact=True).click()
    # No fly-in: the camera is at the 3D pitch with no animation in between.
    wait_map_rest(page, PITCH_AT_LEAST, 49.5, 5000)
    camera(page).get_by_role("button", name="2D", exact=True).click()
    wait_map_rest(page, PITCH_UNDER, 1, 5000)
    page.get_by_role("button", name="All counties (table)").click()
    page.locator(".county-table .link-btn").first.click()
    expect(page.locator(".map-funnel")).to_be_visible(timeout=30000)
    expect(page.locator(".map-funnel-play")).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_map_funnel_step_changes_the_counts(browser, base_url):
    """Find a county with "/", then step through the reform's stages: the counts follow."""
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    reply_map = api(base_url, "states/TL/map?s=TL&r=adu")
    county = reply_map["counties"][0]
    expect(page.locator(".map-legend .key-ramp")).to_be_visible(timeout=30000)
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("/")
    expect(page.locator(".map-find-input")).to_be_focused()
    page.keyboard.type(county["name"])
    page.keyboard.press("Enter")
    panel = page.get_by_test_id("county-answer")
    expect(panel.locator("#county-title")).to_have_text(county["name"])
    # The funnel's stages sit with the county's tracts, in its detail.
    county_detail(page)
    funnel = panel.locator(".map-funnel")
    expect(funnel).to_be_visible(timeout=30000)
    steps = api(base_url, "states/TL/tract-funnel?s=TL&r=adu")["funnel"]["adu"]["steps"]
    tabs = funnel.get_by_role("tab")
    # One tab per stage in order ("1. Covered" ...), then "N. Homes added", which the map
    # opens on.
    expect(tabs).to_have_count(len(steps) + 1)
    expect(tabs.last).to_have_text(f"{len(steps) + 1}. Homes added")
    expect(tabs.last).to_have_attribute("aria-selected", "true")
    # No line explains the stepper: the selected tab says what the map shows.
    expect(funnel.get_by_test_id("funnel-homes-added")).to_have_count(0)
    expect(funnel.locator(".map-funnel-how")).to_have_count(0)
    expect(page.locator(".map-legend .funnel-key")).to_have_count(0)
    expect(page.locator(".map-legend .key-ramp")).to_be_visible()
    tabs.nth(0).click()
    state = funnel.locator(".map-funnel-counts > div").nth(1).locator("dd")
    here = funnel.locator(".map-funnel-counts > div").first.locator("dd")

    def say(step):
        return f"{step['state']['shown']['p10']} to {step['state']['shown']['p90']}"

    expect(state).to_have_text(say(steps[0]))
    first = here.inner_text()
    last = len(steps) - 1
    tabs.nth(last).click()
    expect(tabs.nth(last)).to_have_attribute("aria-selected", "true")
    expect(state).to_have_text(say(steps[last]))
    expect(here).not_to_have_text(first)
    if steps[last]["unit"] != steps[last - 1]["unit"]:
        expect(funnel.locator(".map-funnel-unit")).to_contain_text("Scale changes: now")
    # Left / Right move between stages.
    tabs.nth(last).focus()
    page.keyboard.press("ArrowLeft")
    expect(tabs.nth(last - 1)).to_have_attribute("aria-selected", "true")
    expect(state).to_have_text(say(steps[last - 1]))
    legend = page.locator(".map-legend .funnel-key .key-title")
    expect(legend).to_contain_text(steps[last - 1]["words"])
    shoot(page, "desktop-map-funnel")
    assert watch.problems == []
    context.close()


SEEN_TEXTS_JS = """() => new Promise((done) => {
  const seen = new Map();
  const note = () => document.querySelectorAll('[data-count]').forEach((el, i) => {
    const key = el.dataset.count + '#' + i;
    if (!seen.has(key)) seen.set(key, new Set());
    seen.get(key).add(el.textContent);
  });
  const obs = new MutationObserver(note);
  obs.observe(document.body, { subtree: true, childList: true, characterData: true });
  const t0 = performance.now();
  const tick = () => { note(); if (performance.now() - t0 < 1500) requestAnimationFrame(tick);
    else { obs.disconnect(); done([...seen.values()].map((s) => [...s])); } };
  requestAnimationFrame(tick);
  window.__openBrief && window.__openBrief();
})"""


def test_numbers_fade_in_without_in_between_values(browser, base_url):
    """Brief numbers appear as the engine's final text, never counting through other values."""
    # The brief preview sits in How it works (the State results show no brief fold).
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    page.evaluate(
        "() => { window.__openBrief = () => document.querySelector("
        "'[data-testid=brief-fold] summary').click(); }"
    )
    seen = page.evaluate(SEEN_TEXTS_JS)
    assert seen, "no Brief numbers were drawn"
    for texts in seen:
        assert len([t for t in texts if t.strip()]) <= 1, texts
    assert watch.problems == []
    context.close()


def test_explanation_cards_equal_the_api(browser, base_url):
    """The confidence, plausibility, lever and implementation cards show the API's own lines."""
    context, page, watch = open_route(browser, base_url, "method", DESKTOP, query="v=1&s=TL&r=adu")
    wait_screen(page, "method")
    conf = api(base_url, "confidence/TL")
    card = page.get_by_test_id("confidence")
    expect(card).to_contain_text(conf["baseline_performance"]["sentence"], timeout=30000)
    page.goto(f"{base_url}#/reform/adu?v=1&s=TL&r=adu")
    wait_results(page)
    plaus = api(base_url, "plausibility/TL?r=adu")["reforms"]["adu"]
    if plaus.get("state") == "not_applicable":
        want = plaus["note"]
    else:
        want = plaus["measures"][0]["sentence"]
    expect(page.get_by_test_id("plausibility")).to_contain_text(want, timeout=60000)
    if plaus.get("state") != "not_applicable" and plaus["measures"][0]["observed"]:
        axis = plaus["measures"][0]["axis"]["shown"]  # the server's text, not browser rounding
        ends = page.get_by_test_id("plausibility").locator(".ec-strip-axis")
        expect(ends).to_contain_text(axis["lo"])
        expect(ends).to_contain_text(axis["hi"])
    lever = api(base_url, "lever/TL?r=adu")
    expect(page.get_by_test_id("lever")).to_contain_text(
        f"Binding factor: {lever['binding']['name']}.", timeout=60000
    )
    if (lever.get("grade") or {}).get("sentence"):
        why = page.get_by_test_id("lever").locator(".ec-chip-why")
        expect(why).to_have_text(lever["grade"]["sentence"])  # visible, not only a tooltip
        chip = page.get_by_test_id("lever").locator(".ec-chip")
        assert chip.get_attribute("aria-describedby") == why.get_attribute("id")
    for note in lever.get("notes") or []:  # the data notes, as the API wrote them
        expect(page.get_by_test_id("lever").locator(f'[data-note="{note["id"]}"]')).to_have_text(
            note["text"]
        )
    impl = api(base_url, "implementation/TL?r=adu")
    line = impl["none_text"] if not impl["rows"] else "Where each rule stands"
    expect(page.get_by_test_id("implementation").first).to_contain_text(line, timeout=30000)
    shoot(page, "desktop-explanation-cards")
    assert watch.problems == []
    context.close()


CARD_TARGETS_JS = """(card) => [...card.querySelectorAll('.ec-dot, .ec-seg-btn')].map((el) => {
    const r = el.getBoundingClientRect();
    const dot = el.matches('.ec-dot') ? getComputedStyle(el, '::before') : null;
    return { cls: el.className, w: r.width, h: r.height,
      dot: dot ? [parseFloat(dot.width), parseFloat(dot.height)] : null }; })"""


def test_plausibility_targets_are_44px_on_a_phone(browser, base_url):
    """On a phone, the plausibility card's tap targets are 44 px.

    Each observed-rate point and each unit button is a 44 px target; the drawn point stays
    12 px.
    """
    context, page, watch = open_route(
        browser, base_url, "reform", PHONE, query="v=1&s=TL&r=adu", is_mobile=True, has_touch=True
    )
    wait_results(page)
    plaus = api(base_url, "plausibility/TL?r=adu")["reforms"]["adu"]
    card = page.get_by_test_id("plausibility")
    measures = plaus.get("measures") or []
    if plaus.get("state") == "not_applicable" or not measures:
        pytest.skip("Testland has no plausibility strip for ADUs")
    if measures[0]["observed"]:
        expect(card.locator(".ec-dot").first).to_be_attached(timeout=60000)
    if len(measures) > 1:
        expect(card.locator(".ec-seg-btn").first).to_be_attached(timeout=60000)
    targets = card.evaluate(CARD_TARGETS_JS)
    assert targets, "no point or unit button drawn"
    small = [t for t in targets if t["w"] < 43.5 or t["h"] < 43.5]
    assert small == [], small
    for t in targets:
        if t["dot"]:
            assert t["dot"] == [12, 12], t  # the look is unchanged
    shoot(page, "phone-plausibility-targets")
    assert watch.problems == []
    context.close()


HEADINGS_JS = """(root) => [...root.querySelectorAll('h1, h2, h3, h4, h5, h6')]
  .filter((h) => !h.closest('[hidden]') && getComputedStyle(h).display !== 'none')
  .map((h) => ({ level: +h.tagName[1], text: h.textContent.trim(),
    card: h.closest('.ec-card')?.querySelector('.card-title')?.tagName || '',
    title: h.matches('.card-title') }))"""


def test_card_headings_are_unique_and_levelled(browser, base_url):
    """A county on the Answer with two reforms on: card headings are unique and levelled.

    Each "Is the rule in force?" card has its own heading, and the confidence card's inner
    headings sit one level below its title.
    """
    context, page, watch = open_route(
        browser, base_url, "#/place/99001", DESKTOP, query="v=1&s=TL&r=adu,fees"
    )
    wait_screen(page, "place")
    county_detail(page)
    expect(page.get_by_test_id("implementation")).to_have_count(2, timeout=30000)
    # These cards sit in the profile's one "More detail" fold.
    page.get_by_test_id("place-detail").locator("summary").first.click()
    expect(page.get_by_test_id("confidence").locator(".ec-signal-title").first).to_be_visible(
        timeout=30000
    )
    expect(page.get_by_test_id("implementation").locator(".status-line")).to_have_count(
        0, timeout=30000
    )
    heads = page.locator("[data-zone=right]").evaluate(HEADINGS_JS)
    texts = [h["text"] for h in heads]
    assert len(texts) == len(set(texts)), texts
    assert sum(t.startswith("Is the rule in force?") for t in texts) == 2, texts
    inner = [h for h in heads if h["card"] and not h["title"]]
    assert inner, heads
    for h in inner:
        assert h["level"] == int(h["card"][1]) + 1, h
    assert watch.problems == []
    context.close()


ZONE_OF_JS = """() => {
  const el = document.activeElement;
  const zones = [['skip', '.skip-link'], ['nav', '.site-bar'], ['notes', '.hud-top'],
    ['left', '[data-zone=left]'], ['map', '.map-canvas'], ['right', '[data-zone=right]'],
    ['legend', '.hud-legend'], ['camera', '.hud-camera'],
    ['chat', '.hud-chat']];
  const hit = zones.find(([, sel]) => el && el.closest(sel));
  return hit ? hit[0] : '';
}"""
# The notes over the map (`.hud-top`) hold no control on the live app, so Tab goes from the bar
# to the left panel. (The first-visit tour offer, when shown, is its own zone right after the
# bar; an automated browser gets no offer here: tests/e2e/test_maps_tabs_tour_a11y.py checks it.)
ZONE_ORDER = [
    "skip", "nav", "left", "map", "right", "legend", "camera", "chat",
]  # fmt: skip


def tab_until(page: Page, test: str, key: str = "Tab", limit: int = 120) -> None:
    """Press Tab (or Shift+Tab) until ``test`` (JS on ``el``, the focused element) holds."""
    for _ in range(limit):
        page.keyboard.press(key)
        if page.evaluate(f"(() => {{ const el = document.activeElement; return {test}; }})()"):
            return
    raise AssertionError(f"{key} never reached {test}")


def test_keyboard_path_through_the_zones_and_the_map_tools(browser, base_url):
    """Tab follows the screen: bar, left panel (and search), map, right panel, legend, camera, chat.

    Then the new map tools work by keys alone: the map steps through counties (and says which),
    3D and back (there is no year slider: the map has no year-by-year view), and the funnel's
    stage tabs and Play.
    """
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    page.locator(".skip-link").focus()
    seen = ["skip"]
    for _ in range(120):
        page.keyboard.press("Tab")
        zone = page.evaluate(ZONE_OF_JS)
        if zone != seen[-1]:
            seen.append(zone)
        if zone == "chat":
            break
    assert seen == ZONE_ORDER, seen
    # Shift+Tab walks the same zones backwards.
    back = ["chat"]
    for _ in range(120):
        page.keyboard.press("Shift+Tab")
        zone = page.evaluate(ZONE_OF_JS)
        if zone != back[-1]:
            back.append(zone)
        if zone == "skip":
            break
    assert back == ZONE_ORDER[::-1], back
    # The map: a visible ring inside the canvas, and Right steps to a county and names it.
    tab_until(page, "el.matches('.map-canvas canvas')")
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"
    page.keyboard.press("ArrowRight")
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    top = max(reply["counties"], key=lambda c: c["added"]["p50"])
    status = page.locator(".hud > p[role=status]")
    expect(status).to_contain_text(top["name"])
    shown = top["added"]["shown"]
    expect(status).to_contain_text(f"{shown['p10']} to {shown['p90']}")
    # 3D by keyboard, then back to 2D.
    three = camera(page).get_by_role("button", name="3D", exact=True)
    tab_until(page, "el.matches('.seg') && el.innerText.trim() === '3D'")
    page.keyboard.press("Enter")
    expect(three).to_have_attribute("aria-pressed", "true")
    page.wait_for_function(PITCH_AT_LEAST, arg=30, timeout=15000)
    tab_until(page, "el.matches('.seg') && el.innerText.trim() === '2D'", key="Shift+Tab")
    page.keyboard.press("Space")
    page.wait_for_function(PITCH_UNDER, arg=1, timeout=15000)
    # The Timeline is off at first: no time bar to reach (the old Over time switch is gone).
    expect(page.get_by_test_id("layer-years")).to_have_count(0)
    expect(page.get_by_test_id("layer-timeline")).not_to_be_checked()
    expect(page.locator('[data-zone="timebar"]')).to_have_count(0)
    expect_colour(page, "homes")
    # The funnel on the map: open the county from the map by keyboard, then its stages.
    tab_until(page, "el.matches('.map-canvas canvas')", key="Shift+Tab")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    # The county opens on the Answer; its funnel stages sit in its detail, shown at once.
    expect(page.locator("#county-title")).to_be_focused(timeout=30000)
    expect(page.get_by_test_id("county-answer").get_by_test_id("look-expand")).to_have_count(0)
    funnel = page.locator(".county-answer .map-funnel")
    expect(funnel).to_be_visible(timeout=30000)
    tabs = funnel.get_by_role("tab")
    tab_until(page, "el.closest('.map-funnel') && el.getAttribute('role') === 'tab'")
    # Focus lands on the shown tab ("N. Homes added", the last); Right wraps to step 1.
    page.keyboard.press("ArrowRight")
    expect(tabs.nth(0)).to_have_attribute("aria-selected", "true")
    fplay = funnel.locator(".map-funnel-play")
    tab_until(page, "el.matches('.map-funnel-play')", key="Shift+Tab")
    page.keyboard.press("Space")
    expect(fplay).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Space")
    expect(fplay).to_have_attribute("aria-pressed", "false")
    shoot(page, "desktop-keyboard-map-tools")
    assert watch.problems == []
    context.close()


SMALL_TARGETS_JS = """() => [...document.querySelectorAll(
    '.hud a[href], .hud button, .hud select, .hud input, .hud [role=tab], .hud summary')]
  .filter((el) => {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || el.disabled) return false;
    if (el.closest('[hidden], .visually-hidden')) return false;
    if (r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth) return false;
    // Inline text buttons (a glossary word, a number in a sentence) keep their line height.
    if (el.matches('.term, .num-btn, .link-btn, .about-sum')) return false;
    // Small controls drawn small on purpose, each with a centred press at least 32 px tall
    // (checked in test_a11y_controls.py::test_phone_small_controls_take_a_32px_press).
    if (el.matches('.grade-chip, .pv-toggle')) return false;
    if (el.closest('p, li > span')) return false;
    // A radio or check box inside its label: the whole label is the target.
    const lab = el.matches('input') && el.closest('label');
    const box = lab && lab.getBoundingClientRect();
    if (box && box.width >= 43.5 && box.height >= 43.5) return false;
    return r.width < 43.5 || r.height < 43.5;
  })
  .map((el) => { const r = el.getBoundingClientRect();
    const words = el.innerText.trim().slice(0, 30);
    return `${el.className} "${words}" ${r.width | 0}x${r.height | 0}`; })"""

SWITCHER_FITS_JS = """() => {
  const nav = document.querySelector('.result-tabs').getBoundingClientRect();
  return [...document.querySelectorAll('.result-tabs .result-tab')].filter((t) => {
    const r = t.getBoundingClientRect();
    const label = t.getBoundingClientRect();
    return r.left < nav.left - 1 || r.right > nav.right + 1 || label.right > r.right + 1; })
  .map((t) => t.innerText); }"""

SHEET_ZONE_JS = """() => { const s = document.querySelector('.hud-sheet').getBoundingClientRect();
  return { zone: 'sheet', l: s.left, t: s.top, r: s.right, b: s.bottom }; }"""

SIZES = {
    "phone-390": {"width": 390, "height": 844},
    "phone-360": {"width": 360, "height": 740},
    "laptop-1280": {"width": 1280, "height": 720},
    "laptop-1366": {"width": 1366, "height": 768},
}


@pytest.mark.parametrize("size", list(SIZES))
def test_no_overlaps_at_phone_and_laptop_sizes(browser, base_url, size):
    """No widget covers another, nothing scrolls sideways, and phone targets are 44 px."""
    vp = SIZES[size]
    phone = vp["width"] < 768
    extra = {"is_mobile": True, "has_touch": True} if phone else {}
    for route in ["state", "reform", "compare"]:
        context, page, watch = open_route(browser, base_url, route, vp, **extra)
        wait_screen(page, route)
        no_sideways_scroll(page, vp["width"])
        if phone:
            zones = no_overlaps(page, skip=("left", "right"))
            assert {"chat", "legend", "camera"} <= set(zones)
            # The sheet is clear of the widgets above it.
            sheet = page.evaluate(SHEET_ZONE_JS)
            for z in page.evaluate(ZONES_JS):
                if z["zone"] in ("chat", "legend", "camera"):
                    assert z["b"] <= sheet["t"] + 1, (z, sheet)
            assert page.evaluate(SMALL_TARGETS_JS) == [], route
            # Every screen's name shows whole: no tab is cut off at the switch's edge.
            assert page.evaluate(SWITCHER_FITS_JS) == [], route
        else:
            want = {"left", "right", "chat", "legend", "camera"}
            assert want <= set(no_overlaps(page))
        shoot(page, f"{size}-{route}")
        assert watch.problems == []
        context.close()


def test_phone_sheet_drags_open_and_closed(browser, base_url):
    """The sheet's handle follows a drag: up opens the sheet, down closes it; a tap toggles."""
    context, page, watch = open_route(
        browser, base_url, "state", PHONE, is_mobile=True, has_touch=True
    )
    wait_results(page)
    handle = page.locator(".sheet-handle")
    sheet = page.locator(".hud-sheet")
    low = sheet.bounding_box()["height"]
    box = handle.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y - 150, steps=8)
    assert sheet.bounding_box()["height"] > low + 100  # it follows the finger
    page.mouse.up()
    expect(handle).to_have_attribute("aria-expanded", "true")
    page.wait_for_timeout(600)
    assert sheet.bounding_box()["height"] > low + 150
    box = handle.bounding_box()
    page.mouse.move(x, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(x, box["y"] + 250, steps=8)
    page.mouse.up()
    expect(handle).to_have_attribute("aria-expanded", "false")
    handle.click()
    expect(handle).to_have_attribute("aria-expanded", "true")
    shoot(page, "phone-sheet-dragged")
    assert watch.problems == []
    context.close()
