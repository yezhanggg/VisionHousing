"""Run the question set (dry or live), save every transcript, score it, write the report.

Plain-language summary
----------------------
:func:`run_eval` asks each question through the assistant's real loop
(:func:`visionhousing.ask.loop.run_ask`) with the real tools, which read the app's own
addresses in memory, exactly as ``POST /api/v1/ask`` does. For each question it:

1. runs the question's truth calls and resolves its expected values
   (:mod:`visionhousing.ask.eval.resolve`);
2. asks the question: in a **dry run** the model is the scripted fake
   (:mod:`visionhousing.ask.eval.fake_model`; no key, no network); in a **live run** it is
   the real model client, which reads ``ANTHROPIC_API_KEY`` from the process environment;
3. keeps every tool call the assistant made with its full result, and the answer;
4. scores it (:mod:`visionhousing.ask.eval.score`).

A run folder ``<out>/<run id>/`` gets ``transcripts/<question>.json``, ``score.json``,
``report.md`` and ``run.json`` (mode, model, states, the assistant's fingerprint, token
counts including prompt-cache reads). :func:`rescore` scores a saved run again with the
current scorer and words, using the saved tool results (no tool and no model is run).

A live run refuses to start without the key. Real states read warm caches and can be
heavy, so a run that touches a real state needs a lock folder (``lock=``): it is taken
before the run and released after, and the run refuses if it is already taken.
"""

from __future__ import annotations

import contextlib
import copy
import datetime as dt
import json
import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from visionhousing.ask.client import USAGE_KEYS, ModelClient, ModelError
from visionhousing.ask.eval.fake_model import scripted_model
from visionhousing.ask.eval.resolve import resolve_facts, run_calls
from visionhousing.ask.eval.score import dumps, score_transcript, summarise
from visionhousing.ask.eval.spec import EvalWords, Instance, expand, load_specs
from visionhousing.ask.limits import DailyCap, LimitError
from visionhousing.ask.loop import run_ask
from visionhousing.ask.prompt import context_text, system_blocks
from visionhousing.ask.settings import AskSettings
from visionhousing.ask.tools.registry import ToolContext, ToolRegistry

__all__ = [
    "EvalRefusedError",
    "RecordingRegistry",
    "RunOptions",
    "ask_one",
    "heavy_lock",
    "rescore",
    "run_eval",
    "select",
    "write_report",
]

SYNTHETIC = frozenset({"TL", "DM"})
"""States made for tests: no lock needed."""

API = "/api/v1"


class EvalRefusedError(RuntimeError):
    """The run cannot start (no key, lock taken, nothing selected)."""


class RecordingRegistry(ToolRegistry):
    """The tool registry, keeping every call and its full result (for the transcript)."""

    def __init__(self, base: ToolRegistry, reuse: Sequence[Mapping[str, Any]] = ()):
        super().__init__(tools=dict(base.tools), missing=list(base.missing))
        self.log: list[dict[str, Any]] = []
        self._reuse = {_call_key(c["tool"], c.get("asked")): c for c in reuse}

    def run(self, name: str, args: Any, tc: ToolContext) -> tuple[dict[str, Any], dict[str, Any]]:
        """Run the call as usual and record it.

        A call identical to one of ``reuse`` (same tool, same input, same chat) gets that
        result again instead of a second run: the tools are deterministic (seed 0), so the
        answer is the same, and a dry run does not pay for every run twice.
        """
        hit = self._reuse.get(_call_key(name, args))
        if hit is not None:
            used, env = copy.deepcopy(hit["input"]), copy.deepcopy(hit["result"])
        else:
            used, env = super().run(name, args, tc)
        self.log.append({"tool": name, "input": used, "result": env, "known": name in self.tools})
        return used, env


def _call_key(name: str, args: Any) -> str:
    return name + "\0" + json.dumps(args if isinstance(args, dict) else {}, sort_keys=True)


@dataclass
class RunOptions:
    """What to run and where to write it."""

    out: Path
    live: bool = False
    states: list[str] | None = None
    categories: list[str] | None = None
    ids: list[str] | None = None
    limit: int | None = None
    lock: Path | None = None
    run_id: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


