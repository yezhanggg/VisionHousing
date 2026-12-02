"""Tests for the AI draft of the hearing brief and story (``visionhousing.ask.brief``).

No test reaches the network or reads a key: the model is the scripted fake
(``visionhousing.ask.fake.FakeModel``) or the recorded-reply player with the fixture folder
``tests/fixtures/ai_brief``. Every run is on the made-up Testland state.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.asgi_client import AsgiClient
from visionhousing.api import create_app
from visionhousing.ask import routes as ask_routes
from visionhousing.ask.brief.check import check_draft, engine_tokens, number_tokens, sentences
from visionhousing.ask.brief.draft import (
    REPLAY_ENV,
    brief_facts,
    load_brief_settings,
    reply_schema,
    write_draft,
)
from visionhousing.ask.client import ModelError
from visionhousing.ask.fake import FakeModel
from visionhousing.engine import hashes

FIXTURES = Path(__file__).parent / "fixtures" / "ai_brief"
RECORDED = json.loads((FIXTURES / "TL_adu.json").read_text(encoding="utf-8"))
DRAFT = RECORDED["content"][0]["input"]
SCENARIO = {"state": "TL", "reforms": ["adu"], "overrides": {}, "preset": "central"}


@pytest.fixture(autouse=True)
def _no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv(REPLAY_ENV, raising=False)
    monkeypatch.delenv("VISIONHOUSING_ASSISTANT", raising=False)


@pytest.fixture(scope="module")
def tl_run():
    app = create_app()
    reply = AsgiClient(app).post(
        "/api/v1/run", json_body={"state": "TL", "reforms": ["adu"], "seed": 0, "drivers": True}
    )
    assert reply.status == 200
    return reply.json()


@pytest.fixture(scope="module")
def settings():
    return load_brief_settings()


def _client():
    return AsgiClient(create_app())


# ------------------------------------------------------------------ the number check


def test_number_tokens_read_digits_and_number_words():
    assert number_tokens("Between 1,370 and 5,100 homes (0.52%), five reforms, P10.") == [
        "1370",
        "5100",
        "0.52",
        "five",
    ]
    assert number_tokens("2027\u20132031") == ["2027", "2031"]


def test_sentences_split_at_full_stops_only():
    assert sentences("It adds 19 homes. The middle is 4.5. Done!") == [
        "It adds 19 homes.",
        "The middle is 4.5.",
        "Done!",
    ]


def test_the_check_removes_sentences_with_numbers_the_engine_did_not_write(tl_run, settings):
    facts = brief_facts(tl_run)
    allowed = engine_tokens(facts)
    out = check_draft(DRAFT, allowed, settings.limits).to_dict()
    removed = {r["text"]: r["unchecked"] for r in out["removed"]}
    assert removed == {
        "That is roughly 250 homes a year once the rule settles in.": ["250"],
        "Building costs double the effect of every other input.": ["double"],
    }
    kept = " ".join(p["text"] for s in out["brief"] for p in s["paragraphs"])
    kept += " " + " ".join(p["text"] for p in out["story"])
    assert "19 and 100" in kept and "47 units" in kept and "30.9%" in kept
    for token in number_tokens(kept):
        assert token in allowed
    assert out["counts"]["sentences_removed"] == 2
    assert out["counts"]["numbers_checked"] == len(number_tokens(kept))


def test_every_kept_number_is_text_of_the_fixed_rule_brief(tl_run, settings):
    """Engine output only: each allowed token appears in the fixed-rule brief's own words."""
    facts = brief_facts(tl_run)
    text = json.dumps(facts, ensure_ascii=False)
    out = check_draft(DRAFT, engine_tokens(facts), settings.limits)
    for sec in out.brief:
        for p in sec["paragraphs"]:
            for n in p["numbers"]:
                assert n in number_tokens(text)


def test_limits_cut_long_drafts(tl_run, settings):
    long = {
        "brief": [{"heading": "h", "paragraphs": ["Testland."] * 50}] * 50,
        "story": [{"title": "t", "text": "Testland."}] * 50,
    }
    out = check_draft(long, engine_tokens(brief_facts(tl_run)), settings.limits)
    assert len(out.brief) == settings.limits["max_sections"]
    assert len(out.brief[0]["paragraphs"]) == settings.limits["max_paragraphs"]
    assert len(out.story) == settings.limits["max_story_pages"]


def test_a_malformed_draft_gives_an_empty_draft_not_an_error(settings):
    out = check_draft({"brief": "no", "story": [1, None]}, frozenset(), settings.limits)
    assert out.brief == [] and out.story == []


# ------------------------------------------------------------------ the model request


