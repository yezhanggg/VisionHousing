"""The hosted site's Ask function (/api/ask): the saved-file reader, the limits and the switches.

No test reaches the network or a real model: the model is a scripted :class:`FakeModel` or the
real client with a fake opener, and the run files come from a folder (a small one written
here, or the committed static-site files under web/public/data).
"""

from __future__ import annotations

import http.server
import importlib.util
import io
import json
import logging
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from visionhousing.ask import hosted
from visionhousing.ask.client import KEY_ENV
from visionhousing.ask.fake import FakeModel
from visionhousing.ask.hosted import HostedState, client_address, handle, status
from visionhousing.ask.saved_site import (
    LOCAL_LINE,
    SavedSiteCaller,
    SiteFiles,
    folder_reader,
    http_reader,
    safe_rel,
)
from visionhousing.ask.settings import load_hosted_settings, load_settings
from visionhousing.ask.tools.envelope import check_envelope
from visionhousing.ask.tools.registry import ToolContext, load_registry
from visionhousing.export_static import pack_json
from visionhousing.ledger.loader import ROOT

FAKE_KEY = "test-only-not-a-real-key-9Zp4"
"""A stand-in key value: the tests look for it in every reply and log line."""

SITE = ROOT / "web" / "public" / "data"

CTX = {"state": "PA", "reforms": ["adu"], "route": "reform", "param": "adu"}

RUN = {
    "state": "PA",
    "run_key": "baseline",
    "hashes": {"code": "c" * 64, "data": "d" * 64, "assumptions": "a" * 64},
    "seed": 0,
    "draws": 2000,
    "note": "saved baseline",
}


def _site(tmp_path: Path) -> Path:
    """A tiny saved site: one state, a baseline run (packed), a ledger and a place list."""
    root = tmp_path / "data"
    (root / "PA" / "runs").mkdir(parents=True)
    (root / "PA" / "places").mkdir()
    (root / "states.json").write_text(
        json.dumps({"states": [{"code": "PA", "name": "Pennsylvania", "thin": False}]})
    )
    (root / "reforms.json").write_text(
        json.dumps({"reforms": [{"key": "adu", "title": "ADUs", "kind": "benchmark"}]})
    )
    (root / "PA" / "index.json").write_text(
        json.dumps(
            {
                "seed": 0,
                "draws": 2000,
                "package": ["adu", "fees"],
                "runs": ["baseline", "adu"],
                "compare": ["baseline"],
            }
        )
    )
    packed = pack_json({"rows": [RUN, RUN, RUN], "one": RUN})
    (root / "PA" / "runs" / "baseline.json").write_text(json.dumps(packed))
    (root / "PA" / "ledger.json").write_text(
        json.dumps({"count": 2, "parameters": [{"id": "adu.take_up"}, {"id": "fees.cut"}]})
    )
    (root / "PA" / "places" / "counties.json").write_text(
        json.dumps({"places": [{"name": "Adams County", "geoid": "42001"}]})
    )
    return root


def _caller(root: Path) -> SavedSiteCaller:
    return SavedSiteCaller(SiteFiles(folder_reader(root)))


def _get(call, path, body=None, method=None):
    status_code, raw = call(method or ("POST" if body is not None else "GET"), path, body)
    return status_code, json.loads(raw)


# ------------------------------------------------------------------ the saved-file reader


def test_reader_answers_saved_files_unpacked(tmp_path):
    call = _caller(_site(tmp_path))
    code, body = _get(call, "/api/v1/states")
    assert code == 200 and body["states"][0]["code"] == "PA"
    code, run = _get(call, "/api/v1/run", {"state": "PA", "reforms": [], "overrides": {}})
    assert code == 200 and run == {"rows": [RUN, RUN, RUN], "one": RUN}
    code, led = _get(call, "/api/v1/ledger?state=PA&q=take_up")
    assert code == 200 and [p["id"] for p in led["parameters"]] == ["adu.take_up"]
    code, places = _get(call, "/api/v1/places/PA?q=adams&level=county&limit=10")
    assert code == 200 and places["places"][0]["geoid"] == "42001"
    code, scen = _get(call, "/api/v1/scenarios")
    assert code == 200 and scen["scenarios"] == [
        {"id": "adu", "title": "ADUs", "kind": "benchmark"}
    ]


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("POST", "/api/v1/run", {"state": "PA", "reforms": ["adu", "fees", "tod"]}),
        ("POST", "/api/v1/run", {"state": "PA", "reforms": [], "overrides": {"adu.x": "h"}}),
        ("POST", "/api/v1/run", {"state": "PA", "reforms": [], "preset": "high"}),
        ("POST", "/api/v1/run", {"state": "PA", "reforms": [], "seed": 7}),
        ("POST", "/api/v1/compare", {"state": "PA", "scenarios": [{}]}),
        ("GET", "/api/v1/trace/PA?r=adu&id=x", None),
        ("GET", "/api/v1/reproduce?id=PA:adu:x", None),
        ("GET", "/api/v1/states/PA/counties/42001?v=1&s=PA&a=adu.x~h", None),
        ("GET", "/api/v1/reforms/..%2F..%2Fsecret", None),
        ("GET", "/elsewhere/states", None),
        ("DELETE", "/api/v1/states", None),
    ],
)
def test_reader_says_local_app_for_what_the_site_does_not_hold(tmp_path, method, path, body):
    code, reply = _get(_caller(_site(tmp_path)), path, body, method)
    assert code == 404
    assert reply["message"] == LOCAL_LINE or "not on this site" in reply["message"]


