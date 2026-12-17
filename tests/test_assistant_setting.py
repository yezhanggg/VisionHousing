"""The assistant setting: off serves and builds the product with no model-backed part.

Plain-language summary
----------------------
``VISIONHOUSING_ASSISTANT`` (or ``assistant:`` in ``assumptions/static_site.yaml``) turns the
optional assistant on or off (:mod:`visionhousing.ask.switch`). These tests check:

- how the setting is read (the variable wins, then the file, else on; a wrong word is an error);
- the server's address table: off has no assistant address, on has both (``POST /answer``,
  unused by the page now, is there either way);
- the web build: ``web/vite.config.js`` reads the same two places, and with the setting off the
  page's code never asks for the assistant and shows none of its entry points.

No browser and no build run here.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from tests.asgi_client import AsgiClient
from visionhousing.api import create_app
from visionhousing.ask import switch
from visionhousing.ask.switch import ENV, SwitchError, assistant_on, assistant_setting

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
API = "/api/v1"


# ------------------------------------------------------------------ reading the setting


def _site(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "static_site.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_variable_wins_over_the_file(tmp_path):
    site = _site(tmp_path, 'assistant: "on"\n')
    assert assistant_setting({ENV: "off"}, site) == "off"
    assert assistant_setting({ENV: " 0 "}, site) == "off"
    assert assistant_setting({ENV: "ON"}, _site(tmp_path, 'assistant: "off"\n')) == "on"


def test_file_key_then_default_on(tmp_path):
    assert assistant_setting({}, _site(tmp_path, 'assistant: "off"\n')) == "off"
    assert assistant_setting({}, _site(tmp_path, "assistant: off\n")) == "off"  # YAML reads False
    assert assistant_setting({}, _site(tmp_path, "assistant: on\n")) == "on"  # YAML reads True
    assert assistant_setting({}, _site(tmp_path, "other: 1\n")) == "on"
    assert assistant_setting({}, tmp_path / "missing.yaml") == "on"
    assert assistant_on({ENV: ""}, _site(tmp_path, "assistant: no\n")) is False


def test_a_wrong_word_is_an_error(tmp_path):
    with pytest.raises(SwitchError):
        assistant_setting({ENV: "maybe"}, tmp_path / "missing.yaml")
    with pytest.raises(SwitchError):
        assistant_setting({}, _site(tmp_path, 'assistant: "sometimes"\n'))


def test_the_shipped_file_keeps_the_setting_the_product_always_had():
    data = yaml.safe_load(switch.SITE_FILE.read_text(encoding="utf-8"))
    assert data[switch.KEY] == "on"
    # The tract-section choices the static exporter reads are still there.
    assert "static_sections" in data["tract_profiles"] and data["state_budget"]["mb"]


# ------------------------------------------------------------------ server address table


def _paths(app) -> set[str]:
    return {getattr(r, "path", "") for r in app.fastapi.routes}


def _app(tmp_path, monkeypatch, word):
    monkeypatch.setenv(ENV, word)
    return create_app(packs_dir=tmp_path / "packs", web_dir=tmp_path / ".no-web")


def test_off_adds_no_assistant_address(tmp_path, monkeypatch):
    app = _app(tmp_path, monkeypatch, "off")
    paths = _paths(app)
    model_backed = (f"{API}/ask", f"{API}/bill", f"{API}/ai-brief")
    assert not [p for p in paths if p.startswith(model_backed)]
    assert f"{API}/answer" in paths  # unused by the page now; still served
    assert f"{API}/run" in paths
    assert not hasattr(app.fastapi.state, "ask")
    client = AsgiClient(app)
    reply = client.get(f"{API}/ask/status")
    assert reply.status == 404 and reply.json()["error"] == "not_found"
    reply = client.post(f"{API}/ask", {"messages": [{"role": "user", "text": "hi"}]})
    assert reply.status == 404


def test_on_adds_both_assistant_addresses(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    app = _app(tmp_path, monkeypatch, "on")
    paths = _paths(app)
    assert {f"{API}/ask", f"{API}/ask/status", f"{API}/answer"} <= paths
    assert {f"{API}/bill/status", f"{API}/ai-brief/status", f"{API}/ai-brief"} <= paths
    reply = AsgiClient(app).get(f"{API}/ask/status")
    assert reply.status == 200 and reply.json()["available"] is False  # no key: still off


# ------------------------------------------------------------------ web build


def test_page_code_never_asks_or_shows_the_assistant_when_off():
    api = (WEB / "js" / "lib" / "api.js").read_text(encoding="utf-8")
    assert 'export const ASSISTANT_OFF = ENV.VITE_ASSISTANT === "off";' in api
    status = api[api.index("export async function askStatus") :]
    status = status[: status.index("\n}\n")]
    assert status.index("if (ASSISTANT_OFF) return") < status.index("fetch(")

    # Off, or a static build without the hosted function, the page cannot ask: no ask is sent.
    assert "export const CAN_ASK = !ASSISTANT_OFF && (!IS_STATIC || ASK_HOSTED);" in api
    send = api[api.index("export async function askChat") :]
    send = send[: send.index("\n}\n")]
    assert send.index("if (!CAN_ASK) return") < send.index("fetch(")

    chat = (WEB / "js" / "ui" / "ask-chat.js").read_text(encoding="utf-8")
    assert 'export const assistant = signal(CAN_ASK ? "pending" : "off");' in chat
    hook = chat[chat.index("export function useAssistant") :]
    hook = hook[: hook.index("\n}\n")]
    assert "if (!CAN_ASK || statusAsked) return;" in hook
    # The AI service notice shows only where an ask can be sent.
    notice = next(ln for ln in chat.splitlines() if 'data-testid="ask-chat-notice"' in ln)
    assert notice.lstrip().startswith("${CAN_ASK && html`")

    # The box is the chat and nothing else: no rule-based answers, no switch, no suggestions.
    box = (WEB / "js" / "ui" / "ask.js").read_text(encoding="utf-8")
    assert "<${ChatBody}" in box
    for gone in ("lib/answers.js", "answers.json", "Use the AI assistant", "fixed", "suggestions"):
        assert gone not in box and gone not in chat, gone


def _vite_setting(env: dict[str, str], site_text: str | None) -> str:
    node = shutil.which("node")
    if node is None or not (WEB / "node_modules" / "vite").is_dir():
        pytest.skip("node or web/node_modules not here")
    script = (
        "const m = await import(process.argv[1]);"
        "const [env, text] = JSON.parse(process.argv[2]);"
        "console.log(m.assistantSetting(env, text));"
    )
    out = subprocess.run(  # noqa: S603 (fixed command, no shell)
        [node, "--input-type=module", "-e", script, (WEB / "vite.config.js").as_uri(),
         json.dumps([env, site_text])],
        cwd=WEB, capture_output=True, text=True, timeout=60, check=True,
    )  # fmt: skip
    return out.stdout.strip()


def test_web_build_reads_the_same_setting_as_the_server(tmp_path):
    for env, text in (
        ({}, 'x: 1\nassistant: "off"\n'),
        ({}, "assistant: off  # comment\n"),
        ({"VISIONHOUSING_ASSISTANT": "off"}, 'assistant: "on"\n'),
        ({"VISIONHOUSING_ASSISTANT": "on"}, 'assistant: "off"\n'),
        ({}, "other: 1\n"),
    ):
        expected = assistant_setting(env, _site(tmp_path, text))
        assert _vite_setting(env, text) == expected, (env, text)
    shipped = switch.SITE_FILE.read_text(encoding="utf-8")
    assert _vite_setting({}, shipped) == "on"


def test_vite_config_sets_the_page_switch_for_every_build():
    config = (WEB / "vite.config.js").read_text(encoding="utf-8")
    assert "process.env.VITE_ASSISTANT ||= assistantSetting();" in config
    assert config.index("VITE_ASSISTANT ||=") < config.index("return config;")
