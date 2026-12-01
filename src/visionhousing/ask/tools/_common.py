"""Shared helpers of the Ask tools: words, record copying, run ids and sources.

Plain-language summary
----------------------
Every engine tool does the same few things: it asks one of the app's own addresses in
memory, copies the records it gets back into the envelope, names the run they came from and
lists the sources a reader may cite. Those steps live here, so each tool module only says
*which* address it reads and *which* records it keeps.

Nothing here works out a number. :func:`shown_of` writes a record's percentiles as text with
the engine's own formatter (:func:`visionhousing.explain.numbers.show`, the one every screen
uses), and only when the address gave no text of its own. :func:`range_text` joins three
texts into one line ("19 units to 100 units (middle 47 units)"); the words of that line live
in ``assumptions/ask/tools.yaml`` under ``words``, like every other sentence the tools add.

This module has no ``EXECUTORS`` (its name starts with ``_``, so the registry skips it).
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable, Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from visionhousing.api.answers import BENCHMARKS, PRESETS, run_id, run_key
from visionhousing.ask.tools.envelope import envelope_for_status, fact, not_found, size, source
from visionhousing.ask.tools.registry import ToolContext
from visionhousing.explain.numbers import DISPLAY_SIG, show

__all__ = [
    "BENCHMARKS",
    "Reply",
    "clean_key",
    "county_code",
    "fact_from_record",
    "fetch",
    "fit",
    "ids_of",
    "limit",
    "lst",
    "obj",
    "period",
    "range_text",
    "run_info",
    "run_sources",
    "scenario",
    "short",
    "shown_of",
    "slim",
    "state_row",
    "text",
    "tool",
    "word",
    "words",
]

Reply = tuple[dict[str, Any] | None, dict[str, Any] | None]
"""``(body, None)`` on a 200 reply, ``(None, envelope)`` otherwise."""

_KEY = re.compile(r"^[a-z0-9_]{1,40}$")
_STATE = re.compile(r"^[A-Z]{2}$")
_RANGE = ("p10", "p50", "p90")


# ------------------------------------------------------------------ words


@lru_cache(maxsize=4)
def _words(path: str, mtime: int) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out = data.get("words") or {}
    return out if isinstance(out, dict) else {}


@lru_cache(maxsize=4)
def _limits(path: str, mtime: int) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out = data.get("limits") or {}
    return out if isinstance(out, dict) else {}


def limit(key: str) -> int:
    """One size of ``limits:`` in ``tools.yaml`` (how many rows or characters a result holds)."""
    from visionhousing.ask.settings import ASK_DIR

    path = Path(ASK_DIR) / "tools.yaml"
    return int(_limits(str(path), path.stat().st_mtime_ns)[key])


def words() -> dict[str, Any]:
    """The ``words:`` map of ``assumptions/ask/tools.yaml`` (read again when the file changes)."""
    from visionhousing.ask.settings import ASK_DIR

    path = Path(ASK_DIR) / "tools.yaml"
    return _words(str(path), path.stat().st_mtime_ns)


def word(key: str, **values: Any) -> str:
    """One sentence of ``words``, with ``{name}`` filled from ``values``."""
    template = str(words().get(key) or key)
    return template.format(**values) if values else template


# ------------------------------------------------------------------ small readers


def period() -> str:
    """The years every five-year result covers, as the engine names them (``engine.core.SPAN``).

    Tools put it in each range fact's ``period``, so the assistant takes the years from a tool
    result and never from its instructions.
    """
    from visionhousing.engine.core import SPAN

    return SPAN


def obj(value: Any) -> dict[str, Any]:
    """``value`` if it is a mapping, else an empty one."""
    return value if isinstance(value, dict) else {}


def lst(value: Any) -> list[Any]:
    """``value`` if it is a list, else an empty one."""
    return value if isinstance(value, list) else []


def text(value: Any) -> str:
    """``value`` if it is text, else ``""``; a cited text block ``{text, cites}`` gives its text."""
    if isinstance(value, dict):
        value = value.get("text")
    return value if isinstance(value, str) else ""


def clean_key(value: Any) -> str:
    """A reform, scenario or row id as the app spells them, or ``""`` when malformed."""
    key = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    return key if _KEY.match(key) else ""


def ids_of(items: Iterable[Any]) -> list[str]:
    """Ids from a list of ids or of ``{id, ...}`` mappings."""
    out: list[str] = []
    for item in items or []:
        v = item.get("id") if isinstance(item, dict) else item
        if isinstance(v, str) and v and v not in out:
            out.append(v)
    return out


# ------------------------------------------------------------------ app calls


def tool(fn: Any) -> Any:
    """Mark an executor: a ``state`` input that is not two letters gets a not-found result."""

    @functools.wraps(fn)
    def run(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
        if "state" in args and not _STATE.match(str(args["state"])):
            return not_found(notes=[word("bad_state")])
        return fit(fn(args, tc), tc.settings.max_result_chars)

    return run


def fit(env: dict[str, Any], max_chars: int) -> dict[str, Any]:
    """Keep the facts first: drop sources from the end until the result fits.

    The registry's own trim drops facts before sources; a fact is worth more than the title
    of a source its ``source_ids`` already name, so sources go first here, with a note.
    Facts that still do not fit are left to the registry's trim.
    """
    if size(env) <= max_chars or not env.get("sources"):
        return env
    out = {**env, "sources": list(env["sources"]), "notes": list(env.get("notes") or [])}
    out["notes"].append(word("more_sources_cut", n=0))
    dropped = 0
    while out["sources"] and size(out) > max_chars:
        out["sources"].pop()
        dropped += 1
        out["notes"][-1] = word("more_sources_cut", n=dropped)
    return out


def fetch(tc: ToolContext, path: str, payload: Any = None, **query: Any) -> Reply:
    """GET (or POST with ``payload``) one address; a non-200 reply becomes its envelope."""
    status, body = tc.post(path, payload) if payload is not None else tc.get(path, **query)
    failed = envelope_for_status(status, body)
    if failed is not None:
        return None, failed
    if not isinstance(body, dict):
        return None, not_found(notes=[word("no_reply")])
    return body, None


def state_row(tc: ToolContext, state: str) -> Reply:
    """The state's row of ``GET /states`` (code, name, synthetic, thin), or a not-found result."""
    body, failed = fetch(tc, "/states")
    if failed is not None:
        return None, failed
    rows = lst(obj(body).get("states"))
    row = next((r for r in rows if isinstance(r, dict) and r.get("code") == state), None)
    if row is None:
        codes = ", ".join(str(r.get("code")) for r in rows if isinstance(r, dict))
        return None, not_found(notes=[word("unknown_state", state=state, codes=codes)])
    return row, None