def test_reader_never_leaves_its_folder(tmp_path):
    root = _site(tmp_path)
    (tmp_path / "secret.json").write_text("{}")
    read = folder_reader(root)
    assert read("../secret.json") is None
    assert read("/etc/hosts") is None
    assert not safe_rel("PA/../../secret.json") and safe_rel("PA/runs/adu.json")


def test_http_reader_needs_https_and_maps_404(tmp_path):
    with pytest.raises(ValueError):
        http_reader("http://example.org/data")

    class Opener:
        def __init__(self):
            self.urls = []

        def open(self, request, timeout=None):
            self.urls.append(request.full_url)
            if request.full_url.endswith("missing.json"):
                raise urllib.error.HTTPError(request.full_url, 404, "nf", {}, io.BytesIO(b""))
            return io.BytesIO(b'{"ok": 1}')

    opener = Opener()
    read = http_reader("https://site.example/data", opener=opener)
    assert read("states.json") == b'{"ok": 1}'
    assert read("missing.json") is None
    assert read("../x.json") is None
    assert opener.urls == [
        "https://site.example/data/states.json",
        "https://site.example/data/missing.json",
    ]


def test_file_cache_reads_each_file_once(tmp_path):
    root = _site(tmp_path)
    seen = []
    base = folder_reader(root)
    files = SiteFiles(lambda rel: seen.append(rel) or base(rel))
    call = SavedSiteCaller(files)
    for _ in range(3):
        call("GET", "/api/v1/states", None)
    assert seen == ["states.json"]


@pytest.mark.skipif(not (SITE / "PA" / "index.json").is_file(), reason="no saved PA files")
def test_every_tool_gives_a_valid_result_over_the_committed_site():
    """Each tool runs over the static site's own files and returns a checked result."""
    settings, _ = load_hosted_settings()
    tc = ToolContext(
        call=_caller(SITE),
        api="/api/v1",
        context={**CTX, "overrides": {}, "preset": "central", "county": ""},
        settings=settings,
    )
    registry = load_registry()
    results = {}
    for name in registry.names():
        args = {"reform": "adu"} if name not in ("search_docs",) else {"query": "baseline"}
        _, env = registry.run(name, args, tc)
        assert check_envelope(env) == [], name
        results[name] = env["status"]
    for name in ("get_reform_result", "get_baseline", "get_drivers", "list_states_and_reforms"):
        assert results[name] == "ok", name


# ------------------------------------------------------------------ the function


def _state(tmp_path, model=None, **changes) -> HostedState:
    settings, limits = load_hosted_settings()
    state = HostedState.from_settings(settings.with_changes(**changes), limits)
    state.files = SiteFiles(folder_reader(_site(tmp_path)))
    state.model = model
    return state


ENV_ON = {"ASK_LIVE": "on", "VISIONHOUSING_ASSISTANT": "on"}


def _ask(state, question="How many homes does the baseline add?", env=None, ip="203.0.113.9"):
    body = json.dumps({"messages": [{"role": "user", "text": question}], "context": CTX}).encode()
    return handle("POST", {"x-vercel-forwarded-for": ip}, body, state, env or ENV_ON)


def test_settings_use_the_hosted_block():
    base = load_settings()
    s, limits = load_hosted_settings()
    assert s.model == "claude-sonnet-5-5"
    assert s.system == base.system and s.messages == base.messages
    assert s.max_rounds <= base.max_rounds and s.max_output_tokens <= base.max_output_tokens
    assert (s.asks_per_window, s.window_seconds) == (10, 600.0)
    assert limits.max_body_bytes > s.max_question_chars