# --------------------------------------------------------------------------- pieces


@contextlib.contextmanager
def heavy_lock(lock: Path | None, owner: str, needed: bool) -> Iterator[None]:
    """Take the lock folder for the run (only when ``needed``); refuse if it is taken."""
    if not needed:
        yield
        return
    if lock is None:
        raise EvalRefusedError(
            "this run reads a real state: pass the heavy lock folder (--lock) so it runs "
            "alone, after the caches are warm"
        )
    try:
        os.mkdir(lock)
    except FileExistsError:
        raise EvalRefusedError(f"the heavy lock is taken: {lock}") from None
    marker = lock / "owner"
    try:
        marker.write_text(f"{owner} {dt.datetime.now().isoformat(timespec='seconds')}\n")
        yield
    finally:
        with contextlib.suppress(OSError):
            marker.unlink()
        with contextlib.suppress(OSError):
            os.rmdir(lock)


def select(
    instances: Sequence[Instance],
    *,
    categories: Sequence[str] | None = None,
    ids: Sequence[str] | None = None,
    limit: int | None = None,
) -> list[Instance]:
    """Keep the chosen categories and ids (spec or instance ids), then the first ``limit``."""
    out = list(instances)
    if categories:
        out = [i for i in out if i.category in set(categories)]
    if ids:
        want = set(ids)
        out = [i for i in out if i.spec_id in want or i.instance_id in want]
    return out[:limit] if limit else out


def _state_row(tc: ToolContext) -> tuple[str, bool]:
    code = str(tc.context.get("state") or "TL")
    status, body = tc.get("/states")
    rows = (body or {}).get("states", []) if status == 200 and isinstance(body, dict) else []
    row = next((r for r in rows if isinstance(r, dict) and r.get("code") == code), {})
    return str(row.get("name") or code), bool(row.get("thin"))


def ask_one(
    inst: Instance,
    *,
    call: Callable[..., tuple[int, bytes]],
    registry: ToolRegistry,
    settings: AskSettings,
    words: EvalWords,
    client: ModelClient,
    cap: DailyCap | None = None,
) -> dict[str, Any]:
    """Ask one question; returns its transcript (not yet scored)."""
    from visionhousing.ask.routes import check_context

    ctx = check_context(inst.context)
    tc = ToolContext(call=call, api=API, context=ctx, settings=settings)
    truth = run_calls(inst.calls, registry, tc)
    expected = resolve_facts(inst.facts, [t["result"] for t in truth])
    name, thin = _state_row(tc)
    system = system_blocks(settings, context_text(ctx, settings, name=name, thin=thin))
    rec = RecordingRegistry(registry, reuse=truth)
    turns = [*inst.history, {"role": "user", "text": inst.question}]
    t: dict[str, Any] = {
        "instance": inst.to_dict(),
        "question": inst.question,
        "context": ctx,
        "truth_calls": truth,
        "expected": expected,
        "calls": rec.log,
        "answer": "",
        "model": getattr(client, "model", ""),
        "rounds": 0,
        "usage": dict.fromkeys(USAGE_KEYS, 0),
        "stop": None,
        "error": None,
    }
    try:
        result = run_ask(
            turns,
            system=system,
            client=client,
            registry=rec,
            tool_context=tc,
            settings=settings,
            daily_cap=cap,
        )
    except (ModelError, LimitError) as exc:
        t["error"] = f"{type(exc).__name__}: {getattr(exc, 'kind', '') or getattr(exc, 'code', '')}"
        return t
    t.update(
        answer=result.answer,
        model=result.model,
        rounds=result.rounds,
        usage=result.usage,
        stop=result.stop,
        steps=result.steps,
        runs=result.runs,
    )
    return t


def _safe_name(instance_id: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in instance_id)[:150]


def _ask_fingerprint() -> str:
    try:
        from visionhousing.engine.hashes import ask_hash

        return ask_hash()
    except ImportError:  # before the fingerprint helper lands
        return "unknown"


