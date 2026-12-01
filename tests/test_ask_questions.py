"""The Ask assistant's question files: every spec is valid, and every spec resolves on Testland.

No model is involved: each question's truth calls run against Testland through the real tool
registry, and every fact path must lead to a value.
"""

from __future__ import annotations

import json
from collections import Counter

import pytest

from visionhousing.api import create_app
from visionhousing.ask.eval.resolve import resolve_facts, run_calls
from visionhousing.ask.eval.spec import PLAN_TOOLS, expand, load_eval_words, load_specs
from visionhousing.ask.routes import check_context
from visionhousing.ask.settings import load_settings
from visionhousing.ask.tools.registry import ToolContext, load_registry

WORDS = load_eval_words()
SPECS = load_specs(words=WORDS)
REGISTRY = load_registry()

PENDING_TOOLS = frozenset(PLAN_TOOLS) - frozenset(REGISTRY.tools) - frozenset(REGISTRY.missing)
"""Planned tools that have no words and no executor in this tree yet.

Once the tool modules land, this set is empty and every question below must resolve; a tool
that is described but has no executor (``REGISTRY.missing``) fails the test.
"""

WAITING: dict[str, str] = {}
"""Questions that cannot resolve on Testland yet, and what they wait for.

The test below fails as soon as one of these resolves, so the list is emptied as the gaps
close.
"""


def test_the_set_is_large_and_covers_every_category():
    per = Counter(s["category"] for s in SPECS)
    assert set(per) == set(WORDS.categories)
    assert all(n >= 8 for n in per.values()), per
    assert 120 <= len(SPECS) <= 160


def test_specs_match_the_registered_tool_schemas():
    schemas = {name: t.input_schema for name, t in REGISTRY.tools.items()}
    schemas.update({name: {"properties": {}} for name in PENDING_TOOLS})
    known = {**schemas}
    # pending tools: only their names are known, so their inputs are not checked here
    problems = []
    from visionhousing.ask.eval.spec import check_spec

    for spec in SPECS:
        for p in check_spec(spec, words=WORDS, tools=known):
            if not any(f": {t} has no input" in p for t in PENDING_TOOLS):
                problems.append(p)
    assert problems == []


def test_every_spec_tool_is_planned_or_registered():
    used = set()
    for spec in SPECS:
        used |= {c["tool"] for c in spec.get("calls") or []}
        for item in spec["tools_required"]:
            used |= set(item if isinstance(item, list) else [item])
    assert used <= set(PLAN_TOOLS)
    assert not REGISTRY.missing, f"described tools without an executor: {REGISTRY.missing}"


def test_live_and_dry_instances_have_unique_ids():
    for dry in (False, True):
        ids = [i.instance_id for i in expand(SPECS, words=WORDS, dry=dry)]
        assert len(ids) == len(set(ids))


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    """One app for the module, so the dry run reads the runs the resolve test already made."""
    return create_app(web_dir=tmp_path_factory.mktemp("w") / ".no-web")


@pytest.fixture(scope="module")
def comparisons_dir(tmp_path_factory):
    """A disk cache for the comparisons, private to this module (never data/cache)."""
    return tmp_path_factory.mktemp("comparisons")


@pytest.fixture(autouse=True)
def _module_comparisons_cache(monkeypatch, comparisons_dir):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(comparisons_dir))


@pytest.fixture(scope="module")
def tool_context_for(app):
    from visionhousing.api.answers import app_caller

    call = app_caller(app.fastapi)
    settings = load_settings()

    def make(context):
        return ToolContext(
            call=call, api="/api/v1", context=check_context(context), settings=settings
        )

    return make


def test_every_spec_resolves_on_testland(tool_context_for):
    """Every question whose tools exist resolves on Testland with no model."""
    checked, problems, waiting_ok = 0, [], set()
    for inst in expand(SPECS, words=WORDS, dry=True):
        tools = {c["tool"] for c in inst.calls}
        if tools & PENDING_TOOLS:
            continue
        checked += 1
        truth = run_calls(inst.calls, REGISTRY, tool_context_for(inst.context))
        found = [
            f"{inst.instance_id}: {t['tool']} unavailable {t['result']['notes']}"
            for t in truth
            if t["result"]["status"] == "unavailable"
        ]
        found += [
            f"{inst.instance_id}: {f['error']}"
            for f in resolve_facts(inst.facts, [t["result"] for t in truth])
            if f["error"]
        ]
        if inst.spec_id in WAITING:
            if not found:
                waiting_ok.add(inst.spec_id)
            continue
        problems += found
    assert problems == []
    assert waiting_ok == set(), f"these resolve now; take them off WAITING: {waiting_ok}"
    assert checked >= 1


def test_full_dry_run_on_testland(app, tmp_path, monkeypatch):
    """Every question scores correct with the scripted model through the real loop and tools.

    Apart from the waiting ones: so the scorer agrees with what the tools return.
    """
    from visionhousing.ask.client import KEY_ENV
    from visionhousing.ask.eval.run import RunOptions, run_eval

    monkeypatch.delenv(KEY_ENV, raising=False)
    res = run_eval(RunOptions(out=tmp_path, run_id="full"), registry=REGISTRY, app=app)
    misses = [
        (s["instance_id"], s["failed"])
        for s in json.loads((res["folder"] / "score.json").read_text())["scores"]
        if not s["correct"] and s["spec_id"] not in WAITING
    ]
    assert misses == []
    assert res["summary"]["made_up_citations"] == 0
    assert res["meta"]["tools_not_in_build"] == []