def test_one_ask_runs_the_same_loop_and_tools(tmp_path):
    fake = FakeModel([FakeModel.tool("get_baseline", {}), FakeModel.text("An AI answer.")])
    state = _state(tmp_path, fake)
    code, reply, _ = _ask(state)
    assert code == 200 and reply["answer"] == "An AI answer."
    assert [s["tool"] for s in reply["steps"]] == ["get_baseline"]
    first = fake.requests[0]
    assert first["model"] == "fake-model"
    assert first["system"][0]["text"] == load_settings().system
    assert "State: Pennsylvania (PA)" in first["system"][1]["text"]
    assert first["max_tokens"] == state.settings.max_output_tokens
    assert {t["name"] for t in first["tools"]} == set(load_registry().names())


def test_status_and_kill_switch(tmp_path, monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    state = _state(tmp_path)
    assert status(state, ENV_ON) == {
        "available": True,
        "model": "claude-sonnet-5-5",
        "reason": None,
    }
    for env in ({"ASK_LIVE": "off"}, {"ASK_LIVE": "0"}, {"VISIONHOUSING_ASSISTANT": "off"}):
        assert status(state, env)["reason"] == "off"
        code, reply, _ = _ask(state, env=env)
        assert code == 503 and reply["error"] == "ask_unavailable"
        assert reply["message"] == state.settings.message("hosted_off")
    monkeypatch.delenv(KEY_ENV)
    assert status(state, ENV_ON)["reason"] == "no_key"
    code, reply, _ = _ask(state)
    assert code == 503 and reply["error"] == "ask_unavailable"


def test_no_data_address_means_off(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    settings, limits = load_hosted_settings()
    state = HostedState.from_settings(settings, limits)
    assert status(state, ENV_ON)["reason"] == "no_data"
    on = {**ENV_ON, "VERCEL_PROJECT_PRODUCTION_URL": "visionhousing.example.app"}
    assert status(state, on)["available"] is True
    bad = {**ENV_ON, "VERCEL_PROJECT_PRODUCTION_URL": "evil.example/x?y"}
    assert status(state, bad)["reason"] == "no_data"
    assert status(state, {**ENV_ON, "ASK_DATA_ORIGIN": "http://plain.example"})["reason"] == (
        "no_data"
    )


def test_rate_limit_per_visitor(tmp_path):
    state = _state(tmp_path, FakeModel([FakeModel.text("ok")]), asks_per_window=2)
    assert _ask(state)[0] == 200
    assert _ask(state)[0] == 200
    code, reply, headers = _ask(state)
    assert code == 429 and reply["error"] == "rate_limited" and int(headers["Retry-After"]) > 0
    assert _ask(state, ip="198.51.100.4")[0] == 200


def test_daily_cap(tmp_path):
    state = _state(tmp_path, FakeModel([FakeModel.text("ok")]), daily_model_requests=1)
    assert _ask(state)[0] == 200
    code, reply, headers = _ask(state, ip="198.51.100.5")
    assert code == 429 and reply["error"] == "daily_cap" and "Retry-After" in headers


def test_busy_when_all_slots_are_taken(tmp_path):
    state = _state(tmp_path, FakeModel([FakeModel.text("ok")]))
    state.running = threading.BoundedSemaphore(1)
    state.running.acquire()
    code, reply, _ = _ask(state)
    assert code == 429 and reply["error"] == "busy"


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        json.dumps({"messages": [{"role": "user", "text": "x" * 501}], "context": CTX}).encode(),
        json.dumps(
            {"messages": [{"role": "user", "text": "hi"}], "context": {"state": "P1"}}
        ).encode(),
        json.dumps({"messages": [], "context": CTX}).encode(),
        b"\xff\xfe",
    ],
)
def test_bad_requests_are_400(tmp_path, body):
    state = _state(tmp_path, FakeModel([FakeModel.text("ok")]))
    code, reply, _ = handle("POST", {}, body, state, ENV_ON)
    assert code == 400 and reply["error"] == "invalid_request"
    assert state.model.requests == []


def test_too_large_and_wrong_method(tmp_path):
    state = _state(tmp_path, FakeModel([FakeModel.text("ok")]))
    big = b"{" + b" " * state.limits.max_body_bytes + b"}"
    assert handle("POST", {}, big, state, ENV_ON)[0] == 413
    assert handle("PUT", {}, b"", state, ENV_ON)[0] == 405


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Opener:
    """Answers like the model service, from a list; records each request (no network)."""

    def __init__(self, answers):
        self.answers, self.requests = list(answers), []

    def open(self, request, timeout=None):
        self.requests.append(request)
        code, body = self.answers.pop(0)
        raw = json.dumps(body).encode()
        if code != 200:
            raise urllib.error.HTTPError(request.full_url, code, "err", {}, io.BytesIO(raw))
        return _Resp(raw)