def test_one_forced_request_with_a_closed_reply_form(tl_run, settings):
    fake = FakeModel([FakeModel.reply(RECORDED["content"])])
    draft = write_draft(fake, settings, brief_facts(tl_run))
    assert draft == DRAFT
    (req,) = fake.requests
    assert req["tool_choice"] == {"type": "tool", "name": "write_draft"}
    (tool,) = req["tools"]
    assert tool["input_schema"]["additionalProperties"] is False
    assert tool == reply_schema(settings)
    assert "Copy every number exactly" in req["system"][0]["text"]
    assert "19 and 100" in req["messages"][0]["content"]


def test_a_reply_that_does_not_fill_the_form_is_refused(tl_run, settings):
    fake = FakeModel([FakeModel.text("Here is a brief with 999 homes.")])
    with pytest.raises(ModelError):
        write_draft(fake, settings, brief_facts(tl_run))


# ------------------------------------------------------------------ the web addresses


def test_without_a_key_the_draft_is_off_and_says_why():
    c = _client()
    status = c.get("/api/v1/ai-brief/status").json()
    assert status["available"] is False and status["reason"] == "no_key"
    assert status["words"]["badge"] == "AI draft"
    reply = c.post("/api/v1/ai-brief", json_body=SCENARIO)
    assert reply.status == 503 and reply.json()["error"] == "ai_brief_unavailable"


def test_recorded_replies_run_end_to_end_without_a_key(monkeypatch, tl_run):
    monkeypatch.setenv(REPLAY_ENV, str(FIXTURES))
    c = _client()
    status = c.get("/api/v1/ai-brief/status").json()
    assert status["available"] is True and status["reason"] == "recorded"
    reply = c.post("/api/v1/ai-brief", json_body=SCENARIO)
    assert reply.status == 200, reply.text
    out = reply.json()
    assert out["mode"] == "recorded"
    assert out["counts"]["sentences_removed"] == 2
    assert out["run_id"].startswith("TL/adu/")
    allowed = engine_tokens(brief_facts(tl_run))
    for sec in out["brief"]:
        for p in sec["paragraphs"]:
            assert all(n in allowed for n in number_tokens(p["text"]))


def test_a_scenario_with_no_recording_is_a_plain_error(monkeypatch):
    monkeypatch.setenv(REPLAY_ENV, str(FIXTURES))
    reply = _client().post("/api/v1/ai-brief", json_body={**SCENARIO, "reforms": ["fees"]})
    assert reply.status == 502 and reply.json()["error"] == "bad_reply"


def test_a_test_model_in_the_app_writes_the_draft():
    app = create_app()
    ask_routes.use_model(app.fastapi, FakeModel([FakeModel.reply(RECORDED["content"])]))
    out = AsgiClient(app).post("/api/v1/ai-brief", json_body=SCENARIO).json()
    assert out["mode"] == "test_model" and len(out["story"]) == 3


def test_a_malformed_scenario_is_a_400():
    app = create_app()
    ask_routes.use_model(app.fastapi, FakeModel([FakeModel.reply(RECORDED["content"])]))
    reply = AsgiClient(app).post("/api/v1/ai-brief", json_body={"state": "Testland!"})
    assert reply.status == 400


def test_a_draft_counts_in_the_assistants_rate_limit():
    from visionhousing.ask.settings import load_settings

    app = create_app()
    ask_routes.use_model(app.fastapi, FakeModel([FakeModel.reply(RECORDED["content"])]))
    ask_routes.use_settings(app.fastapi, load_settings().with_changes(asks_per_window=1))
    c = AsgiClient(app)
    assert c.post("/api/v1/ai-brief", json_body=SCENARIO).status == 200
    second = c.post("/api/v1/ai-brief", json_body=SCENARIO)
    assert second.status == 429 and second.json()["error"] == "rate_limited"


def test_assistant_off_means_no_address(monkeypatch):
    monkeypatch.setenv("VISIONHOUSING_ASSISTANT", "off")
    monkeypatch.setenv(REPLAY_ENV, str(FIXTURES))
    c = _client()
    assert c.get("/api/v1/ai-brief/status").status == 404
    assert c.post("/api/v1/ai-brief", json_body=SCENARIO).status in (404, 405)


def test_feature_files_stay_outside_every_fingerprint():
    assert hashes.assumption_class("ask/ai_brief.yaml") == hashes.ASK
    files = [
        p.relative_to(hashes.PACKAGE_DIR).as_posix() for p in hashes._code_files(hashes.PACKAGE_DIR)
    ]
    assert files and not any(f.startswith("ask/") for f in files)
