"""Patterns: two measures side by side across a state's counties, described and never explained.

Plain-language summary
----------------------
A pattern answers one narrow question: across the counties, do places that
are higher on one measure tend to be higher (or lower) on another? It never
says why. The rules:

1. **Declared first.** The pairs are written in
   ``assumptions/context/preregistration.yaml`` with the date, and their
   fingerprint (SHA-256 of the canonical JSON of the ``declared_on`` and
   ``pairs`` block) is stored beside them. :func:`check` refuses to compute
   anything when the file is missing, has no fingerprint, or its pairs no
   longer match it. At most ``max_pairs`` (settings) pairs.
   **The decision rule** (the settings below and the verdict test) is a
   second block of the same file (``rule``, ``rule_declared_on``,
   ``rule_note``) with its own fingerprint, ``rule_sha256``. It was written
   down after the first computation and only made the test stricter; the
   note says so. If either fingerprint fails, nothing is shown. The
   declared settings override ``patterns.yaml``.
2. **Rank correlation.** Spearman's rho (the correlation of the two measures'
   ranks; ties share the average rank), over the counties that have a number
   for both.
3. **Its uncertainty.** A seeded bootstrap over counties gives the interval
   (``interval_level``). The critical value for that number of counties, the
   size rho must reach to be unusual if the measures were unrelated, is
   computed by a seeded permutation of ranks (two-sided, ``critical_alpha``);
   it is never typed. The value with the most influential county left out is
   shown beside it.
4. **Fixed words.** "moves with" (with "in the same direction" or "in the
   opposite direction") when the interval leaves out zero **and** |rho| is
   at least the critical value printed beside it, else "no clear pattern";
   and on every chart: "A pattern across N counties is a prompt for a
   question, not a finding." No fitted line. A side that is a modeled result
   says "modeled result, not an observation".

The functions take plain ``{county code: value}`` mappings, so a modeled
result read from a finished run can be set beside a context indicator
without this module reading the engine.

One state's patterns
--------------------
:func:`state_patterns` is what the API and the static site print. It checks
the fingerprint first, then computes every declared pair, in the declared
order, and nothing else (:func:`matches_declared` is the test of that). A pair
whose measure is not built is still listed, with what is missing. It adds:

- each measure's title, unit, period and formula once (``measures``), with
  ``modeled`` for a side read
  from a finished run (``run:<id>``, defined under ``modeled_measures`` in
  ``patterns.yaml``): the run's county P50 per 1,000 homes, read from the
  saved static export, so nothing is run and nothing flows back;
- the fixed sentence, and the leave-one-out line with the county's name;
- the counties' ranks on each measure, for a dot chart with no fitted line
  (county names once, under ``names``);
- a matrix: one row per second measure, one column per first measure, one
  filled cell per declared pair (every pair is in it; none is hidden).

:func:`write_static_patterns` saves the same reply as
``<out>/<ST>/context_patterns.json`` for the static site.
"""

from __future__ import annotations

import hashlib
import json
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from visionhousing.context.schema import CONTEXT_ASSUMPTIONS, ContextError
from visionhousing.context.wording import banned_hits

__all__ = [
    "PATTERNS_PATH",
    "PREREGISTRATION_PATH",
    "RULE_VERDICT",
    "RUN_PREFIX",
    "STATIC_FILE",
    "NotDeclaredError",
    "check",
    "critical_value",
    "declare",
    "describe",
    "fingerprint",
    "leave_one_out",
    "load_settings",
    "matches_declared",
    "modeled_side",
    "rank_interval",
    "rule_fingerprint",
    "spearman",
    "state_patterns",
    "write_static_patterns",
]