def county_code(tc: ToolContext, state: str, value: Any) -> tuple[str, dict[str, Any] | None]:
    """A county input as its 5-digit code: a code is kept; a name is looked up in ``/places``.

    Returns ``("", None)`` when no county was given, ``(code, None)`` when one county matches,
    and ``("", not_found)`` when none or several match (the note names them).
    """
    raw = str(value or "").strip()[:60]
    if not raw:
        return "", None
    if re.fullmatch(r"\d{5}", raw):
        return raw, None
    if not re.search(r"[A-Za-z]", raw):
        return "", not_found(notes=[word("bad_county")])
    body, failed = fetch(tc, f"/places/{state}", q=raw, level="county", limit=10)
    if failed is not None:
        return "", failed
    found = [obj(p) for p in lst(body.get("places"))]
    want = raw.lower()
    exact = [p for p in found if str(p.get("name", "")).lower() in (want, f"{want} county")]
    hits = exact or found
    if len(hits) == 1:
        return str(hits[0].get("geoid")), None
    if not hits:
        return "", not_found(notes=[word("no_county", name=raw, state=state)])
    names = ", ".join(f"{p.get('name')} ({p.get('geoid')})" for p in hits[:8])
    return "", not_found(notes=[word("many_counties", name=raw, names=names)])