# --------------------------------------------------------------------------- report

DRY_NOTE = (
    "- **Plumbing check, not a quality score.** In a dry run the scripted model copies the "
    "expected facts from the tool results by template, so this score shows that the loop, "
    "the tools, the resolver and the scorer work together. It says nothing about how well a "
    "model answers. Never show it as quality; quality comes only from live runs read by hand."
)
"""The line a dry-run report opens with (no document or slide may quote a dry score as quality)."""


def write_report(
    folder: Path,
    meta: Mapping[str, Any],
    summary: Mapping[str, Any],
    scores: Sequence[Mapping[str, Any]],
    *,
    name: str = "report.md",
) -> Path:
    """A short plain report of one run (or rescore)."""
    share = summary["share_correct"]
    lines = [
        f"# Ask assistant question set: {meta['run_id']}",
        "",
        *([DRY_NOTE] if meta.get("mode") == "dry" else []),
        f"- Mode: {meta['mode']}. Model: {meta.get('model') or 'none'}.",
        f"- States: {', '.join(meta.get('states') or [])}. Asked: {summary['asked']}.",
        f"- Correct: {summary['correct']} of {summary['asked']}"
        + (f" ({share:.0%})." if share is not None else "."),
        f"- Made-up citations: {summary['made_up_citations']} "
        f"(in {summary['answers_with_made_up_citations']} answers), of which "
        f"{summary.get('registry_only_citations', 0)} are real ids no tool returned in the chat.",
        f"- Answers with no fact to check (only behaviour, tools and grounding): "
        f"{summary.get('answers_with_no_fact_check', 0)}.",
        f"- Assistant fingerprint: {meta.get('ask_hash', 'unknown')}.",
        f"- Tokens: {meta.get('usage', {})}.",
        f"- Tools the questions use that this build lacks: "
        f"{', '.join(meta.get('tools_not_in_build') or []) or 'none'}.",
        "- One run is one run: a model's answers move between runs, so compare runs, not "
        "single questions.",
        "",
        "## By category",
        "",
        "| Category | Asked | Correct |",
        "|---|---:|---:|",
    ]
    for cat, row in summary["by_category"].items():
        lines.append(f"| {cat} | {row['asked']} | {row['correct']} |")
    lines += ["", "## Failed checks", "", "| Check | Answers |", "|---|---:|"]
    for check, n in summary["by_failed_check"].items():
        lines.append(f"| {check} | {n} |")
    misses = [s for s in scores if not s["correct"]]
    lines += ["", f"## Misses ({len(misses)})", ""]
    for s in misses:
        why = [f["why"] for f in s["facts"] if not f["ok"]][:2]
        extra = []
        if s["made_up_citations"]:
            extra.append("made up: " + ", ".join(s["made_up_citations"][:3]))
        if s["ungrounded_numbers"]:
            extra.append("ungrounded: " + ", ".join(s["ungrounded_numbers"][:5]))
        if s["forbidden_hits"]:
            extra.append("forbidden: " + ", ".join(s["forbidden_hits"][:3]))
        if s["tools_missing"]:
            extra.append("tools missing: " + ", ".join(s["tools_missing"]))
        if s.get("meaning"):
            extra.append("meaning: " + "; ".join(s["meaning"][:2]))
        detail = "; ".join([*why, *extra])
        lines.append(f"- `{s['instance_id']}`: {', '.join(s['failed'])}. {detail}".rstrip())
    path = folder / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------- whole runs