PATTERNS_PATH = CONTEXT_ASSUMPTIONS / "patterns.yaml"
PREREGISTRATION_PATH = CONTEXT_ASSUMPTIONS / "preregistration.yaml"
RUN_PREFIX = "run:"
"""A pair side named ``run:<id>`` is a modeled result read from a finished run."""
STATIC_FILE = "context_patterns.json"
RULE_VERDICT = "interval_excludes_zero_and_rho_at_least_critical"
"""The only verdict rule this module knows (the declared ``rule.verdict`` must name it)."""
RULE_KEYS = (
    "seed",
    "interval_level",
    "bootstrap_draws",
    "critical_alpha",
    "permutation_draws",
    "min_counties",
)
"""The settings of the decision rule; declared in ``preregistration.yaml`` (``rule``)."""


class NotDeclaredError(ContextError):
    """No declared pairs, or the declared pairs no longer match their fingerprint."""

    def __init__(self, message: str) -> None:
        """Keep the plain one-line message (a file name and what is wrong) for the reply."""
        super().__init__(message)
        self.message = message


def load_settings(path: Path | str | None = None) -> dict[str, Any]:
    """Read ``assumptions/context/patterns.yaml``, with the declared rule's settings over it.

    The rule's settings (``RULE_KEYS``) are read from the ``rule`` block of
    ``preregistration.yaml``; :func:`state_patterns` uses them only after
    :func:`check` has matched both fingerprints.
    """
    with Path(path or PATTERNS_PATH).open(encoding="utf-8") as fh:
        settings = yaml.safe_load(fh) or {}
    try:
        declared = yaml.safe_load(PREREGISTRATION_PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        declared = {}
    rule = declared.get("rule") if isinstance(declared, dict) else None
    if isinstance(rule, dict):
        settings.update({k: rule[k] for k in RULE_KEYS if k in rule})
    return settings


def fingerprint(block: dict[str, Any]) -> str:
    """SHA-256 of the canonical JSON of ``declared_on`` and ``pairs`` (comments never count)."""
    body = {"declared_on": str(block.get("declared_on")), "pairs": block.get("pairs") or []}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def rule_fingerprint(block: dict[str, Any]) -> str:
    """SHA-256 of the canonical JSON of ``rule_declared_on``, ``rule_note`` and ``rule``."""
    body = {
        "rule_declared_on": str(block.get("rule_declared_on")),
        "rule_note": block.get("rule_note"),
        "rule": block.get("rule"),
    }
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_rule(data: dict[str, Any], name: str) -> None:
    """Refuse a missing, changed or unknown decision rule."""
    rule = data.get("rule")
    if not isinstance(rule, dict) or not data.get("rule_sha256"):
        raise NotDeclaredError(f"{name}: the decision rule is not declared with its fingerprint")
    if rule_fingerprint(data) != data["rule_sha256"]:
        raise NotDeclaredError(f"{name}: the decision rule no longer matches its fingerprint")
    if rule.get("verdict") != RULE_VERDICT or any(k not in rule for k in RULE_KEYS):
        raise NotDeclaredError(f"{name}: the decision rule is not one this reader knows")


def _read(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise NotDeclaredError(f"{path.name}: no pairs declared yet")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or not isinstance(data.get("pairs"), list):
        raise ContextError(f"{path}: needs 'declared_on' and a 'pairs' list")
    return data


def _check_pairs(pairs: list[dict[str, Any]], settings: dict[str, Any]) -> None:
    if len(pairs) > int(settings.get("max_pairs", 8)):
        raise ContextError(f"at most {settings.get('max_pairs', 8)} pairs may be declared")
    seen = set()
    for p in pairs:
        if not isinstance(p, dict) or not {"id", "x", "y", "question"} <= set(p):
            raise ContextError("each pair needs id, x, y and question")
        if p["id"] in seen:
            raise ContextError(f"pair {p['id']}: duplicate id")
        seen.add(p["id"])
        for field in ("question", "why"):
            hits = banned_hits(str(p.get(field) or ""), pattern=True)
            if hits:
                raise ContextError(f"pair {p['id']}: {field} uses banned words {hits}")
        modeled = settings.get("modeled_measures") or {}
        for side in ("x", "y"):
            ident = str(p[side])
            is_run = ident.startswith(RUN_PREFIX)
            if is_run != bool(p.get(f"{side}_modeled")):
                raise ContextError(
                    f"pair {p['id']}: a {RUN_PREFIX} side, and only that, sets {side}_modeled"
                )
            if is_run and ident[len(RUN_PREFIX) :] not in modeled:
                raise ContextError(f"pair {p['id']}: {ident} is not in modeled_measures")


def declare(path: Path | str | None = None) -> str:
    """Write the fingerprint of a new preregistration file; refuse to change an existing one.

    Run once, before any pattern is computed; then log the time in the decision log.
    """
    p = Path(path or PREREGISTRATION_PATH)
    data = _read(p)
    _check_pairs(data["pairs"], load_settings())
    digest = fingerprint(data)
    if data.get("sha256") and data["sha256"] != digest:
        raise NotDeclaredError(f"{p.name}: the pairs changed after they were declared")
    if not data.get("sha256"):
        text = p.read_text(encoding="utf-8").rstrip("\n") + f"\nsha256: {digest}\n"
        p.write_text(text, encoding="utf-8")
    if isinstance(data.get("rule"), dict):  # the decision rule's own fingerprint, once
        rule_digest = rule_fingerprint(data)
        if data.get("rule_sha256") and data["rule_sha256"] != rule_digest:
            raise NotDeclaredError(f"{p.name}: the decision rule changed after it was declared")
        if not data.get("rule_sha256"):
            text = p.read_text(encoding="utf-8").rstrip("\n") + f"\nrule_sha256: {rule_digest}\n"
            p.write_text(text, encoding="utf-8")
    return digest


def check(path: Path | str | None = None) -> dict[str, Any]:
    """The declared block if both fingerprints match; else raise :class:`NotDeclaredError`."""
    p = Path(path or PREREGISTRATION_PATH)
    data = _read(p)
    if not data.get("sha256"):
        raise NotDeclaredError(f"{p.name}: the pairs have no fingerprint; run 'context declare'")
    if fingerprint(data) != data["sha256"]:
        raise NotDeclaredError(f"{p.name}: the pairs no longer match their fingerprint")
    _check_rule(data, p.name)
    _check_pairs(data["pairs"], load_settings())
    return data


def _ranks(a: np.ndarray) -> np.ndarray:
    """Average ranks (1 = smallest; ties share the mean of their ranks)."""
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a), dtype=float)
    ranks[order] = np.arange(1, len(a) + 1)
    for v in np.unique(a):
        tie = a == v
        if tie.sum() > 1:
            ranks[tie] = ranks[tie].mean()
    return ranks