def scenario(tc: ToolContext, state: str, reforms: list[str]) -> dict[str, Any]:
    """The scenario a screen would run: these reforms, with the changed assumptions on screen."""
    preset = tc.context.get("preset")
    return {
        "state": state,
        "reforms": list(reforms),
        "overrides": dict(tc.context.get("overrides") or {}),
        "preset": preset if preset in PRESETS else "central",
    }


def run_body(sc: Mapping[str, Any], *, drivers: bool = False) -> dict[str, Any]:
    """The ``POST /run`` body of a scenario, as the browser's ``runBody`` writes it (seed 0)."""
    overrides = {
        k: (v if v in ("l", "c", "h") else float(v)) for k, v in (sc["overrides"] or {}).items()
    }
    body: dict[str, Any] = {
        "state": sc["state"],
        "reforms": list(sc["reforms"]),
        "overrides": overrides,
        "seed": 0,
    }
    if drivers:
        body["drivers"] = True
    if sc.get("preset", "central") != "central":
        body["preset"] = sc["preset"]
    return body


def scenario_notes(sc: Mapping[str, Any]) -> list[str]:
    """A note when the scenario uses changed assumptions or another housing cycle."""
    notes = []
    if sc.get("overrides"):
        notes.append(word("changed_assumptions", ids=", ".join(sorted(sc["overrides"]))))
    if sc.get("preset", "central") != "central":
        notes.append(word("cycle_preset", preset=sc["preset"]))
    return notes


# ------------------------------------------------------------------ records -> facts


def range_text(shown: Mapping[str, Any]) -> str:
    """Three shown texts joined as one line (words in ``tools.yaml``: ``range``)."""
    return word("range", p10=shown["p10"], p50=shown["p50"], p90=shown["p90"])


def _is_num(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool)


def shown_of(rec: Mapping[str, Any]) -> dict[str, str] | None:
    """A record's shown text: its own when the address gave it, else the engine's formatter."""
    shown = rec.get("shown")
    if isinstance(shown, dict) and all(isinstance(shown.get(q), str) for q in _RANGE):
        return {q: shown[q] for q in _RANGE}
    if isinstance(shown, dict) and isinstance(shown.get("value"), str):
        return {"value": shown["value"]}
    if isinstance(shown, str):
        return {"value": shown}
    unit = str(rec.get("unit") or "")
    if all(_is_num(rec.get(q)) for q in _RANGE):
        return {q: show(float(rec[q]), unit, DISPLAY_SIG) for q in _RANGE}
    if _is_num(rec.get("value")):
        return {"value": show(float(rec["value"]), unit, DISPLAY_SIG)}
    return None


def fact_from_record(
    rec: Mapping[str, Any],
    *,
    label: str | None = None,
    record_id: str | None = None,
    period: str | None = None,
    with_formula: bool = True,
) -> dict[str, Any] | None:
    """One engine record (``{name, unit, p10, p50, p90 | value, shown?, formula, ...}``) as a fact.

    The percentiles and the formula are copied as they are. Returns ``None`` for a record with
    neither a range nor a value.
    """
    if not isinstance(rec, Mapping):
        return None
    shown = shown_of(rec)
    ranged = all(_is_num(rec.get(q)) for q in _RANGE)
    if not ranged and rec.get("value") is None:
        return None
    assumption_ids = ids_of(rec.get("assumption_ids") or []) or ids_of(rec.get("assumptions") or [])
    return fact(
        label or text(rec.get("label")) or str(rec.get("name") or record_id or "record"),
        record_id=record_id or (rec.get("id") if isinstance(rec.get("id"), str) else None),
        shown=(range_text(shown) if ranged else shown.get("value")) if shown else None,
        p10=rec.get("p10") if ranged else None,
        p50=rec.get("p50") if ranged else None,
        p90=rec.get("p90") if ranged else None,
        value=None if ranged else rec.get("value"),
        unit=rec.get("unit") if isinstance(rec.get("unit"), str) else None,
        period=period,
        formula=rec.get("formula")
        if with_formula and isinstance(rec.get("formula"), str)
        else None,
        assumption_ids=assumption_ids,
        source_ids=ids_of(rec.get("source_ids") or []),
        tier=rec.get("tier") if isinstance(rec.get("tier"), int) else None,
    )