def run_eval(
    opts: RunOptions,
    *,
    settings: AskSettings | None = None,
    words: EvalWords | None = None,
    specs: Sequence[Mapping[str, Any]] | None = None,
    registry: ToolRegistry | None = None,
    app: Any = None,
    client_factory: Callable[[Instance], ModelClient] | None = None,
    allowed: frozenset[str] | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Run the question set and write the run folder; returns ``{folder, summary, meta}``.

    Raises:
        EvalRefusedError: A live run without the key, a real state without the lock, or nothing
            selected.
    """
    from visionhousing.ask.client import AnthropicClient, has_key
    from visionhousing.ask.eval.spec import load_eval_words
    from visionhousing.ask.settings import load_settings
    from visionhousing.ask.tools.registry import load_registry

    if opts.live and client_factory is None and not has_key():
        raise EvalRefusedError(
            "ANTHROPIC_API_KEY is not in this process's environment; a live run needs it "
            "(start with the env file loaded, or use the dry run)"
        )
    settings = settings or load_settings()
    words = words or load_eval_words(settings.folder)
    specs = specs if specs is not None else load_specs(words=words)
    instances = expand(specs, words=words, states=opts.states, dry=not opts.live)
    instances = select(instances, categories=opts.categories, ids=opts.ids, limit=opts.limit)
    if not instances:
        raise EvalRefusedError("no question matches the selection")
    states = sorted({i.state for i in instances})
    real = bool(set(states) - SYNTHETIC)
    if real and opts.lock is None:
        raise EvalRefusedError(
            "this run reads a real state: pass the heavy lock folder (--lock) so it runs "
            "alone, after the caches are warm"
        )
    now = now or dt.datetime.now()
    mode = "live" if opts.live else "dry"
    fingerprint = _ask_fingerprint()
    run_id = opts.run_id or f"{now:%Y%m%d-%H%M%S}-{mode}-{fingerprint[:8]}"
    folder = opts.out / run_id
    (folder / "transcripts").mkdir(parents=True, exist_ok=False)

    if client_factory is None:
        if opts.live:
            live = AnthropicClient(settings)
            client_factory = lambda _inst: live  # noqa: E731
        else:
            client_factory = lambda inst: scripted_model(inst, words)  # noqa: E731

    usage = dict.fromkeys(USAGE_KEYS, 0)
    scores: list[dict[str, Any]] = []
    models: set[str] = set()
    with heavy_lock(opts.lock, f"ask-eval {mode} {run_id}", needed=real):
        if app is None:
            from visionhousing.api import create_app

            app = create_app(web_dir=folder / ".no-web")
        from visionhousing.api.answers import app_caller

        call = app_caller(getattr(app, "fastapi", app))
        registry = registry or load_registry(settings.folder)
        cap = DailyCap(settings.daily_model_requests)
        for inst in instances:
            t = ask_one(
                inst, call=call, registry=registry, settings=settings, words=words,
                client=client_factory(inst), cap=cap,
            )  # fmt: skip
            for k in USAGE_KEYS:
                usage[k] += int((t.get("usage") or {}).get(k, 0))
            if t.get("model"):
                models.add(str(t["model"]))
            s = score_transcript(t, words, allowed=allowed)
            t["score"] = s
            scores.append(s)
            name = _safe_name(inst.instance_id) + ".json"
            (folder / "transcripts" / name).write_text(dumps(t), encoding="utf-8")
    summary = summarise(scores, words)
    absent = sorted({c["tool"] for i in instances for c in i.calls} - set(registry.tools))
    meta = {
        "run_id": run_id,
        "mode": mode,
        "model": ", ".join(sorted(models)),
        "states": states,
        "categories": sorted({i.category for i in instances}),
        "asked": len(instances),
        "ask_hash": fingerprint,
        "started": now.isoformat(timespec="seconds"),
        "finished": dt.datetime.now().isoformat(timespec="seconds"),
        "usage": usage,
        "tools_not_in_build": absent,
        **opts.extra,
    }
    (folder / "run.json").write_text(dumps(meta), encoding="utf-8")
    scored = dumps({"summary": summary, "scores": scores})
    (folder / "score.json").write_text(scored, encoding="utf-8")
    write_report(folder, meta, summary, scores)
    return {"folder": folder, "summary": summary, "meta": meta}


def rescore(
    folder: Path,
    *,
    words: EvalWords | None = None,
    respec: bool = False,
    allowed: frozenset[str] | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Score a saved run again (current scorer and words; saved tool results; no tool, no model).

    Args:
        folder: The run folder.
        words: The scoring words (default: read ``eval.yaml`` now).
        allowed: Registry ids allowed as citations (default: read the registries).
        now: The time used to name the rescore folder.
        respec: Also take each question's facts, forbidden words, required tools and order
            from the current question files (same spec id and state), resolved against the
            saved truth results. Questions whose spec is gone or whose truth calls changed
            keep their saved form (counted in ``kept_saved``).

    Writes ``rescore-<time>/score.json`` and ``report.md`` inside the run folder.
    """
    from visionhousing.ask.eval.spec import load_eval_words

    words = words or load_eval_words()
    files = sorted((folder / "transcripts").glob("*.json"))
    if not files:
        raise EvalRefusedError(f"no transcripts in {folder}")
    meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    current: dict[str, Instance] = {}
    if respec:
        specs = load_specs(words=words)
        live = meta.get("mode") == "live"
        for inst in expand(specs, words=words, dry=not live):
            current[inst.instance_id] = inst
    kept = 0
    scores = []
    for path in files:
        t = json.loads(path.read_text(encoding="utf-8"))
        inst = Instance.from_dict(t["instance"])
        if respec:
            new = current.get(inst.instance_id)
            if new is not None and new.calls == inst.calls:
                inst = new
                t["instance"] = inst.to_dict()
            else:
                kept += 1
        t["expected"] = resolve_facts(inst.facts, [c["result"] for c in t["truth_calls"]])
        scores.append(score_transcript(t, words, allowed=allowed))
    summary = summarise(scores, words)
    now = now or dt.datetime.now()
    out = folder / f"rescore-{now:%Y%m%d-%H%M%S}"
    n = 1
    while out.exists():
        n += 1
        out = folder / f"rescore-{now:%Y%m%d-%H%M%S}-{n}"
    out.mkdir()
    info = {**meta, "rescored": now.isoformat(timespec="seconds"), "respec": respec,
            "kept_saved": kept}  # fmt: skip
    (out / "score.json").write_text(dumps({"summary": summary, "scores": scores, "meta": info}),
                                    encoding="utf-8")  # fmt: skip
    write_report(out, info, summary, scores)
    return {"folder": out, "summary": summary, "meta": info}


def check_paths(
    states: Sequence[str] | None,
    *,
    lock: Path | None = None,
    dry: bool = False,
    settings: AskSettings | None = None,
    words: EvalWords | None = None,
    registry: ToolRegistry | None = None,
    app: Any = None,
) -> list[dict[str, Any]]:
    """Run every question's truth calls and list the facts whose path leads nowhere (no model).

    Use it after a tool changes, before a live run. Real states need the lock, as a run does.
    """
    from visionhousing.ask.eval.spec import load_eval_words
    from visionhousing.ask.routes import check_context
    from visionhousing.ask.settings import load_settings
    from visionhousing.ask.tools.registry import load_registry

    settings = settings or load_settings()
    words = words or load_eval_words(settings.folder)
    instances = expand(load_specs(words=words), words=words, states=states, dry=dry)
    real = bool({i.state for i in instances} - SYNTHETIC)
    problems: list[dict[str, Any]] = []
    with heavy_lock(lock, "ask-eval check-paths", needed=real):
        if app is None:
            from visionhousing.api import create_app

            app = create_app(web_dir=Path(os.devnull) / "no-web")
        from visionhousing.api.answers import app_caller

        call = app_caller(getattr(app, "fastapi", app))
        registry = registry or load_registry(settings.folder)
        for inst in instances:
            tc = ToolContext(call=call, api=API, context=check_context(inst.context),
                             settings=settings)  # fmt: skip
            truth = run_calls(inst.calls, registry, tc)
            bad = [f for f in resolve_facts(inst.facts, [t["result"] for t in truth])
                   if f.get("error")]  # fmt: skip
            statuses = [t["result"].get("status") for t in truth]
            if bad or any(s != "ok" for s in statuses):
                problems.append({
                    "instance_id": inst.instance_id,
                    "statuses": statuses,
                    "unresolved": [f["error"] for f in bad],
                })  # fmt: skip
    return problems