def spearman(x: np.ndarray | list[float], y: np.ndarray | list[float]) -> float | None:
    """Spearman's rho of two equal-length sequences; ``None`` when either is constant."""
    rx, ry = _ranks(np.asarray(x, dtype=float)), _ranks(np.asarray(y, dtype=float))
    if rx.std() == 0 or ry.std() == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def critical_value(n: int, *, alpha: float, draws: int, seed: int) -> float:
    """The two-sided critical |rho| for ``n`` places, by a seeded permutation of ranks."""
    rng = np.random.default_rng(seed)
    base = np.arange(1, n + 1, dtype=float)
    centred = base - base.mean()
    denom = (centred**2).sum()
    perms = np.argsort(rng.random((draws, n)), axis=1)
    rho = (centred[perms] * centred).sum(axis=1) / denom
    return float(np.quantile(np.abs(rho), 1 - alpha))


def rank_interval(
    x: np.ndarray, y: np.ndarray, *, level: float, draws: int, seed: int
) -> tuple[float, float]:
    """A seeded bootstrap interval of rho (resampling places with replacement)."""
    rng = np.random.default_rng(seed)
    n = len(x)
    vals = []
    for _ in range(draws):
        idx = rng.integers(0, n, n)
        r = spearman(x[idx], y[idx])
        if r is not None:
            vals.append(r)
    tail = (1 - level) / 2
    return float(np.quantile(vals, tail)), float(np.quantile(vals, 1 - tail))


