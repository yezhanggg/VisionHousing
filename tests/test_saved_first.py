"""The local app's saved replies (web/js/lib/api.js, "Saved results in the local app").

The live page reads a saved default run instead of waiting for the engine only when the reply
is exactly the server's. These checks run the page's own functions in Node against the
server's own replies on Testland:

- a reform alone is saved with its top drivers; `withoutDrivers` turns that reply into
  exactly the server's reply without drivers, for every benchmark reform and a state bill;
- `savedRun` picks a saved run only for the default seed and draws, no changed assumptions,
  the typical housing cycle, a saved key, the same explanation setting and drivers the file
  holds (or drivers off, shown as above); anything else asks the server;
- `sameEngine` holds only when code, data and assumptions fingerprints are all given and equal;
- end to end (`api.map` against a fake server): a saved reply is read only when the state is
  exported and the hashes in the server's own summary (an address every server has) equal the
  saved summary's; then the server is not asked for the map at all, and the summary is asked
  once per page, shared with the screens.

Needs Node on the PATH (the web build needs it anyway); no browser.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.asgi_client import AsgiClient
from visionhousing.api import create_app

ROOT = Path(__file__).resolve().parents[1]
NODE_SCRIPT = ROOT / "tests" / "js" / "saved_first.mjs"
API = "/api/v1"
DRAWS = 200
BENCH = ["adu", "missing_middle", "tod", "parking", "fees"]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    return AsgiClient(create_app(packs_dir=tmp_path_factory.mktemp("packs")))


def run(client, reforms, *, drivers=False, explain=True):
    body = {"state": "TL", "reforms": reforms, "overrides": {}, "seed": 0, "draws": DRAWS,
            "explain": explain, "drivers": drivers}  # fmt: skip
    reply = client.post(f"{API}/run", body)
    assert reply.status == 200, reply.text[:300]
    return reply.json()


def node(payload: dict) -> dict:
    exe = shutil.which("node")
    assert exe, "node not found: install Node 22.12+ and run make setup"
    done = subprocess.run(  # noqa: S603 (fixed command)
        [exe, str(NODE_SCRIPT)],
        input=json.dumps(payload), capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.fixture(scope="module")
def replies(client):
    keys = [*BENCH, "pa_hb2186"]
    with_drivers = {k: run(client, [k], drivers=True) for k in keys}
    without = {k: run(client, [k]) for k in keys}
    return with_drivers, without


def test_a_saved_run_without_its_drivers_is_the_servers_reply(replies):
    with_drivers, without = replies
    keys = list(with_drivers)
    out = node({"pairs": [[with_drivers[k], without[k]] for k in keys], "index": {},
                "bodies": [], "saved": {}, "hashes": []})  # fmt: skip
    for k, got in zip(keys, out["stripped"], strict=True):
        assert with_drivers[k] != without[k], k  # the saved file holds more
        assert got == without[k], k


def test_a_saved_run_is_picked_only_when_it_is_the_exact_reply(client, replies):
    with_drivers, without = replies
    package = run(client, BENCH)
    index = {"seed": 0, "draws": DRAWS, "package": BENCH,
             "runs": ["baseline", *BENCH, "package"], "extra_runs": ["pa_hb2186"],
             "explanations": True, "drivers": True}  # fmt: skip
    base = {"state": "TL", "reforms": ["adu"], "overrides": {}, "seed": 0}
    pkg = {**base, "reforms": BENCH}
    cases = [
        ({**base, "explain": True, "drivers": False}, without["adu"]),
        ({**base, "explain": True, "drivers": True}, with_drivers["adu"]),
        ({**base, "reforms": ["pa_hb2186"], "explain": True}, without["pa_hb2186"]),
        ({**pkg, "explain": True, "drivers": False}, package),
        ({**pkg, "explain": True, "drivers": True}, None),  # the package is saved without drivers
        ({**base, "overrides": {"adu.takeup": "h"}, "explain": True}, None),
        ({**base, "preset": "low", "explain": True}, None),
        ({**base, "reforms": ["adu", "fees"], "explain": True}, None),  # not saved
        ({**base, "market": "choice", "explain": True}, None),
        ({**base, "explain": False}, None),  # the saved runs carry the explanation
        ({**base, "seed": 1, "explain": True}, None),
        ({**base, "draws": DRAWS + 1, "explain": True}, None),
    ]
    out = node({"pairs": [], "index": index, "bodies": [b for b, _ in cases],
                "saved": {"adu": with_drivers["adu"], "pa_hb2186": with_drivers["pa_hb2186"],
                          "package": package},
                "hashes": []})  # fmt: skip
    for (body, want), got in zip(cases, out["picked"], strict=True):
        assert got == want, body


def test_same_engine_needs_all_three_fingerprints_equal():
    h = {"code": "c1", "data": "d1", "assumptions": "a1"}
    pairs = [
        [h, dict(h)],
        [h, {**h, "data": "d2"}],
        [h, {**h, "code": "c2"}],
        [h, {**h, "assumptions": "a2"}],
        [h, {"code": "c1", "data": "d1"}],
        [{**h, "code": ""}, {**h, "code": ""}],
        [h, None],
    ]
    out = node({"pairs": [], "index": {}, "bodies": [], "saved": {}, "hashes": pairs})
    assert out["same"] == [True, False, False, False, False, False, False]


def test_the_live_client_reads_a_saved_reply_only_from_the_same_engine():
    h = {"code": "c1", "data": "d1", "assumptions": "a1"}
    adu = {"state": "PA", "reforms": ["adu"], "overrides": {}}
    changed = {**adu, "overrides": {"adu.takeup": "h"}}
    gates = [
        {"listed": ["PA"], "summary": h, "saved": h, "sc": adu},
        {"listed": ["PA"], "summary": {**h, "code": "c2"}, "saved": h, "sc": adu},
        {"listed": ["PA"], "summary": {**h, "data": "d2"}, "saved": h, "sc": adu},
        {"listed": ["PA"], "summary": {**h, "assumptions": "a2"}, "saved": h, "sc": adu},
        {"listed": ["MA"], "summary": h, "saved": h, "sc": adu},
        {"listed": ["PA"], "summary": h, "saved": h, "sc": changed},
        {"listed": ["PA"], "summary": h, "saved": h, "sc": {**adu, "preset": "low"}},
        {"listed": ["PA"], "summary": h, "saved": h, "sc": {**adu, "reforms": ["adu", "parking"]}},
    ]
    out = node({"pairs": [], "index": {}, "bodies": [], "saved": {}, "hashes": [],
                "gates": gates})["gates"]  # fmt: skip
    froms = [g["reply"]["from"] for g in out]
    assert froms == ["saved", "server", "server", "server", "server", "server", "server", "server"]
    asks_map = ["/api/v1/states/PA/map?" in " ".join(g["asked"]) for g in out]
    assert asks_map == [False, True, True, True, True, True, True, True]
    for g in out:
        # Only addresses the server already has: no new one is ever asked for.
        assert not any("/hashes" in u for u in g["asked"]), g["asked"]
        # The check rides on the screens' own summary: one ask per page, the server's reply.
        assert [u for u in g["asked"] if u == "/api/v1/states/PA/summary"] == [
            "/api/v1/states/PA/summary"
        ], g["asked"]
        assert g["summary"]["hashes"] in [x["summary"] for x in gates]
    # A state the export does not hold costs one small file read and nothing more.
    assert not any("/data/PA/" in u for u in out[4]["asked"])


def test_an_unsaved_reply_never_waits_for_the_check_and_a_saved_one_does_not_race():
    """The server's summary takes 1.5 s here (a baseline run on a fresh server)."""
    h = {"code": "c1", "data": "d1", "assumptions": "a1"}
    adu = {"state": "PA", "reforms": ["adu"], "overrides": {}}
    gates = [
        {"listed": ["PA"], "summary": h, "saved": h, "sc": adu, "delay": 1500},
        {"listed": ["PA"], "summary": h, "saved": h, "delay": 1500,
         "sc": {**adu, "reforms": ["adu", "parking"]}},
        {"listed": ["PA"], "summary": {**h, "code": "c2"}, "saved": h, "sc": adu, "delay": 1500},
    ]  # fmt: skip
    out = node({"pairs": [], "index": {}, "bodies": [], "saved": {}, "hashes": [],
                "gates": gates})["gates"]  # fmt: skip
    saved, unsaved, other = out
    # Saved and the same engine: read from the file once the check is in; the server is not
    # asked for the map (no extra run started while the check waits).
    assert saved["reply"] == {"from": "saved"}
    assert not any("/api/v1/states/PA/map?" in u for u in saved["asked"])
    # Not saved: asked at once, long before the summary answers.
    when = dict(zip(unsaved["asked"], unsaved["at"], strict=True))
    asked_map = next(t for u, t in when.items() if "/api/v1/states/PA/map?" in u)
    assert unsaved["reply"] == {"from": "server"}
    assert asked_map < 1000, when
    # Saved but another engine: the server's reply, asked once the check says so.
    assert other["reply"] == {"from": "server"}