def test_real_client_with_a_mocked_service_never_echoes_the_key(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    caplog.set_level(logging.DEBUG)
    state = _state(tmp_path)
    reply = {
        "model": "claude-sonnet-5-5",
        "stop_reason": "end_turn",
        "content": [{"type": "text", "text": "From the saved run."}],
        "usage": {"input_tokens": 3, "output_tokens": 2},
    }
    state.opener = _Opener([(200, reply)])
    code, body, headers = _ask(state)
    assert code == 200 and body["answer"] == "From the saved run."
    sent = state.opener.requests[0]
    assert sent.full_url == "https://api.anthropic.com/v1/messages"
    assert json.loads(sent.data)["model"] == "claude-sonnet-5-5"
    assert sent.get_header("X-api-key") == FAKE_KEY  # only in the outgoing header
    # The service fails, echoing the key back: the reply and the log hold neither.
    state.opener = _Opener([(401, {"error": {"type": "authentication_error", "key": FAKE_KEY}})])
    code, body, headers = _ask(state, ip="198.51.100.7")
    assert code == 503 and body == {
        "error": "ask_failed",
        "message": state.settings.message("failed"),
    }
    text = json.dumps(body) + json.dumps(headers) + caplog.text
    assert FAKE_KEY not in text
    assert "How many homes" not in caplog.text  # the question is never logged


def test_unexpected_failure_is_a_fixed_reply(tmp_path, monkeypatch):
    def boom(request):
        raise RuntimeError(f"leak {FAKE_KEY}")

    state = _state(tmp_path, FakeModel(boom))
    code, reply, _ = _ask(state)
    assert code == 503 and reply["error"] == "ask_failed" and FAKE_KEY not in json.dumps(reply)


def test_client_address_prefers_the_hosts_header():
    assert client_address({"X-Vercel-Forwarded-For": "1.2.3.4", "x-forwarded-for": "9.9.9.9"}) == (
        "1.2.3.4"
    )
    assert client_address({"x-forwarded-for": "5.6.7.8, 10.0.0.1"}) == "5.6.7.8"
    assert client_address({}) == "unknown"


# ------------------------------------------------------------------ the entry file


def _entry():
    spec = importlib.util.spec_from_file_location("hosted_entry", ROOT / "api" / "ask.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_entry_file_serves_status_and_ask(tmp_path, monkeypatch):
    """api/ask.py wires the standard library's handler to :func:`hosted.handle`."""
    entry = _entry()
    state = _state(tmp_path, FakeModel([FakeModel.text("ok")]))
    monkeypatch.setattr(entry, "_STATE", state)
    monkeypatch.setenv("ASK_LIVE", "on")
    monkeypatch.setenv("VISIONHOUSING_ASSISTANT", "on")

    server = http.server.HTTPServer(("127.0.0.1", 0), entry.handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}/api/ask"
    try:
        with urllib.request.urlopen(base) as resp:
            assert resp.status == 200 and resp.headers["cache-control"] == "no-store"
            assert json.loads(resp.read())["available"] is True
        payload = json.dumps({"messages": [{"role": "user", "text": "hi"}], "context": CTX})
        req = urllib.request.Request(
            base, data=payload.encode(), headers={"content-type": "application/json"}
        )
        with urllib.request.urlopen(req) as resp:  # noqa: S310 - local test server
            assert json.loads(resp.read())["answer"] == "ok"
    finally:
        server.shutdown()
        server.server_close()


def test_function_imports_no_web_server():
    """The hosted path loads neither the web framework's server nor the local app."""
    code = (
        "import sys; sys.path.insert(0, 'src');"
        "import visionhousing.ask.hosted, visionhousing.ask.saved_site;"
        "bad = [m for m in ('uvicorn', 'visionhousing.api.app') if m in sys.modules];"
        "print(','.join(bad))"
    )
    out = subprocess.run(  # noqa: S603 - this Python, a fixed snippet
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == ""


def test_hosted_module_names_the_switches():
    assert hosted.KILL_ENV == "ASK_LIVE"
    assert hosted.API == "/api/v1"


# ------------------------------------------------------------------ host settings and the page


def test_the_function_bundle_keeps_every_document_the_search_reads():
    """The hosted assistant searches the same documents as the local one: none is left out."""
    import fnmatch

    from visionhousing.ask import docs_search as ds

    cfg = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    left_out = cfg["functions"]["api/ask.py"]["excludeFiles"].strip("{}").split(",")
    files = ds.corpus_files(ROOT, ds.load_search_settings().include)
    assert "docs/USER_GUIDE.md" in files and "README.md" in files
    for rel in files:
        assert not any(fnmatch.fnmatchcase(rel, pat) for pat in left_out), rel
    for rel in ("assumptions/ask/docs_search.yaml", "src/visionhousing/ask/docs_search.py"):
        assert not any(fnmatch.fnmatchcase(rel, pat) for pat in left_out), rel


def test_vercel_runs_the_function_on_the_same_address():
    cfg = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    fn = cfg["functions"]["api/ask.py"]
    settings, _ = load_hosted_settings()
    assert fn["maxDuration"] >= settings.max_rounds * settings.timeout_seconds
    left_out = fn["excludeFiles"]
    for needed in ("src/", "assumptions/", "docs/", "README.md"):
        assert needed not in left_out, needed
    every = next(h for h in cfg["headers"] if h["source"] == "/(.*)")
    csp = next(h["value"] for h in every["headers"] if h["key"] == "Content-Security-Policy")
    connect = next(p for p in csp.split(";") if p.strip().startswith("connect-src"))
    assert "'self'" in connect and "anthropic" not in csp


def test_the_key_never_reaches_the_page():
    """No page file names the key; the build passes only VITE_ settings, none of them a key."""
    web = ROOT / "web"
    for path in [web / "vite.config.js", *sorted((web / "js").rglob("*.js"))]:
        text = path.read_text(encoding="utf-8")
        assert "ANTHROPIC" not in text and "x-api-key" not in text.lower(), path
    api = (web / "js" / "lib" / "api.js").read_text(encoding="utf-8")
    assert (
        'export const ASK_HOSTED = IS_STATIC && !ASSISTANT_OFF && ENV.VITE_ASK_HOSTED === "on";'
        in api
    )


def _node(script: str, *args: str) -> str:
    import shutil

    node = shutil.which("node")
    if node is None or not (ROOT / "web" / "node_modules" / "vite").is_dir():
        pytest.skip("node or web/node_modules not here")
    out = subprocess.run(  # noqa: S603 - fixed command, no shell
        [node, "--input-type=module", "-e", script, *args],
        cwd=ROOT / "web",
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return out.stdout.strip()


@pytest.mark.parametrize(
    "env,mode,expected",
    [
        ({}, "static", "on"),  # the shipped static_site.yaml says hosted_ask: "on"
        ({"VISIONHOUSING_HOSTED_ASK": "off"}, "static", "off"),
        ({"VISIONHOUSING_ASSISTANT": "off"}, "static", "off"),  # assistant off wins
        ({"VISIONHOUSING_ASSISTANT": "off", "VISIONHOUSING_HOSTED_ASK": "on"}, "static", "off"),
        ({}, "production", "off"),  # the live app never asks /api/ask
    ],
)
def test_vite_sets_the_hosted_switch(env, mode, expected):
    script = (
        "for (const k of ['VITE_ASSISTANT','VITE_ASK_HOSTED','VITE_DATA_MODE',"
        "'VISIONHOUSING_ASSISTANT','VISIONHOUSING_HOSTED_ASK']) delete process.env[k];"
        "Object.assign(process.env, JSON.parse(process.argv[2]));"
        "const m = await import(process.argv[1]);"
        "m.default({ mode: process.argv[3], command: 'build' });"
        "console.log(process.env.VITE_ASK_HOSTED);"
    )
    config = (ROOT / "web" / "vite.config.js").as_uri()
    assert _node(script, config, json.dumps(env), mode) == expected


def test_hosted_setting_reads_the_site_file_like_the_assistant_setting():
    script = (
        "const m = await import(process.argv[1]);"
        "const cases = JSON.parse(process.argv[2]);"
        "console.log(JSON.stringify(cases.map(([e, t]) => m.hostedAskSetting(e, t))));"
    )
    cases = [
        [{}, 'hosted_ask: "on"\n'],
        [{}, "hosted_ask: off  # note\n"],
        [{}, "assistant: on\n"],
        [{"VISIONHOUSING_HOSTED_ASK": "off"}, 'hosted_ask: "on"\n'],
        [{"VISIONHOUSING_HOSTED_ASK": "yes"}, 'hosted_ask: "off"\n'],
    ]
    out = _node(script, (ROOT / "web" / "vite.config.js").as_uri(), json.dumps(cases))
    assert json.loads(out) == ["on", "off", "off", "off", "on"]