def leave_one_out(geoids: list[str], x: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    """Rho with the most influential place left out (the one whose removal moves rho most)."""
    full = spearman(x, y)
    best: dict[str, Any] = {"geoid": None, "rho": full}
    gap = -1.0
    for i, g in enumerate(geoids):
        keep = np.arange(len(x)) != i
        r = spearman(x[keep], y[keep])
        if r is not None and full is not None and abs(r - full) > gap:
            gap, best = abs(r - full), {"geoid": g, "rho": r}
    return best


def describe(
    pair: dict[str, Any],
    x: dict[str, float | None],
    y: dict[str, float | None],
    *,
    settings: dict[str, Any] | None = None,
    names: dict[str, str] | None = None,
    critical: Callable[[int], float] | None = None,
) -> dict[str, Any]:
    """One pattern record: rho, n, interval, critical value, leave-one-out, and its fixed words.

    Args:
        pair: A declared pair (``id``, ``x``, ``y``, ``question``; optional
            ``x_modeled`` / ``y_modeled`` when a side is a modeled result).
        x: ``{county code: value}`` of the first measure; ``None`` (no number)
            leaves the county out.
        y: The same for the second measure.
        settings: Patterns settings (default ``assumptions/context/patterns.yaml``).
        names: Optional county names for the leave-one-out line.
        critical: Optional ``n -> critical value`` (the figure printed beside rho;
            :func:`state_patterns` passes one figure per number of counties).
            Default: a permutation seeded by the pair.
    """
    s = settings if settings is not None else load_settings()
    both = sorted(g for g in x if x.get(g) is not None and y.get(g) is not None)
    n = len(both)
    words = s["words"]
    out: dict[str, Any] = {
        "id": pair["id"],
        "x": pair["x"],
        "y": pair["y"],
        "question": pair["question"],
        "n": n,
        "caption": s["caption"].format(n=n),
        "modeled_note": s["modeled_note"] if pair.get("x_modeled") or pair.get("y_modeled") else "",
        "feeds_model": False,
    }
    if n < int(s.get("min_counties", 8)):
        return {
            **out,
            "rho": None,
            "verdict": words["none"],
            "direction": "",
            "interval": None,
            "critical_value": None,
            "leave_one_out": None,
        }
    xs = np.array([x[g] for g in both], dtype=float)
    ys = np.array([y[g] for g in both], dtype=float)
    seed = int(s["seed"]) + zlib.crc32(str(pair["id"]).encode())
    rho = spearman(xs, ys)
    low, high = rank_interval(
        xs, ys, level=float(s["interval_level"]), draws=int(s["bootstrap_draws"]), seed=seed
    )
    if critical is not None:
        crit = float(critical(n))
    else:
        crit = critical_value(
            n, alpha=float(s["critical_alpha"]), draws=int(s["permutation_draws"]), seed=seed + 1
        )
    loo = leave_one_out(both, xs, ys)
    if names and loo["geoid"]:
        loo["name"] = names.get(loo["geoid"], loo["geoid"])
    # The declared rule: the interval leaves out zero and |rho| reaches the printed value.
    clear = rho is not None and (low > 0 or high < 0) and abs(rho) >= crit
    return {
        **out,
        "rho": rho,
        "interval": [low, high],
        "interval_level": float(s["interval_level"]),
        "critical_value": crit,
        "critical_alpha": float(s["critical_alpha"]),
        "leave_one_out": loo,
        "verdict": words["moves_with"] if clear else words["none"],
        "direction": (words["same"] if rho > 0 else words["opposite"]) if clear else "",
        "seed": seed,
    }


# ---------------------------------------------------------------- one state's patterns


def _round(v: float | None, digits: int = 6) -> float | None:
    return None if v is None else round(float(v), digits)


def _observed_def(side: Any, ident: str) -> dict[str, Any]:
    ind = side.registry.indicators.get(ident)
    if ind is None:
        return {
            "id": ident,
            "title": ident,
            "unit": "",
            "period": "",
            "basis": "observed",
            "modeled": False,
            "formula": "",
            "source_ids": [],
        }
    return {
        "id": ident,
        "title": ind.title,
        "unit": ind.unit,
        "period": ind.period,
        "basis": ind.basis or "observed",
        "modeled": False,
        "formula": ind.formula,
        "source_ids": list(ind.sources),
    }


def _observed_values(side: Any, ident: str) -> dict[str, float | None]:
    return {r.geoid: r.value for r in side.records("county", indicator=ident)}


def modeled_side(
    state: str,
    ident: str,
    side: Any,
    *,
    settings: dict[str, Any],
    saved: Path | str | None = None,
) -> tuple[dict[str, float | None], dict[str, Any], str]:
    """A modeled county measure read from a finished, saved run; nothing is run.

    Args:
        state: Two-letter state code.
        ident: The pair side, ``run:<id>``; ``<id>`` is defined under
            ``modeled_measures`` in ``patterns.yaml``.
        side: The state's opened context (for the denominator: the 2020 Census
            homes carried as ``n`` by the denominator indicator).
        settings: Patterns settings.
        saved: The static data folder holding the saved runs (default
            ``saved_runs`` in settings, relative to the repository).

    Returns:
        ``(values, definition, missing)``: ``{county: value per 1,000 homes}``
        (``None`` where either part is missing), the side's definition (with
        the run's seed, draws and fingerprints), and ``""`` or the words for
        what is missing.
    """
    from visionhousing.api.answers import StaticReader, UnavailableError
    from visionhousing.ledger.loader import ROOT

    spec = (settings.get("modeled_measures") or {})[ident[len(RUN_PREFIX) :]]
    defn = {
        "id": ident,
        "title": spec["title"],
        "unit": spec["unit"],
        "period": spec["period"],
        "basis": "modeled",
        "modeled": True,
        "formula": spec["formula"],
        "source_ids": [],
    }
    folder = Path(saved) if saved is not None else ROOT / str(settings["saved_runs"])
    reform = str(spec["reform"])
    try:
        run = StaticReader.from_folder(folder).run(
            {"state": state, "reforms": [reform], "overrides": {}, "preset": "central"}
        )
        counties = run["reform_results"][reform]["counties"]
    except (UnavailableError, KeyError, TypeError):
        return {}, defn, str(spec["not_saved"])
    homes = {r.geoid: r.n for r in side.records("county", indicator=spec["denominator"])}
    values: dict[str, float | None] = {}
    sources: set[str] = set()
    assumptions: set[str] = set()
    for geoid, rec in counties.items():
        h, mid = homes.get(geoid), (rec or {}).get("p50")
        ok = h and mid is not None and np.isfinite(mid)
        values[geoid] = float(mid) * 1000.0 / float(h) if ok else None
        sources |= set(rec.get("source_ids") or [])
        assumptions |= set(rec.get("assumption_ids") or [])
    defn.update(
        source_ids=sorted(sources),
        assumption_ids=sorted(assumptions),
        run={
            "reform": reform,
            "seed": run.get("seed"),
            "draws": run.get("draws"),
            "hashes": run.get("hashes") or {},
        },
    )
    return values, defn, ""


def _critical_for(n: int, s: dict[str, Any], *, cache: dict[int, float]) -> float:
    """The critical value for ``n`` counties, seeded by ``seed + n`` (one figure per n)."""
    if n not in cache:
        cache[n] = critical_value(
            n,
            alpha=float(s["critical_alpha"]),
            draws=int(s["permutation_draws"]),
            seed=int(s["seed"]) + n,
        )
    return cache[n]


def _sentence(rec: dict[str, Any], s: dict[str, Any], xt: str, yt: str) -> str:
    words, sent = s["words"], s["sentences"]
    if rec.get("rho") is None:
        return sent["too_few"].format(n=rec["n"], min=int(s.get("min_counties", 8)))
    if rec["verdict"] == words["moves_with"]:
        return sent["moves"].format(n=rec["n"], x=xt, y=yt, direction=rec["direction"])
    return sent["none"].format(n=rec["n"], x=xt, y=yt)


def _points(geoids: list[str], x: dict[str, Any], y: dict[str, Any]) -> list[dict[str, Any]]:
    both = sorted(g for g in geoids if x.get(g) is not None and y.get(g) is not None)
    if not both:
        return []
    rx = _ranks(np.array([x[g] for g in both], dtype=float))
    ry = _ranks(np.array([y[g] for g in both], dtype=float))
    return [
        {
            "geoid": g,
            "x": _round(x[g]),
            "y": _round(y[g]),
            "rx": float(a),
            "ry": float(b),
        }
        for g, a, b in zip(both, rx, ry, strict=True)
    ]


def _matrix(pairs: list[dict[str, Any]], defs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Rows: the second measures; columns: the first measures; a cell: a declared pair id."""
    rows = list(dict.fromkeys(p["y"] for p in pairs))
    cols = list(dict.fromkeys(p["x"] for p in pairs))
    where = {(p["y"], p["x"]): p["id"] for p in pairs}

    def head(i: str) -> dict[str, Any]:
        d = defs[i]
        return {"id": i, "title": d["title"], "modeled": d["modeled"]}

    return {
        "rows": [head(r) for r in rows],
        "columns": [head(c) for c in cols],
        "cells": [[where.get((r, c)) for c in cols] for r in rows],
    }


def matches_declared(reply: dict[str, Any], block: dict[str, Any]) -> bool:
    """True when the reply holds exactly the declared pairs, in order, each once in the matrix."""
    declared = [p["id"] for p in block["pairs"]]
    shown = [p["id"] for p in reply.get("patterns") or []]
    cells = [c for row in (reply.get("matrix") or {}).get("cells") or [] for c in row if c]
    return shown == declared and sorted(cells) == sorted(declared)


def state_patterns(
    state: str,
    *,
    root: Path | str | None = None,
    saved: Path | str | None = None,
    path: Path | str | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Every declared pair across one state's counties (the API and static reply).

    The fingerprint is checked before anything is computed. Statuses:
    ``not_declared`` (no pairs, or the pairs changed), ``not_built`` (no
    context folder for the state), ``ok`` (each pair then has its own
    ``status``: ``ok`` or ``not_built`` with ``missing``).
    """
    from visionhousing.context.store import ContextNotBuiltError, open_state

    s = settings if settings is not None else load_settings()
    try:
        block = check(path)
    except NotDeclaredError as err:
        return {
            "status": "not_declared",
            "message": s.get("not_declared", err.message),
            "detail": err.message,
            "feeds_model": False,
            "pairs": [],
        }
    s = {**s, **{k: block["rule"][k] for k in RULE_KEYS}}  # the declared rule wins
    head = {
        "declared_on": str(block["declared_on"]),
        "sha256": block["sha256"],
        "rule_declared_on": str(block["rule_declared_on"]),
        "rule_note": block["rule_note"],
        "rule_sha256": block["rule_sha256"],
        "feeds_model": False,
        "badge": s["view"]["badge"],
        "view": s["view"],
        "settings": {
            k: s[k]
            for k in (
                "seed",
                "interval_level",
                "bootstrap_draws",
                "critical_alpha",
                "permutation_draws",
                "min_counties",
            )
        },
    }
    try:
        side = open_state(state, root)
    except ContextNotBuiltError as err:
        return {
            "status": "not_built",
            "state": err.state,
            "message": err.message,
            **head,
            "pairs": block["pairs"],
        }
    from visionhousing.context.indicators.screen import _county_names

    try:
        names = _county_names(side.state)
    except Exception:  # no pack on this computer: codes stand in for names
        names = {}
    values: dict[str, dict[str, float | None]] = {}
    defs: dict[str, dict[str, Any]] = {}
    missing: dict[str, str] = {}
    for ident in dict.fromkeys(i for p in block["pairs"] for i in (p["x"], p["y"])):
        if ident.startswith(RUN_PREFIX):
            values[ident], defs[ident], why = modeled_side(
                side.state, ident, side, settings=s, saved=saved
            )
        else:
            values[ident], defs[ident] = _observed_values(side, ident), _observed_def(side, ident)
            why = s["not_built_measure"].format(title=defs[ident]["title"])
        if not values[ident]:
            missing[ident] = why
    out = []
    crit: dict[int, float] = {}
    for pair in block["pairs"]:
        xd, yd = defs[pair["x"]], defs[pair["y"]]
        base = {**pair, "modeled": bool(xd["modeled"] or yd["modeled"])}
        gone = [missing[i] for i in (pair["x"], pair["y"]) if i in missing]
        if gone:
            out.append(
                {
                    **base,
                    "status": "not_built",
                    "missing": gone,
                    "message": s["not_built_pair"].format(missing="; ".join(gone)),
                    "caption": "",
                }
            )
            continue
        x, y = values[pair["x"]], values[pair["y"]]
        # One critical value per number of counties (seeded by n, not by pair), so two
        # pairs over the same counties print the same figure, and the words use that figure.
        rec = describe(
            pair, x, y, settings=s, names=names, critical=lambda n: _critical_for(n, s, cache=crit)
        )
        if rec.get("rho") is not None:
            rec["critical_seed"] = int(s["seed"]) + int(rec["n"])
        loo = rec.get("leave_one_out")
        if loo and loo.get("geoid"):
            loo["name"] = names.get(loo["geoid"], loo["geoid"])
            loo["sentence"] = s["sentences"]["leave_one_out"].format(
                name=loo["name"], rho=f"{loo['rho']:.2f}"
            )
        out.append(
            {
                **base,
                **rec,
                "status": "ok",
                "sentence": _sentence(rec, s, xd["title"], yd["title"]),
                "points": _points(sorted(set(x) | set(y)), x, y),
            }
        )
    reply = {
        "status": "ok",
        "state": side.state,
        **head,
        "patterns": out,
        "measures": defs,
        "names": {g: n for g, n in names.items() if g.startswith(str(side.state_fips or ""))},
        "matrix": _matrix(block["pairs"], defs),
    }
    if not matches_declared(reply, block):  # pragma: no cover - a guard, tested directly
        raise NotDeclaredError("the computed pairs are not the declared pairs")
    return reply


def write_static_patterns(
    state: str,
    out: Path | str,
    *,
    root: Path | str | None = None,
    saved: Path | str | None = None,
) -> dict[str, Any]:
    """Save ``<out>/<ST>/context_patterns.json`` (the reply of ``/context/patterns``).

    Returns ``{"written", "path", "bytes", "gzip_bytes"}``; nothing is written
    when the state's context is not built or no pairs are declared.
    """
    import gzip

    from visionhousing.context.store import state_dir, write_bytes

    reply = state_patterns(state, root=root, saved=saved)
    if reply.get("status") != "ok":
        return {"written": False, "message": reply.get("message", "")}
    text = json.dumps(reply, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    data = (text + "\n").encode("utf-8")
    target = state_dir(state, out) / STATIC_FILE
    write_bytes(target, data)
    return {
        "written": True,
        "path": str(target),
        "bytes": len(data),
        "gzip_bytes": len(gzip.compress(data, 6, mtime=0)),
    }