def text_fact(label: str, value: Any, *, record_id: str | None = None, **extra: Any) -> dict:
    """A fact that is words, not a number (a sentence, a status, a name)."""
    return fact(
        label,
        record_id=record_id,
        value=value,
        shown=value if isinstance(value, str) else None,
        **extra,
    )


def slim(
    f: dict[str, Any] | None,
    *,
    formula: bool = False,
    assumption_ids: bool = False,
    source_ids: bool = False,
) -> dict[str, Any] | None:
    """A copy of a fact with its formula and id lists left out, unless asked to keep them.

    Used for facts that repeat another fact's inputs (or carry very long id lists), so that a
    result keeps its rows inside the size limit. The record id still names the full record,
    which the screen and ``get_data_sources`` show in full.
    """
    if f is None:
        return None
    out = dict(f)
    if not formula:
        out["formula"] = None
    if not assumption_ids:
        out["assumption_ids"] = []
    if not source_ids:
        out["source_ids"] = []
    return out


def short(value: Any) -> str:
    """A source title cut to ``limits.title_chars`` characters (the id and link stay whole)."""
    n = limit("title_chars")
    t = " ".join(str(value or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "\u2026"


# ------------------------------------------------------------------ runs and sources


def run_info(body: Mapping[str, Any], key: str) -> dict[str, Any] | None:
    """The envelope's ``run`` block of a reply that carries state, hashes, seed and draws."""
    hashes = obj(body.get("hashes"))
    if not hashes or body.get("seed") is None or body.get("draws") is None:
        return None
    return {
        "run_id": run_id(body, key),
        "seed": body.get("seed"),
        "draws": body.get("draws"),
        "hashes": {k: str(hashes.get(k) or "")[:12] for k in ("code", "data", "assumptions")},
    }


def scenario_key(sc: Mapping[str, Any]) -> str:
    """The run key of a scenario (``baseline``, a reform id, ``package``, ``custom``, a mix)."""
    return run_key(list(sc["reforms"]), sc["overrides"], list(BENCHMARKS), sc["preset"])


def run_sources(run: Mapping[str, Any], ids: Iterable[str]) -> list[dict[str, Any]]:
    """The run explanation's source entries for ``ids`` (id, citation, link)."""
    table = obj(obj(run.get("explanation")).get("sources"))
    out = []
    for sid in dict.fromkeys(ids):
        entry = obj(table.get(sid))
        if entry:
            out.append(
                source(sid, short(text(entry.get("citation")) or sid), entry.get("url") or None)
            )
    return out


def registry_sources(tc: ToolContext, ids: Iterable[str]) -> list[dict[str, Any]]:
    """Source entries from the source registry (``GET /provenance``) for ``ids``."""
    wanted = list(dict.fromkeys(i for i in ids if i))
    if not wanted:
        return []
    body, _ = fetch(tc, "/provenance")
    rows = {r.get("id"): r for r in lst(obj(body).get("sources")) if isinstance(r, dict)}
    out = []
    for sid in wanted:
        r = rows.get(sid)
        if r:
            out.append(
                source(
                    sid,
                    short(r.get("source") or sid),
                    r.get("url") or r.get("terms") or None,
                    r.get("access_date") or None,
                )
            )
    return out


def fact_source_ids(facts: Iterable[Mapping[str, Any]]) -> list[str]:
    """Every source id the facts name, in order."""
    return list(dict.fromkeys(s for f in facts for s in f.get("source_ids") or []))


def thin_line(row: Mapping[str, Any]) -> list[str]:
    """The thin-data line for a thin-data state (empty for others)."""
    return [word("thin_data", name=row.get("name"))] if row.get("thin") else []


def synthetic_line(row: Mapping[str, Any]) -> list[str]:
    """The made-up-state line for Testland and the demo state."""
    return [word("synthetic")] if row.get("synthetic") else []
