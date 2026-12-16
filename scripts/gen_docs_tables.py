"""Regenerate the generated tables in the project documents.

Why: every table of sources, licences and assumptions in the documents must match
the repository's own records. Typing them by hand would let them drift. This
script writes them from those records instead.

What it fills (only the text between ``<!-- generated: NAME -->`` and
``<!-- /generated: NAME -->`` is ever changed):

- ``README.md``: the Pennsylvania results (baseline, the five benchmarks, all five
  together) with the headline scope line and the restatement link, from the saved runs.
- ``DATA_PROVENANCE.md``: the source table, from ``provenance_rows()`` and the
  source registry, and the calibration tables, from the ``provenance`` part of
  each file in ``assumptions/calibration/``.
- ``DISCLOSURES.md``: the dependency table, licence exceptions, composite licences
  and browser libraries, from ``uv.lock``, ``web/package.json`` and
  ``web/package-lock.json``, and the dataset licences, from the registry and the
  calibration files. Python licences come from ``scripts/licence_audit.py`` when it
  can be imported, else straight from ``importlib.metadata``.
- ``docs/MODEL_AND_ASSUMPTIONS.md`` (the Overview, kept under the 25-page limit): the
  key-assumption table and the ledger summary, from ``assumptions/parameters.yaml``;
  the local zoning readings per state, from ``assumptions/law/``; the thin-data state
  comparison (section 3.4), from the engine runs and report cards
  saved for the static site in ``web/public/data/`` (committed, so the check needs no
  fetched data); and, from the same saved files, the baseline rule contest, the
  headline results and the top inputs per reform.
- ``docs/TECHNICAL_APPENDIX.md``: the full assumption tables (every ledger entry), the
  inputs each thin-data state fell back on, the yearly split of the results, and the
  Massachusetts and Wyoming headline results (appendix G.3 and G.4), from their saved runs.
- ``docs/POLICY_SCENARIO_COMPARISON.md``: Pennsylvania's headline results, the package
  arithmetic, the top input per reform and the ADU-or-fees ranking test, from the same saved
  runs (other states: the Overview, section 3.4, and Technical Appendix G).
- ``docs/methods/tod.md`` and Technical Appendix G: one line per state whose transit-oriented
  density result is not shown or adds no homes, from each saved TOD run's status view.
- Overview section 2 and Technical Appendix G: the ledger's evidence counts
  (``assumptions/parameters.yaml``) and the state input matrix (what kind of evidence stands
  behind each key input, per state). Appendix B also holds the baseline under each rule and
  the reconciliation with each state's own yearly totals.
  Technical Appendix D and G: the existing fee and parking variants beside their benchmark
  (``PA/alternatives.json``) and every saved state's middle and likely range per reform.
- ``docs/methods/county_model.md``, ``docs/modules/context_county_model.md``, appendix F.5,
  Overview 4.8 and ``docs/USER_GUIDE.md``: the national county model's findings, tests and
  state comparison, from ``web/public/data/US/county_model.json``, its settings and its
  results file (``assumptions/context/``).
- ``docs/methods/ask_assistant.md`` and ``docs/modules/ask.md``: the optional Ask
  assistant's model and limits (``assumptions/ask/settings.yaml``), its tools
  (``assumptions/ask/tools.yaml`` and the tool modules), the question set and its targets
  (``assumptions/ask/questions/``, ``assumptions/ask/eval.yaml``) and the latest live score
  saved in ``docs/ask_eval/<run id>/`` (``run.json``, ``score.json``); "not run yet" when
  none is saved.
- ``docs/restatement_2026-12.md``: the restatement's old -> new table and its cause
  lines, from ``docs/restatement_2026-12.json`` (written by ``scripts/restatement.py
  --step table``) and ``assumptions/restatement_causes.yaml``.

When the static export is refreshed (``make export-static``), rerun this script and
every results table follows it.

The output depends only on files in the repository and on the installed package
metadata. It does not read ``data/manifest.json``, because that file exists only
on a machine that has fetched the data. Running it twice gives the same files.

Usage: ``uv run python scripts/gen_docs_tables.py [--check] [--root PATH]``.
``--check`` writes nothing and exits 1 if any block differs from what it would write.
"""

from __future__ import annotations

import argparse
import calendar
import json
import re
import sys
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from importlib import metadata
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent

try:  # the audit's own licence logic, so the table and the audit always agree
    import licence_audit as _audit
except ImportError:  # pragma: no cover - only when scripts/ is not on the path
    _audit = None

try:  # the restatement's own table writer, so the document and its table always agree
    import restatement as _restate
except ImportError:  # pragma: no cover - only when scripts/ is not on the path
    _restate = None

try:  # the secret scan, to mark long public web addresses it would mistake for keys
    import secret_scan as _scan
except ImportError:  # pragma: no cover - only when scripts/ is not on the path
    _scan = None

URL = re.compile(r"https?://[^\s)]+")
ALLOW_URL = " <!-- secret-scan: allow (public web address) -->"

RUN_TIME = "run time"
CITED_ONLY = "Cited only. No data from it is kept."
BROWSER = "browser"


class BlockError(ValueError):
    """A document is missing a generated block's start or end marker."""


# --------------------------------------------------------------------------- blocks


def block_pattern(name: str) -> re.Pattern[str]:
    """Return the pattern matching one generated block, markers included."""
    n = re.escape(name)
    return re.compile(rf"<!-- generated: {n} -->\n.*?<!-- /generated: {n} -->", re.DOTALL)


def replace_block(text: str, name: str, body: str) -> str:
    """Replace the body of the block ``name`` in ``text``; everything else is kept.

    Raises:
        BlockError: The block's markers are missing or appear more than once.
    """
    pattern = block_pattern(name)
    found = pattern.findall(text)
    if len(found) != 1:
        raise BlockError(f"block '{name}': expected one start and end marker, found {len(found)}")
    inner = mark_public_urls(body.strip("\n"))
    new = f"<!-- generated: {name} -->\n{inner}\n<!-- /generated: {name} -->"
    return pattern.sub(lambda _m: new, text)


def mark_public_urls(body: str) -> str:
    """Excuse a line from the secret scan only when its sole findings are inside web addresses.

    A long address path can look like a random key to the scan. Each such line gets
    the scan's allow marker. A line that would still be flagged with every address
    removed is left as it is, so a real key is never excused.
    """
    if _scan is None:  # pragma: no cover
        return body
    out = []
    for line in body.split("\n"):
        if _scan.scan_text("doc", line, []) and not _scan.scan_text("doc", URL.sub("", line), []):
            line += ALLOW_URL
        out.append(line)
    return "\n".join(out)


def cell(value: Any) -> str:
    """Make one Markdown table cell: one line, pipes escaped."""
    text = " ".join(str(value).split())
    return text.replace("|", "\\|") or "-"


def table(header: list[str], rows: Iterable[Iterable[Any]]) -> str:
    """Render a Markdown table."""
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def number(value: float) -> str:
    """Show a ledger number plainly: whole numbers with thousands commas, others to 6 digits."""
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:.6g}"


def shown(value: float) -> str:
    """A result (homes added, homes permitted) by the one display rule the screens use.

    Three significant figures, written whole from 1 up (``explain.numbers.count``), so a
    document table prints the same text as the screens, briefs and slides. Formulas, the
    baseline card's diagnostics and data totals keep :func:`number` (exact values).
    """
    from visionhousing.explain.numbers import count

    return count(float(value))


def shown_pct(value: float) -> str:
    """A percent of the baseline by the same display rule (``explain.numbers.show``, unit %).

    ``0.649`` -> ``0.649%``, ``1.114`` -> ``1.11%``: three significant figures, as the
    screens print the same record, so a small share never reads as ``0.0%``.
    """
    from visionhousing.explain.numbers import show

    return show(float(value), "%")


def plain(value: float) -> str:
    """Show an input value plainly, never in exponent form: ``1,000``, ``0.035``, ``12.5``."""
    v = float(value)
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    text = f"{v:.3g}"
    if "e" in text:  # very small values: fixed notation, trailing zeros dropped
        text = f"{v:.6f}".rstrip("0").rstrip(".")
    return text


def link(text: str, url: str | None) -> str:
    """Return a Markdown link, or the text alone when there is no address."""
    return f"[{text}]({url})" if url else text


# --------------------------------------------------------------------------- inputs


def registry_path(root: Path) -> Path:
    """Return the source registry path under ``root``."""
    return root / "src" / "visionhousing" / "data" / "sources.yaml"


def load_calibrations(root: Path) -> list[tuple[str, dict[str, Any]]]:
    """Read every calibration file, sorted by file name, as ``(file name, content)``."""
    folder = root / "assumptions" / "calibration"
    return [
        (p.name, yaml.safe_load(p.read_text(encoding="utf-8")))
        for p in sorted(folder.glob("*.yaml"))
    ]


def uv_groups(lock: dict[str, Any], project: str = "visionhousing") -> dict[str, list[str]]:
    """Return, for each locked package, the dependency groups that pull it in.

    A package reached from the project's own dependencies is "run time". One
    reached only from a dependency group (build, dev, spatial, research) carries
    that group's name; one reached from an optional extra (``geo``) carries
    "geo (extra)". Packages reached from several get every name, in order.
    """
    packages = {p["name"]: p for p in lock.get("package", [])}
    root = packages.get(project, {})
    starts: dict[str, list[str]] = {RUN_TIME: [d["name"] for d in root.get("dependencies", [])]}
    for group, deps in sorted(root.get("dev-dependencies", {}).items()):
        starts[group] = [d["name"] for d in deps]
    for extra, deps in sorted(root.get("optional-dependencies", {}).items()):
        starts[f"{extra} (extra)"] = [d["name"] for d in deps]
    found: dict[str, list[str]] = {}
    for group, first in starts.items():
        seen: set[str] = set()
        todo = list(first)
        while todo:
            name = todo.pop()
            if name in seen or name == project:
                continue
            seen.add(name)
            todo += [d["name"] for d in packages.get(name, {}).get("dependencies", [])]
        for name in seen:
            found.setdefault(name, []).append(group)
    return found


def _metadata_licence(name: str) -> str:
    """Fallback when the audit cannot be imported: read the declared licence directly."""
    try:
        meta = metadata.metadata(name)
    except metadata.PackageNotFoundError:
        return "not installed"
    expression = (meta.get("License-Expression") or "").strip()
    if expression:
        return expression
    short = (meta.get("License") or "").strip()
    if short and "\n" not in short and len(short) <= 80:
        return short
    classifiers = [
        c.split("::")[-1].strip()
        for c in (meta.get_all("Classifier") or [])
        if c.startswith("License ::") and c.strip() != "License :: OSI Approved"
    ]
    return " OR ".join(classifiers) or "not declared"


def python_findings(root: Path) -> list[dict[str, Any]]:
    """List every locked Python package with its version, groups, licence and verdict."""
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    groups = uv_groups(lock)
    locked = [
        (p["name"], p.get("version", "")) for p in lock.get("package", []) if p["name"] in groups
    ]
    rows = []
    if _audit is not None:
        for f in _audit.audit_python(locked):
            rows.append(
                {
                    "name": f.name,
                    "version": f.version,
                    "groups": groups.get(f.name, []),
                    "licence": f.expression or "not declared",
                    "ok": f.ok,
                    "notes": f.notes,
                }
            )
    else:  # pragma: no cover - exercised only without scripts/ on the path
        for name, version in locked:
            rows.append(
                {
                    "name": name,
                    "version": version,
                    "groups": groups.get(name, []),
                    "licence": _metadata_licence(name),
                    "ok": None,
                    "notes": [],
                }
            )
    return sorted(rows, key=lambda r: r["name"].lower())


def npm_findings(root: Path) -> list[dict[str, Any]]:
    """List every package in the npm lockfile, marking which direct library brings it."""
    manifest = json.loads((root / "web" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((root / "web" / "package-lock.json").read_text(encoding="utf-8"))
    packages = {
        key.split("node_modules/")[-1]: info
        for key, info in lock.get("packages", {}).items()
        if key
    }
    direct = sorted(manifest.get("dependencies", {}))
    dev_direct = set(manifest.get("devDependencies", {}))
    parent: dict[str, str] = {}
    for top in direct:
        todo = list(packages.get(top, {}).get("dependencies", {}))
        while todo:
            name = todo.pop()
            if name in direct or name in parent:
                continue
            parent[name] = top
            todo += list(packages.get(name, {}).get("dependencies", {}))
    rows = []
    for name, info in sorted(packages.items()):
        raw = info.get("license", "")
        expression = raw.get("type", "") if isinstance(raw, dict) else str(raw)
        ok, notes = _audit.evaluate(expression) if _audit and expression else (None, [])
        if info.get("dev"):  # the build tool (Vite) and what it needs; not in the page
            group = "web build" if name in dev_direct else "web build, inside vite"
        else:
            group = (
                BROWSER if name in direct else f"{BROWSER}, inside {parent.get(name, 'a library')}"
            )
        rows.append(
            {
                "name": name,
                "version": info.get("version", ""),
                "groups": [group],
                "licence": expression or "not declared",
                "ok": ok,
                "notes": notes,
                "direct": name in direct,
                "resolved": info.get("resolved", ""),
                "integrity": info.get("integrity", ""),
            }
        )
    return rows


# --------------------------------------------------------------------------- DATA_PROVENANCE.md


NOT_CHECKED = "not fetched by script; no address check recorded"
"""The "Address checked" cell of a registry row with no ``checked_on`` (read outside the
product, or never fetched: its notes say why)."""


def provenance_table(root: Path) -> str:
    """The source table: one row per registry source, from ``provenance_rows()``."""
    from visionhousing.data.manifest import provenance_rows
    from visionhousing.data.registry import load_registry

    sources = load_registry(registry_path(root))
    rows = provenance_rows(sources, entries=[])
    out = []
    for row in rows:
        checked = sources[row.id].checked_on
        out.append(
            [
                f"**{row.source}** (`{row.id}`)",
                row.version,
                checked.isoformat() if checked else NOT_CHECKED,
                f"{row.licence} ({link('terms', row.terms)})",
                row.cleaning,
                row.limits,
            ]
        )
    note = (
        f"*{len(rows)} sources, in registry order. Generated from `provenance_rows()` and "
        "`src/visionhousing/data/sources.yaml`.*"
    )
    header = ["Source", "Version", "Address checked", "Licence", "Cleaning", "Limits"]
    return note + "\n\n" + table(header, out)


FEED_TERMS_STATES = ("MI", "NC", "OH", "WA")
"""States whose read feeds with no terms page are listed in DATA_PROVENANCE.md."""


def feeds_without_terms(root: Path) -> str:
    """Feeds the build reads (``read: true``) with no terms page found, by state.

    From ``assumptions/transit_feeds.yaml``: a feed counts when it is read and its legal
    record has no ``terms_url``. "No terms page found" is not the same as terms read and
    found to allow reuse.
    """
    path = root / "assumptions" / "transit_feeds.yaml"
    data = (yaml.safe_load(path.read_text("utf-8")) or {}) if path.is_file() else {}
    by_state: dict[str, list[str]] = {}
    for feed in data.get("feeds") or []:
        legal = feed.get("legal") or {}
        if feed.get("read") is True and not (legal.get("terms_url") or feed.get("terms_url")):
            by_state.setdefault(str(feed.get("state")), []).append(str(feed.get("agency")))
    parts = [
        f"{_STATE_NAMES.get(st, st)} ({number(len(by_state[st]))}): " + "; ".join(by_state[st])
        for st in FEED_TERMS_STATES
        if by_state.get(st)
    ]
    note = (
        "*Generated from `assumptions/transit_feeds.yaml` (feeds with `read: true` and no "
        "`terms_url`).*"
    )
    if not parts:
        return note + " No such feed is read."
    return (
        note + " Feeds read from the Transitland Atlas list with no terms page found (no terms "
        "were found attached to the feed or its catalogue entry, which is not the same as "
        "terms read and found to allow reuse): " + ". ".join(parts) + "."
    )


def _header_comment(path: Path) -> tuple[str, str]:
    """A YAML file's opening comment as ``(title, the rest)``; empty strings when it has none.

    The title is the first comment line up to any bracket; the rest is the remaining
    comment lines joined. Used for generated calibration files that carry no provenance.
    """
    if not path.is_file():
        return "", ""
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        lines.append(line.lstrip("#").strip())
    if not lines:
        return "", ""
    first = lines[0]
    title = first.split(" (", 1)[0].rstrip(".")
    after = first.split(")", 1)[1] if " (" in first and ")" in first else first[len(title) :]
    rest = (after.strip(" .") + " " + " ".join(lines[1:])).strip()
    return title, rest


def calibration_provenance(root: Path) -> str:
    """One section per calibration file: what it is, its sources and their terms, its limits."""
    parts = []
    for file_name, data in load_calibrations(root):
        prov = data.get("provenance", {})
        sets = data.get("parameter", data.get("id", ""))
        # A file with no label, id or provenance (an engine output such as the uncertainty
        # structure) is described by its own header comment, never by an empty "Sets ``".
        head = _header_comment(root / "assumptions" / "calibration" / file_name)
        title = data.get("label") or (f"Sets `{sets}`" if sets else head[0] or file_name)
        lines = [f"#### `{file_name}`: {cell(title)}", ""]
        ident = f" (id `{data['id']}`)" if data.get("id") else ""
        lines.append(f"- File: `assumptions/calibration/{file_name}`{ident}")
        if data.get("parameter"):
            lines.append(f"- Sets: ledger parameter `{data['parameter']}`")
        if data.get("also"):
            names = ", ".join(f"`{k}`" for k in data["also"])
            lines.append(f"- Also sets: {names}")
        if data.get("state"):
            lines.append(f"- Applies to: {data['state']} runs only")
        when = prov.get("measured_on") or prov.get("read_between")
        if when:
            lines.append(f"- Measured or read: {when}")
        lines.append(f"- What it is: {cell(prov.get('summary', '') or head[1] or '-')}")
        if prov.get("method"):
            lines.append(f"- Method: {cell(prov['method'])}")
        lines.append("")
        source_rows = [
            [
                s.get("id", ""),
                link(cell(s.get("citation", "")), s.get("url")),
                s.get("licence") or CITED_ONLY,
            ]
            for s in prov.get("sources", [])
        ]
        if source_rows:
            lines.append(table(["Source id", "Source", "Licence or terms"], source_rows))
        else:
            lines.append("No outside source: it is computed from the tool's own runs and records.")
        samples = prov.get("samples", [])
        if samples:
            lines.append("")
            lines.append(
                table(
                    ["Sample", "Lots", "Note"],
                    [
                        [s.get("place", ""), number(s.get("lots", 0)), s.get("note", "")]
                        for s in samples
                    ],
                )
            )
        limits = prov.get("limits") or data.get("limits") or []
        if limits:
            lines.append("")
            lines.append("Limits:")
            lines.append("")
            lines += [f"- {cell(item)}" for item in limits]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


# --------------------------------------------------------------------------- DISCLOSURES.md


def dependency_table(root: Path) -> str:
    """Every locked Python and npm package with its version, group and licence."""
    py = python_findings(root)
    npm = npm_findings(root)
    rows = [["Python", r["name"], r["version"], ", ".join(r["groups"]), r["licence"]] for r in py]
    rows += [["npm", r["name"], r["version"], ", ".join(r["groups"]), r["licence"]] for r in npm]
    source = "`scripts/licence_audit.py`" if _audit else "`importlib.metadata`"
    note = (
        f"*{len(py)} Python packages from `uv.lock` and {len(npm)} npm packages from "
        f"`web/package-lock.json`. Licences read by {source}. The project itself is not listed.*"
    )
    return note + "\n\n" + table(["Ecosystem", "Package", "Version", "Group", "Licence"], rows)


def licence_exceptions(root: Path) -> str:
    """Packages the audit does not accept, or packages accepted only from a reviewed table."""
    rows = []
    for r in python_findings(root) + npm_findings(root):
        if r["ok"] is False:
            rows.append([r["name"], r["version"], r["licence"], " / ".join(r["notes"])])
    reviewed = [r for r in python_findings(root) if any("reviewed table" in n for n in r["notes"])]
    parts = []
    if rows:
        parts.append(table(["Package", "Version", "Licence", "Why it fails"], rows))
    else:
        parts.append("None. Every locked package passes the licence audit.")
    if reviewed:
        names = ", ".join(f"`{r['name']}` {r['version']} ({r['licence']})" for r in reviewed)
        parts.append(
            f"Installed only on other platforms, so the licence comes from the audit's "
            f"hand-checked table: {names}."
        )
    return "\n\n".join(parts)


def composite_licences(root: Path) -> str:
    """Packages whose declared licence joins several licences with AND, OR or WITH."""
    joined = re.compile(r"\b(AND|OR|WITH)\b")
    rows = [
        [r["name"], r["version"], r["licence"]]
        for r in python_findings(root) + npm_findings(root)
        if joined.search(r["licence"])
    ]
    if not rows:
        return "None."
    return table(["Package", "Version", "Full licence expression"], rows)


def browser_libraries(root: Path) -> str:
    """The libraries pinned in ``web/package.json``: version, licence, where and how checked."""
    rows = []
    for r in npm_findings(root):
        if not r["direct"]:
            continue
        host = re.sub(r"^https://([^/]+)/.*$", r"\1", r["resolved"]) or "-"
        algorithm = r["integrity"].split("-", 1)[0].upper() if r["integrity"] else "none"
        rows.append([r["name"], r["version"], r["licence"], host, algorithm])
    header = ["Library", "Version", "Licence", "Downloaded from", "Integrity check"]
    return table(header, rows)


def dataset_licences(root: Path) -> str:
    """Every dataset once: the registry's sources, then each calibration file's sources.

    A calibration source whose ``id`` is already listed (a registry row, or an earlier
    calibration file) gets no row of its own: the listed row names the calibration
    files that use it, so each dataset shows one row.
    """
    from visionhousing.data.registry import load_registry

    registry = load_registry(registry_path(root))
    rows = [[s.name, s.publisher, s.licence, link("terms", s.terms_url)] for s in registry.values()]
    row_of = {sid: i for i, sid in enumerate(registry)}
    used_in: dict[int, list[str]] = {}
    for file_name, data in load_calibrations(root):
        for s in data.get("provenance", {}).get("sources", []):
            sid = s.get("id")
            if sid and sid in row_of:
                files = used_in.setdefault(row_of[sid], [])
                if file_name not in files:
                    files.append(file_name)
                continue
            if sid:
                row_of[sid] = len(rows)
                used_in[len(rows)] = [file_name]
            rows.append(
                [
                    link(cell(s.get("citation", "")), s.get("url")),
                    f"calibration file `{file_name}`",
                    s.get("licence") or CITED_ONLY,
                    "-",
                ]
            )
    for i, files in used_in.items():
        names = ", ".join(f"`{f}`" for f in files)
        if i < len(registry):
            rows[i][1] = f"{rows[i][1]}; also used in calibration file(s) {names}"
        else:
            rows[i][1] = f"calibration file(s) {names}"
    return table(["Dataset", "Publisher or use", "Licence", "Terms page"], rows)


# ------------------------------------------------------------------ MODEL_AND_ASSUMPTIONS.md


def _ledger(root: Path) -> Any:
    from visionhousing.ledger.loader import load_ledger

    return load_ledger(root / "assumptions" / "parameters.yaml")


def _range_cells(p: Any) -> list[str]:
    return [number(p.central), number(p.low), number(p.high), p.unit]


def assumption_table_sourced(root: Path) -> str:
    """Ledger entries of kind sourced or benchmark."""
    rows = []
    for pid, p in sorted(_ledger(root).items()):
        if p.kind not in {"sourced", "benchmark"}:
            continue
        sources = ", ".join(link(s.id, s.url) for s in p.source) or "-"
        rows.append([f"`{pid}`", p.label, *_range_cells(p), sources, p.status])
    header = ["Id", "Label", "Central", "Low", "High", "Unit", "Source", "Status"]
    return table(header, rows)


def assumption_table_judgement(root: Path) -> str:
    """Ledger entries of kind judgement or calibrated."""
    rows = []
    for pid, p in sorted(_ledger(root).items()):
        if p.kind not in {"judgement", "calibrated"}:
            continue
        rows.append([f"`{pid}`", p.label, *_range_cells(p), p.rationale, p.revisit])
    header = ["Id", "Label", "Central", "Low", "High", "Unit", "Rationale", "Revisit"]
    return table(header, rows)


KEY_ASSUMPTIONS = (
    "adu.unit_size_sqft",
    "adu.already_legal_share",
    "adu.takeup_feasible_annual",
    "adu.nonfinancial_share",
    "adu.hard_cost_per_sqft",
    "missing_middle.sf_only_zoned_share",
    "missing_middle.redevelopment_hazard_annual",
    "missing_middle.cap_rate",
    "parking.transit_bus_min_departures",
    "parking.transit_rail_radius_miles",
    "parking.transit_bus_radius_miles",
    "tod.upzoned_far",
    "multifamily.cap_rate",
    "parking.share_still_built_transit_rich",
    "parking.share_still_built_elsewhere",
    "supply.elasticity_medium_run",
    "supply.saving_passthrough_k",
    "fees.passthrough_k",
)
"""The ledger entries the Overview shows in full: the benchmark choices the team made and
the inputs that move the results most. Every other entry is in the Technical Appendix."""


def key_assumptions(root: Path) -> str:
    """The key ledger entries with their range, kind and rationale, in a fixed order."""
    ledger = _ledger(root)
    rows, missing = [], []
    for pid in KEY_ASSUMPTIONS:
        if pid not in ledger:
            missing.append(pid)
            continue
        p = ledger[pid]
        rows.append([f"`{pid}`", p.label, *_range_cells(p), p.kind, p.rationale])
    header = ["Id", "Label", "Central", "Low", "High", "Unit", "Kind", "Rationale"]
    out = table(header, rows)
    if missing:
        out += "\n\n*Not in the ledger: " + ", ".join(f"`{m}`" for m in missing) + ".*"
    return out


def ledger_summary(root: Path) -> str:
    """Counts of ledger entries by kind and by status, and the ledger fingerprint."""
    ledger = _ledger(root)
    kinds = Counter(p.kind for _, p in ledger.items())
    statuses = Counter(p.status for _, p in ledger.items())
    rows = [["kind", k, number(n)] for k, n in sorted(kinds.items())]
    rows += [["status", s, number(n)] for s, n in sorted(statuses.items())]
    rows.append(["all", "entries", number(len(ledger))])
    note = f"*Ledger fingerprint `{ledger.short_hash()}`.*"
    return table(["Count by", "Value", "Entries"], rows) + "\n\n" + note


SPARSE_STATES = ("PA", "VT")
"""The full-data state and the thin-data state compared in section 3.4."""
SPARSE_RUNS = ("baseline", "adu", "missing_middle", "tod", "parking", "fees", "package")


def _saved_run(root: Path, state: str, key: str) -> dict[str, Any] | None:
    """One saved engine run from the static-site export (unpacked), or None if absent."""
    path = root / "web" / "public" / "data" / state / "runs" / f"{key}.json"
    if not path.is_file():
        return None
    from visionhousing.export_static import read_saved

    return read_saved(path)


def _run_range(run: dict[str, Any], key: str) -> dict[str, Any]:
    """The range a run reports: the baseline for ``baseline``, else the added units."""
    if key == "baseline":
        return run["baseline"]
    if key == "package":
        return run["package"]["combined"]
    return run["reform_results"][key]["added"]


def _run_pct(run: dict[str, Any], key: str) -> dict[str, Any] | None:
    """The run's own percent-of-baseline record (per-draw ``pct_change``), or None.

    The share is read, never rebuilt from two middles: the P50 of added units divided by
    the P50 of the baseline is not the middle of the per-draw shares.
    """
    if key == "baseline":
        return None
    if key == "package":
        return run["package"].get("pct_change")
    return run["reform_results"][key].get("pct_change")


def _width(r: dict[str, Any]) -> float | None:
    """Range width as a multiple of the middle value: (P90 - P10) / P50."""
    p10, p50, p90 = r.get("p10"), r.get("p50"), r.get("p90")
    if p10 is None or p50 is None or p90 is None or not p50:
        return None
    return (p90 - p10) / abs(p50)


def sparse_state_comparison(root: Path) -> str:
    """Likely ranges, Pennsylvania against Vermont, from the saved default engine runs."""
    a, b = SPARSE_STATES
    rows = []
    for key in SPARSE_RUNS:
        runs = {st: _saved_run(root, st, key) for st in SPARSE_STATES}
        if any(r is None for r in runs.values()):
            continue
        ranges = {st: _run_range(r, key) for st, r in runs.items()}
        pcts = {st: _run_pct(r, key) for st, r in runs.items()}
        widths = {st: _width(ranges[st]) for st in SPARSE_STATES}
        cells = [
            runs[a]["reform_results"][key]["title"]
            if key in runs[a]["reform_results"]
            else ("Baseline (no change)" if key == "baseline" else "All five together")
        ]
        for st in SPARSE_STATES:
            r = ranges[st]
            pct = pcts[st]
            share = (
                "" if not pct or pct.get("p50") is None
                else f" ({shown_pct(pct['p50'])} of baseline)"
            )  # fmt: skip
            cells.append(f"{shown(r['p10'])} to {shown(r['p90'])}, middle {shown(r['p50'])}{share}")
            cells.append("-" if widths[st] is None else f"{widths[st]:.2f}")
        ratio = (widths[b] / widths[a]) if widths[a] and widths[b] is not None else None
        cells.append("-" if ratio is None else f"{ratio:.2f}x")
        rows.append(cells)
    if not rows:
        return (
            "*No saved runs for both states: run `make export-static` for each, then this script.*"
        )
    header = [
        "Run",
        f"{a} likely range (units, 2027-2031)",
        f"{a} width",
        f"{b} likely range (units, 2027-2031)",
        f"{b} width",
        f"{b} width / {a} width",
    ]
    note = (
        "*Generated from the default runs saved in `web/public/data/{PA,VT}/runs/` "
        "(seed 0, default draws). Width = (P90 - P10) / P50. Added units for a reform; "
        "permitted units for the baseline. The percent of baseline is the run's own "
        "per-draw record (`pct_change`, the middle of 100 x added / baseline in each draw), "
        "not one middle divided by another.*"
    )
    return note + "\n\n" + table(header, rows)


_THIN_MARKERS = (
    "borrowed",
    "national default",
    "BLS published",
    "imputation",
    "data in this pack",
    "from state law",
)


def sparse_state_inputs(root: Path) -> str:
    """Report-card rows, Pennsylvania against Vermont, from the saved static-site cards."""
    a, b = SPARSE_STATES
    cards = {}
    for st in SPARSE_STATES:
        path = root / "web" / "public" / "data" / st / "report-card.json"
        if not path.is_file():
            return "*No saved report cards for both states: run `make export-static` for each.*"
        cards[st] = {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))["inputs"]}

    def status(r: dict[str, Any]) -> str:
        cov = "" if r.get("coverage") is None else f", {100 * r['coverage']:.0f}% filled"
        return f"{r['status']} (tier {r['tier']}{cov})"

    rows = []
    for ident, ra in cards[a].items():
        rb = cards[b].get(ident)
        if rb is None:
            continue
        notes = [t for t in rb["limits"] if any(m in t for m in _THIN_MARKERS)]
        if status(ra) == status(rb) and not notes:
            continue
        rows.append([ra["label"], status(ra), status(rb), " ".join(notes) or "-"])
    note = (
        f"*Generated from `web/public/data/{{{a},{b}}}/report-card.json`. Only inputs that "
        f"differ, or that the {b} card flags as thinner, are listed.*"
    )
    return note + "\n\n" + table(["Input", a, b, f"What is thinner in {b}"], rows)


# ------------------------------------------------- headline results (saved static-site runs)

BILLS = ("pa_hb2186", "pa_sb1346")
"""Pennsylvania bill runs the static export saves beside the benchmark runs."""
BENCHMARKS = ("adu", "missing_middle", "tod", "parking", "fees")


def _saved_json(root: Path, rel: str) -> Any:
    """One saved static-site file under ``web/public/data/`` (unpacked), or None if absent."""
    path = root / "web" / "public" / "data" / rel
    if not path.is_file():
        return None
    from visionhousing.export_static import read_saved

    return read_saved(path)


def _span(r: dict[str, Any] | None) -> str:
    """``P10 to P90 (middle P50)`` by the display rule (:func:`shown`), or ``-``."""
    if not r or r.get("p50") is None:
        return "-"
    lo, mid, hi = (shown(r[k]) for k in ("p10", "p50", "p90"))
    return f"{lo} to {hi} (middle {mid})"


def _pct_span(r: dict[str, Any] | None) -> str:
    """A percent-of-baseline record as ``P10% to P90% (middle P50%)``, or ``-``."""
    if not r or r.get("p50") is None:
        return "-"
    lo, mid, hi = (shown_pct(r[k]) for k in ("p10", "p50", "p90"))
    return f"{lo} to {hi} (middle {mid})"


def _run_stamp(run: dict[str, Any], folder: str) -> str:
    """The note under a results table: where it came from, and whether it is current."""
    note = (
        f"*Generated from the default runs saved in `{folder}` (seed {run.get('seed')}, "
        f"{number(run.get('draws') or 0)} draws). Range = P10 to P90 of the draws: eight in "
        "ten simulated futures fall inside it. A reform's range is its likely range. The "
        "baseline's range is not called likely: its row says how often ranges like it caught "
        "the real total in the past."
    )
    if run.get("as_of"):
        note += f" Frozen as of {run['as_of']}."
    else:
        note += (
            " These saved runs were made before the current outcome rules (no as-of date in"
            " them), so they can differ from a live run; `make export-static` refreshes them."
        )
    return note + "*"


def _not_measured(o: dict[str, Any]) -> str | None:
    """The completeness label when a saved reform's statewide value is not measured, else None."""
    statewide = (o.get("status") or {}).get("statewide") or {}
    if statewide.get("shown") is not False:
        return None
    return str(statewide.get("label") or "too little of its input was measured")


def tod_status(state: str) -> Builder:
    """Whether transit-oriented density is measured statewide in a state, from its saved run.

    Prints the saved run's own completeness label (the measured share of bus stops), the
    share needed to show a statewide range, the major stops found and the range it adds,
    so a sentence about the state never says "not measured" when the run measured it
    (independent review R4). Nothing is typed: every figure is the saved run's.
    """

    def build(root: Path) -> str:
        run = _saved_run(root, state, "tod")
        if run is None or "tod" not in (run.get("reform_results") or {}):
            return (
                f"*No saved transit-oriented density run for {state}: "
                f"run `make export-static STATE={state}`.*"
            )
        o = run["reform_results"]["tod"]
        status = o.get("status") or {}
        statewide = status.get("statewide") or {}
        st = status.get("state") or {}
        name = _STATE_NAMES.get(state, state)
        need = statewide.get("min_measured_share")
        need_text = (
            f"{100 * float(need):.0f}%" if need is not None else "the share set in the ledger"
        )
        head = f"*Generated from `web/public/data/{state}/runs/tod.json` (seed 0, 2,000 draws).* "
        label = str(statewide.get("label") or st.get("completeness") or "")
        if statewide.get("shown") is False:
            return head + (
                f"In {name}, transit-oriented density is **not measured** statewide ({label}; "
                f"{need_text} is needed). Measured part only: {_span(o.get('added'))}."
            )
        major = st.get("major_stops")
        added = o.get("added") or {}
        what = (
            "adds no homes in its likely range (0 to 0)"
            if added.get("p90") == 0
            else f"adds {_span(added)} homes"
        )
        return head + (
            f"In {name}, transit-oriented density is **measured** statewide ({label}; "
            f"{need_text} is needed to show a statewide range). "
            + (
                f"{number(major)} stops qualify as major transit stops; "
                if major is not None
                else ""
            )
            + f"the reform {what}."
        )

    return build


RESTATEMENT_DOC = "docs/restatement_2026-12.md"


def _baseline_caught(root: Path, state: str) -> str:
    """How often ranges like the shipped baseline range caught past totals, from the records."""
    path = root / "assumptions" / "calibration" / "baseline_reliability.yaml"
    if not path.is_file():
        return ""
    st = ((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("states") or {}).get(state)
    if not st:
        return ""
    parts = []
    for label, c in (("state ranges", st.get("state_range")),
                     ("county ranges", (st.get("county_ranges") or {}).get("all"))):  # fmt: skip
        if c and c.get("cases"):
            pct = 100 * c["covered"] / c["cases"]
            parts.append(f"{label} {c['covered']} of {number(c['cases'])} ({pct:.0f}%)")
    return ("; past ranges like it caught the real total: " + ", ".join(parts)) if parts else ""


def _scope_line(o: dict[str, Any]) -> str | None:
    """The run's own words on what a reform's headline counts, with its companion scopes."""
    head = (o.get("accounting") or {}).get("headline") or {}
    if head.get("line"):
        label = head.get("scope_label") or str(head.get("scope", "")).replace("_", " ")
        return f"the headline counts {label}. By permit scope: {head['line']}."
    if head and head.get("is_comparable") is False and head.get("text"):
        return str(head["text"])
    return None


def _scope_lines(found: list[tuple[str, str]]) -> list[str]:
    """One line per distinct scope text; reforms with the same words share one line."""
    groups: dict[str, list[str]] = {}
    for title, body in found:
        groups.setdefault(body, []).append(title)
    return [f"*{'; '.join(titles)}: {body}*" for body, titles in groups.items()]


def headline_table(
    state: str, bills: bool = True, docs_link: str | None = None, bill_scope: bool = True
) -> Builder:
    """Build the headline table for one state from its saved runs.

    ``bills`` adds the Pennsylvania bill rows; ``docs_link`` is the path from the
    document to the restatement note, which gets one link line when it exists.
    ``bill_scope=False`` leaves out the bills' permit-scope lines (the ADU reform's line
    stays), for the page-limited comparison.
    """

    def build(root: Path) -> str:
        folder = f"web/public/data/{state}/runs/"
        base_run = _saved_run(root, state, "baseline")
        if base_run is None:
            return f"*No saved runs for {state}: run `make export-static STATE={state}`.*"
        caught = _baseline_caught(root, state)
        rows = [["Baseline (no reform): homes permitted", _span(base_run["baseline"]) + caught,
                 "-", "-"]]  # fmt: skip
        unmeasured: list[tuple[str, str]] = []
        scope_found: list[tuple[str, str]] = []
        keys = [*BENCHMARKS, *(BILLS if state == "PA" and bills else ())]
        for key in keys:
            run = _saved_run(root, state, key)
            if run is None or key not in run["reform_results"]:
                continue
            o = run["reform_results"][key]
            line = _scope_line(o)
            if line and (bill_scope or key not in BILLS):
                scope_found.append((o["title"], line))
            net = (o.get("gross_net") or {}).get("net_stock")
            hidden = _not_measured(o)
            if hidden is not None:
                unmeasured.append((o["title"], hidden))
                rows.append([f"{o['title']} (not measured statewide)",
                             f"not measured; measured part only: {_span(o['added'])}",
                             "not shown", "-"])  # fmt: skip
                continue
            rows.append([o["title"], _span(o["added"]), _pct_span(o.get("pct_change")),
                         _span(net)])  # fmt: skip
        pkg = _saved_run(root, state, "package")
        if pkg is not None and pkg.get("package"):
            p = pkg["package"]
            label = "All five together" + (" (measured parts only)" if unmeasured else "")
            rows.append([label, _span(p["combined"]),
                         _pct_span(p.get("pct_change")), "-"])  # fmt: skip
        header = [
            "Run",
            "Added homes permitted, 2027-2031: range (P10-P90)",
            "Change against the baseline",
            "Net added homes (after homes torn down)",
        ]
        tail = (
            "\n\n*The baseline row counts all homes permitted with no reform. Every other row "
            "counts the homes a reform adds to that, in the same simulated futures. The change "
            "against the baseline is worked out in each future, so its middle need not equal "
            "the middle homes divided by the middle baseline. Net added "
            "homes are shown where the saved run carries them (missing middle and transit-"
            "oriented density replace some existing homes); `-` means not in the saved run.*"
        )
        for title, reason in unmeasured:
            tail += (
                f"\n\n*{title} is not measured statewide here ({reason}). Its range is not "
                "shown and it is not a zero: only the measured part is counted, in its row and "
                "in the package, and it is left out of every ranking.*"
            )
        for line in _scope_lines(scope_found):
            tail += "\n\n" + line
        if docs_link and (root / RESTATEMENT_DOC).is_file():
            tail += (
                f"\n\n*What changed since the first results: [the restatement]({docs_link}) "
                "lists each old and new value with its cause.*"
            )
        return _run_stamp(base_run, folder) + "\n\n" + table(header, rows) + tail

    return build


def variant_table(state: str, reform: str, ids: tuple[str, ...]) -> Builder:
    """Named variants beside their benchmark, read from the saved Alternatives rows.

    Every cell is the row's own shown text (``alternatives.json``), so the benchmark named
    is the current headline and the variant figures are the current run's.
    """

    def build(root: Path) -> str:
        rel = f"{state}/alternatives.json"
        alt = _saved_json(root, rel)
        view = ((alt or {}).get("reforms") or {}).get(reform)
        if not view:
            return f"*No saved alternatives for {state}: run `make export-static STATE={state}`.*"
        head = view.get("headline") or {}
        rows = [["Benchmark", f"{head.get('mid', '-')} ({head.get('range', '-')})", "", ""]]
        by_id = {r.get("id"): r for r in view.get("rows") or []}
        for vid in ids:
            r = by_id.get(vid)
            if not r or r.get("status") != "built":
                rows.append([f"`{vid}`", "not in the saved run", "", ""])
                continue
            a, d, below = r.get("added") or {}, r.get("diff") or {}, r.get("below") or {}
            rows.append([
                f"`{vid}`",
                f"{a.get('mid', '-')} ({a.get('range', '-')})",
                f"{d.get('mid', '-')} ({d.get('range', '-')})",
                f"{below.get('text', '-')} (MC SE {below.get('se_text', '-')})",
            ])  # fmt: skip
        header = [
            "Run",
            "Added, middle (likely range)",
            "Paired change against the benchmark (same draws)",
            "Draws below the benchmark",
        ]
        note = (
            f"*Generated from `web/public/data/{rel}` (seed {alt.get('seed')}, "
            f"{number(alt.get('draws') or 0)} draws), on the benchmark's headline scope. The "
            "change is worked out draw by draw, never as a difference of two middles.*"
        )
        return note + "\n\n" + table(header, rows)

    return build


ZONING_DISTRICT_VARIANTS = ("adu_zoning_districts", "adu_zoning_districts_guidance")
"""The two named ADU variants that read the zoning-district sample."""


def annual_table(state: str) -> Builder:
    """Build the yearly split (baseline and all five together) from the saved package run."""

    def build(root: Path) -> str:
        run = _saved_run(root, state, "package")
        annual = (run or {}).get("annual") or {}
        base, pkg = annual.get("baseline"), annual.get("package")
        if not base or not pkg:
            return (
                f"*The saved {state} runs do not hold the yearly split yet. A live run (`make "
                "app`) shows it; `make export-static` adds it here.*"
            )
        rows = []
        for year, b, p in zip(base["years"], base["state"], pkg["state"], strict=False):
            rows.append([year, _span(b), _span(p)])
        note = (
            f"*Generated from `web/public/data/{state}/runs/package.json`. Each year's range is "
            "worked out over the draws; the five middle values need not add up to the five-year "
            "middle value.*"
        )
        header = ["Year", "Baseline: homes permitted", "All five together: added homes"]
        return note + "\n\n" + table(header, rows)

    return build


def package_waterfall(state: str) -> Builder:
    """Build the package arithmetic: sum of parts, overlap, interaction, combined."""

    def build(root: Path) -> str:
        run = _saved_run(root, state, "package")
        if run is None or not run.get("package"):
            return f"*No saved package run for {state}: run `make export-static STATE={state}`.*"
        p = run["package"]
        means = p.get("means") or {}
        steps = [
            ("Each reform alone, added up", "sum_of_parts"),
            ("Minus lots counted twice (overlap)", "overlap"),
            ("Plus savings that help another reform (interaction)", "interaction"),
            ("Then all five together", "combined"),
        ]
        header = ["Step", "Homes, 2027-2031: range (P10-P90)"]
        note = f"*Generated from `web/public/data/{state}/runs/package.json`."
        if all((means.get(k) or {}).get("value") is not None for _l, k in steps):
            header.append("Mean over the draws")
            rows = [[label, _span(p.get(k)), shown(means[k]["value"])]
                    for label, k in steps]  # fmt: skip
            note += (
                " The means (averages) add up step by step: each alone, minus overlap, plus "
                "interaction, equals all five together. The middles need not add up: the middle "
                "of a sum is not the sum of the middles.*"
            )
        else:
            rows = [[label, _span(p.get(k))] for label, k in steps]
            note += (
                " Each range is worked out over the draws, so the middle values need not add "
                "up from one step to the next; in every single draw the steps do add up.*"
            )
        return note + "\n\n" + table(header, rows)

    return build


def _end_text(item: dict[str, Any], end: str) -> str:
    """A tornado input's low or high value as the screens print it ("0.3% a year").

    Read from the driver sentence's own cite for that end; :func:`plain` only when the saved
    run has no such cite.
    """
    cites = ((item.get("text") or {}).get("cites")) or []
    for c in cites:
        if c.get("field") == end and c.get("shown"):
            return str(c["shown"])
    return plain(item[end])


def top_drivers(state: str, per_reform: int = 3) -> Builder:
    """Build the top inputs per reform from the tornado saved with each reform's run.

    Inputs are named by their ledger label (the plain name the screens use), and each end
    is written with its unit as the driver sentence prints it.
    """

    def build(root: Path) -> str:
        rows = []
        for key in BENCHMARKS:
            run = _saved_run(root, state, key)
            drivers = ((run or {}).get("explanation") or {}).get("drivers") or {}
            entry = drivers.get(key)
            if not entry:
                continue
            for item in entry.get("items", [])[:per_reform]:
                rows.append(
                    [
                        entry.get("title", key),
                        item.get("label") or item["parameter"],
                        f"{shown(item['total_low'])} at {_end_text(item, 'low')}",
                        f"{shown(item['total_high'])} at {_end_text(item, 'high')}",
                    ]
                )
        if not rows:
            return f"*No saved drivers for {state}: run `make export-static STATE={state}`.*"
        note = (
            f"*Generated from the tornado saved with each reform's run in "
            f"`web/public/data/{state}/runs/`. Each input is moved alone from its low to its high "
            "value (Assumption Ledger) while the others stay central; the figures are the "
            "five-year homes the reform adds at each end.*"
        )
        header = ["Reform", "Input", "Added homes at its low value", "At its high value"]
        return note + "\n\n" + table(header, rows)

    return build


SE_NOTE = (
    "(The Monte Carlo standard error is simulation noise: how much that share could change in "
    "a rerun with other random draws. It is not the range of the result.)"
)
"""Said once after a saved sentence that quotes a share of draws with its standard error."""


def near_tie(
    state: str, pair: tuple[str, str], first: str | None = None, limit: int | None = None
) -> Builder:
    """The ranking card's own words on one pair of reforms, and the inputs that flip their order.

    Read from the saved ranking-stability card (``comparisons/ranking.json``): the pair's
    sentence (share of paired draws, its Monte Carlo standard error), then one plain table of
    the inputs that flip the pair's order: each flip point (the value, below or above which
    the other reform adds more) and each pinned input end at which the order differs from
    the default order. Each input is named by its ledger label (the card's ``inputs``), never
    by its code id; the middles at each end stay in the saved card and on the Compare screen.
    ``first`` puts one input's rows at the top (the input the review named); ``limit`` keeps
    that many pinned-end rows (the page limit), and the note says how many were left out.
    """

    def build(root: Path) -> str:
        rel = f"{state}/comparisons/ranking.json"
        card = ((_saved_json(root, rel) or {}).get("ranking")) or {}
        if not card:
            return f"*No saved ranking card for {state}: run `make export-static STATE={state}`.*"
        a, b = pair
        titles = card.get("titles") or {}
        names = {x.get("parameter"): x.get("label") for x in card.get("inputs") or []}

        def name(pid: str | None) -> str:
            return names.get(pid) or str(pid)

        out = []
        for p in card.get("pairs") or []:
            if {p.get("higher"), p.get("lower")} == {a, b} and p.get("text"):
                out.append(p["text"])
        order = (card.get("benchmark") or {}).get("order") or []
        lead = a if a in order and b in order and order.index(a) < order.index(b) else b
        # One plain table: each input that, moved on its own, flips which of the two adds
        # more. Flip points first (the value where the order turns), then the pinned ends.
        flips = []
        for f in card.get("flip_points") or []:
            if {f.get("leader"), f.get("other")} != {a, b} or not f.get("value_text"):
                continue
            side = "below" if f.get("end") == "low" else "above"
            flips.append((f.get("parameter") != first, [
                name(f.get("parameter")), f"{side} about {f['value_text']}",
                titles.get(f.get("other"), f.get("other")),
            ]))  # fmt: skip
        flipped = {r[0] for _k, r in flips}
        rows = []
        for c in card.get("cases") or []:
            o = c.get("order") or []
            if a not in o or b not in o:
                continue
            now = a if o.index(a) < o.index(b) else b
            if now == lead or name(c.get("parameter")) in flipped:
                continue  # same order, or already a flip point above
            at = f"at its {c.get('end', '')} end ({c.get('value_text', '')})"
            rows.append((c.get("parameter") != first, [
                name(c.get("parameter")), at, titles.get(now, now),
            ]))  # fmt: skip
        flips.sort(key=lambda t: t[0])
        rows.sort(key=lambda t: t[0])
        left_out = 0
        if limit is not None and len(rows) > limit:
            left_out = len(rows) - limit
            rows = rows[:limit]
        pinned = any(not k for k, _r in flips + rows)
        if first and not pinned:
            out.append(
                f"The saved ranking test does not pin {name(first).lower()} yet; "
                "`make export-static` adds it once the ranking inputs include it."
            )
        note = (
            f"*Generated from `web/public/data/{rel}` (seed {card.get('seed')}, "
            f"{number(card.get('draws') or 0)} draws). Each row is one input that, moved on its "
            "own while the others stay central, changes which of these two reforms adds more."
            + (f" {left_out} more such rows are in the same saved file." if left_out else "")
            + "*"
        )
        said = " ".join(out)
        if "standard error" in said and "simulation noise" not in said:  # older saved words
            out.append(SE_NOTE)
        body = note + "\n\n" + " ".join(out)
        table_rows = [r for _k, r in flips] + [r for _k, r in rows]
        if table_rows:
            header = ["Input", "The order flips when the input is", "Then this adds more"]
            body += "\n\n" + table(header, table_rows)
        return body

    return build


def baseline_contest(state: str) -> Builder:
    """Build the baseline rule contest from the saved validation table."""

    def build(root: Path) -> str:
        data = _saved_json(root, f"{state}/validation.json")
        if not data or not data.get("rows"):
            return f"*No saved validation table for {state}: run `make export-static`.*"
        rows = []
        for r in data["rows"]:
            cov = r.get("coverage_80")
            rows.append(
                [
                    f"`{r['rule']}`" + (" (chosen)" if r.get("chosen") else ""),
                    number(r.get("cases") or 0),
                    "-"
                    if r.get("median_abs_log_ratio") is None
                    else f"{r['median_abs_log_ratio']:.3f}",
                    "-" if cov is None else f"{100 * cov:.0f}%",
                ]
            )
        note = (
            f"*Generated from `web/public/data/{state}/validation.json`. Typical miss = median of "
            "|log(actual / projected)| over past county five-year totals; caught = share of "
            "past totals inside the P10-P90 range (built leaving the county out). The chosen "
            f"rule here: `{data.get('chosen_rule')}`.*"
        )
        header = ["Rule", "Past cases", "Typical miss", "Range caught the real total"]
        return note + "\n\n" + table(header, rows)

    return build


def baseline_rule_table(root: Path) -> str:
    """The state baseline under each contest rule, and why each state's rule won."""
    path = root / "assumptions" / "calibration" / "baseline_rule_table.yaml"
    if not path.is_file():
        return "*No rule table: run `visionhousing baseline-card --rule-table`.*"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    states = data.get("states") or {}
    if not states:
        return "*The rule table holds no state.*"
    order = [r["rule"] for r in next(iter(states.values()))["rules"]]
    rows = []
    for rule in order:
        line = [f"`{rule}`"]
        for st in states.values():
            r = next((x for x in st["rules"] if x["rule"] == rule), None)
            if r is None:
                line.append("-")
                continue
            mark = " **(shipped)**" if r["chosen"] else " (prior pick)" if r["alternative"] else ""
            v = r["state"]
            line.append(
                f"{number(v['p50'])} ({number(v['p10'])}-{number(v['p90'])}); caught "
                f"{100 * float(r['coverage_80']):.1f}%{mark}"
            )
        rows.append(line)
    why = []
    for code, st in states.items():
        band = st.get("coverage_band") or []
        b = f"{100 * band[0]:.0f}-{100 * band[-1]:.0f}%" if band else "the band"
        why.append(
            f"{code}: `{st['winner']}`, "
            + (
                "inside the band"
                if st.get("winner_reason") == "in band"
                else f"closest-coverage fallback (no rule inside {b})"
            )
        )
    note = (
        "*Generated from `assumptions/calibration/baseline_rule_table.yaml` (command "
        "`visionhousing baseline-card --rule-table`). Each cell: the state baseline's middle "
        "value (P10-P90) over 2027-2031 under that rule, built as the engine builds it (the "
        "rule's own pools and bias-correction decision, the same widening; typical cycle), and "
        "the share of past county totals its range caught, on the range each rule ships. Only "
        "the shipped rule enters an estimate; the others are shown beside it and never "
        "subtracted from a reform.*"
    )
    header = ["Rule", *states]
    return (
        note
        + "\n\n"
        + table(header, rows)
        + "\n\n**Why each state's rule won.** "
        + "; ".join(why)
        + "."
    )


def baseline_calibration(root: Path) -> str:
    """The pre-registered out-of-time calibration test of the baseline range, by state."""
    path = root / "assumptions" / "calibration" / "baseline_calibration.yaml"
    if not path.is_file():
        return "*No calibration results: run `visionhousing validate-baseline-calibration`.*"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rows = []
    for state, st in (data.get("states") or {}).items():
        b, a, t = st["before"], st["after"], st.get("state_total_check") or {}
        rows.append(
            [
                state,
                f"`{b['rule']}`",
                f"{100 * b['coverage']:.0f}% / {b['width']:.2f} / {b['median_abs_error']:.3f}",
                f"`{a['rule']}`",
                f"{100 * a['coverage']:.0f}% / {a['width']:.2f} / {a['median_abs_error']:.3f}",
                number(a["cases"]),
                "-" if t.get("coverage") is None else f"{t['covered']} of {t['cases']}",
            ]
        )
    d = data.get("decision") or {}
    words = {
        "in_band": "pooled coverage inside the band and every state at least the floor",
        "under_band": "pooled coverage below the band",
        "over_band": "pooled coverage above the band",
        "state_short": "pooled coverage in the band but a state below the floor",
    }
    pre = data.get("preregistration") or {}
    note = (
        "*Generated from `assumptions/calibration/baseline_calibration.yaml` (block "
        f"`oot_calibration`, fingerprint `{str(pre.get('sha256', ''))[:12]}`). Before = today's "
        "rule and its contest coverage (other counties' earlier errors); after = the winner "
        "of the same choosing rule re-run with calibrated coverage. Cells: coverage / mean "
        "width (P90 - P10) / P50 / typical miss of the P50. State totals = the same method "
        "on the state's own yearly totals (caught / scored origins; descriptive).*"
    )
    header = ["State", "Rule before", "Before", "Rule after", "After (calibrated)",
              "Scored cases", "State totals caught"]  # fmt: skip
    verdict = (
        f"**Decision: {d.get('outcome', '?')}** ({words.get(d.get('reason'), d.get('reason'))}: "
        f"{100 * float(d.get('pooled_coverage') or 0):.1f}% of "
        f"{number(d.get('pooled_cases') or 0)} cases)."
    )
    return note + "\n\n" + table(header, rows) + "\n\n" + verdict


def baseline_reliability(root: Path) -> str:
    """How often ranges like the shipped baseline range caught past totals, and the E14 test."""
    path = root / "assumptions" / "calibration" / "baseline_reliability.yaml"
    if not path.is_file():
        return "*No reliability counts: run `visionhousing validate-baseline-reliability`.*"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    def caught(c: dict | None) -> str:
        if not c or not c.get("cases"):
            return "-"
        return f"{c['covered']} of {number(c['cases'])} ({100 * c['covered'] / c['cases']:.0f}%)"

    rows = []
    for state, st in (data.get("states") or {}).items():
        county = st.get("county_ranges") or {}
        groups = county.get("groups") or {}
        rows.append(
            [
                state,
                f"`{st['rule']}`",
                caught(st.get("state_range")),
                caught(county.get("all")),
                *(caught(groups.get(g)) for g in ("small", "medium", "large")),
            ]
        )
    pre = data.get("preregistration") or {}
    note = (
        "*Generated from `assumptions/calibration/baseline_reliability.yaml` (block "
        f"`baseline_reliability`, fingerprint `{str(pre.get('sha256', ''))[:12]}`). Each cell: "
        "past cases whose real five-year total fell inside a range built the way the tool "
        "builds it, using only errors known at the time (out of time). State range: the "
        "state's own earlier totals, with the small-sample and growth-aware widening; county "
        "ranges: other counties' earlier errors in the same size class, by size class at the "
        "case's start year.*"
    )
    header = ["State", "Rule", "State range caught", "County ranges caught", "Small counties",
              "Medium counties", "Large counties"]  # fmt: skip
    out = note + "\n\n" + table(header, rows)
    from visionhousing.baseline.reliability import state_note

    for state in data.get("states") or {}:
        said = state_note({**data["states"][state], "notes": data.get("notes"), "state": state})
        if said:
            out += f"\n\n**{_STATE_NAMES.get(state, state)}.** {said}"
    nat = root / "assumptions" / "calibration" / "national_state_calibration.yaml"
    if nat.is_file():
        doc = yaml.safe_load(nat.read_text(encoding="utf-8")) or {}
        parts = []
        for v, res in (doc.get("variants") or {}).items():
            p, j = res.get("pooled") or {}, res.get("judged") or {}
            named = ", ".join(
                f"{k} {x['covered']} of {x['cases']}"
                for k, x in (res.get("named_states") or {}).items()
            )
            parts.append(
                f"`{v}` caught {p.get('covered')} of {number(p.get('cases') or 0)} state totals "
                f"({100 * float(p.get('coverage') or 0):.1f}%, "
                f"mean width {float(p.get('width') or 0):.2f}; "
                f"{named}; {j.get('reason')})"
            )
        d = doc.get("decision") or {}
        pre2 = doc.get("preregistration") or {}
        out += (
            "\n\n*National state-total calibration (block `national_state_calibration`, "
            f"fingerprint `{str(pre2.get('sha256', ''))[:12]}`), out of time over every "
            "state: " + "; ".join(parts) + f". **Decision: {d.get('outcome', '?')}**.*"
        )
    return out


def _recon_mismatch(root: Path, state: str) -> str:
    """For a state whose saved baseline middle does not match its state check, the words.

    Read from the state's saved baseline card (``view.reconciliation``: the baseline run's
    middle and whether it matched); empty when it matched or the card is not saved.
    """
    card = _saved_json(root, f"{state}/baseline-card.json")
    rec = ((card or {}).get("view") or {}).get("reconciliation") or {}
    p50, comp = rec.get("baseline_p50"), rec.get("state_component")
    if p50 is None or comp is None or rec.get("matched") is not False:
        return ""
    gap = round(float(comp)) - round(float(p50))
    side = "below" if gap > 0 else "above"
    return (
        f"; baseline middle in the saved run: **{round(float(p50)):,}**, does NOT match "
        f"({abs(gap):,} homes {side} the state check)"
    )


def baseline_reconciliation(root: Path) -> str:
    """The baseline card: state reconciliation, PA window sensitivity and the 2026 bridge."""
    path = root / "assumptions" / "calibration" / "baseline_reconciliation.yaml"
    if not path.is_file():
        return "*No baseline card: run `visionhousing baseline-card`.*"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    card = data.get("card") or {}
    rel = card.get("data_release") or {}
    states = data.get("states") or {}
    years = sorted({int(y) for st in states.values() for y in (st.get("annual") or {})})

    def span(v: list | None) -> str:
        return f"{v[0]}-{v[1]}" if v else "-"

    rows = []
    for state, st in states.items():
        annual = st.get("annual") or {}
        check = (
            f"**{number(st['state_component'])}** = {cell(st.get('formula', ''))}"
            + _recon_mismatch(root, state)
            if st.get("role") == "reconciled"
            else "outside control only (county shrinkage; not reproducible from state totals)"
        )
        rows.append(
            [
                state,
                *(number(annual.get(y, 0)) for y in years),
                f"`{st['rule']}`",
                span((st.get("historical_years") or {}).get("level_years")),
                check,
            ]
        )
    gap = ", ".join(str(y) for y in card.get("forecast_gap") or []) or "none"
    note = (
        "*Generated from `assumptions/calibration/baseline_reconciliation.yaml` (command "
        "`visionhousing baseline-card`, settings `assumptions/baseline_card.yaml`). "
        f"Units: {card.get('unit_fields_label', '')} (columns "
        + ", ".join(f"`{c}`" for c in card.get("unit_fields") or [])
        + f"). Data release: {rel.get('vintage', '?')}, posted {rel.get('release_date', '?')} "
        f"({rel.get('release_date_basis', '')}). Information cutoff: "
        f"{card.get('information_cutoff', '?')}. Projected years: "
        f"{span(card.get('forecast_window'))}; gap year: {gap} "
        "(no full-year count; the rule's yearly level is carried through it).*"
    )
    header = ["State", *(str(y) for y in years), "Shipped rule", "Level years", "State check"]
    out = [note, table(header, rows)]
    for did, d in (data.get("diagnostics") or {}).items():
        out.append(
            f"**Window sensitivity `{did}`** ({d['state']}, record only): "
            f"{cell(d['formula'])}. {cell(d['status'])}"
        )
    nc = ((data.get("bridge") or {}).get("nowcast")) or {}
    if nc.get("status") == "available":
        nrows = []
        for state, v in (nc.get("states") or {}).items():
            carried = number(v["carried_annual"])
            if "shrinkage" in str(v.get("carried_annual_basis")):
                carried += " (state-series mean)"
            low_high = f"{number(v['low'])}-{number(v['high'])}"
            chk = v.get("check") or {}
            sens = chk.get("sensitivity") or {}
            if chk.get("status") in ("below", "above"):
                pct = sens.get("difference_pct")
                flag = (
                    f"**warning: {nc['year']} running {chk['status']} the carried level**; "
                    f"at the nowcast level `{sens.get('id')}`: {number(sens.get('p50') or 0)} "
                    f"({number(sens.get('p10') or 0)}-{number(sens.get('p90') or 0)})"
                    + ("" if pct is None else f", {100 * pct:+.1f}% against the shipped")
                )
            else:
                flag = "inside the range: no warning" if chk else "-"
            nrows.append([state, number(v["ytd"]), low_high, number(v["mid"]), carried, flag])
        nxt = (
            f"was posted {nc['next_release_date']} and is not used"
            if nc.get("next_release_date")
            else "had not been posted by the cutoff"
        )
        out.append(
            f"**{nc['year']} bridge, nowcast `{nc['id']}`** (diagnostic only; no estimate "
            f"uses it). Latest monthly file released by the cutoff: `{nc['file']}` (posted "
            f"{nc['release_date']}); the next file, `{nc.get('next_file')}`, {nxt}. "
            "Nowcast = year-to-date units / s, s = the same months' share of the full year in "
            f"{span([nc['history_years'][0], nc['history_years'][-1]])} (low, middle and high "
            "use the highest, median and lowest s). A year-to-date count is never a full year."
        )
        months = f"Jan-{calendar.month_abbr[nc['through_month']]} {nc['year']}"
        header2 = [
            "State",
            f"Units {months}",
            "Nowcast low-high",
            "Nowcast middle",
            "Carried yearly level",
            "Check (written rule)",
        ]
        out.append(table(header2, nrows))
        chk = (data.get("bridge") or {}).get("check") or {}
        if chk:
            out.append(
                f"*Check `{chk.get('id')}`: when the carried yearly level is outside the nowcast "
                "low-high range, the baseline card shows a warning and the five-year baseline at "
                "the nowcast's pace (the horizon times the nowcast middle; ends at its low and "
                "high). That sensitivity is a named alternative on the card: never the headline "
                "and never subtracted from a reform.*"
            )
    elif nc:
        reason = cell(nc.get("reason", ""))
        out.append(f"**Gap-year bridge, nowcast `{nc.get('id')}`**: {nc.get('status')} ({reason}).")
    return "\n\n".join(out)


# --------------------------------------------------------------------------- docs/methods/fees.md


def local_fee_prototypes(root: Path) -> str:
    """Documented local fee per home by prototype (Philadelphia, Pittsburgh) vs the benchmark."""
    from visionhousing.features.fee_schedules import load_schedule, summary_rows

    sched = load_schedule(root / "assumptions" / "fee_schedules.yaml")
    led = _ledger(root)
    bench = float(led["fees.fee_total_per_unit"].central)
    cats = ["building", "zoning", "trade", "impact", "water_connection", "sewer_connection"]
    cats += ["stormwater", "administrative"]
    rows, parts = [], []

    def whole(v: float) -> str:
        return f"{round(v):,}"

    for r in summary_rows(sched, led):
        name = sched.cities[r["city"]]["name"]
        if r["complete"]:
            fee = f"${whole(r['low'])} - ${whole(r['high'])} (central ${whole(r['central'])})"
            share = f"{100 * r['central'] / bench:.0f}%"
        else:
            fee = (
                f"unknown; documented part only: ${whole(r['low'])} - ${whole(r['high'])}"
                if r["high"] > 0
                else "unknown (no documented item)"
            )
            share = "n/a"
        rows.append([name, r["label"], fee, share, "yes" if r["applied"] else "no"])
        if r["complete"]:
            bc = r["by_category"]
            parts.append([r["label"], *(f"${whole(bc.get(c, 0.0))}" for c in cats)])
    head = ["City", "Prototype", "Documented fees per home", "Central / $50,000", "In variant"]
    out = [table(head, rows), table(["Prototype (Philadelphia, central)", *cats], parts)]
    return "\n\n".join(out)


def law_readings(root: Path) -> str:
    """How many places have local zoning rules read and verified, per state, from the law files."""
    from visionhousing.law.local_readings import load_local_readings

    data = yaml.safe_load((root / "assumptions/law/municipal_rules.yaml").read_text("utf-8"))
    levels = {d["doc_id"]: d.get("level") for d in data["documents"]}
    verified = [r for r in data["rules"] if r.get("status") == "verified"]
    by_county = sum(levels.get(r.get("doc_id")) == "county" for r in verified)
    drafts = sum(r.get("status") == "draft" for r in data["rules"])
    local = load_local_readings(root / "assumptions/law/local_readings.yaml")

    def names(state: str, status: str) -> list[str]:
        return [p.name for p in local.places if p.state == state and p.status == status]

    vt_read, vt_not = names("VT", "verified"), names("VT", "not_read")
    wy_read, wy_old = names("WY", "verified"), names("WY", "superseded")
    parts = [
        f"Pennsylvania: {len(verified)} municipalities ({by_county} of them through county "
        f"ordinances), plus {drafts} drafts that count for nothing",
        f"Vermont: {len(vt_read)} towns and cities"
        + (f" ({len(vt_not)} more could not be read: {', '.join(vt_not)})" if vt_not else ""),
        f"Wyoming: {', '.join(wy_read) or 'none'}"
        + (f"; {', '.join(wy_old)} only in its former text (superseded)" if wy_old else ""),
    ]
    # Parking minimums only (read 2026-12-06): each state's verified places, by name.
    parking = [(st, names(st, "verified")) for st in _PARKING_READING_STATES]
    parking = [(st, read) for st, read in parking if read]
    if parking:
        parts.append(
            "parking minimums only: "
            + "; ".join(f"{_READING_NAMES[st]}: {', '.join(read)}" for st, read in parking)
        )
    note = (
        "*Generated from `assumptions/law/municipal_rules.yaml` and "
        "`assumptions/law/local_readings.yaml`.*"
    )
    lead = (
        f"{note} Local zoning rules read and verified from each place's own published text "
        "(each reading cites a short quote and where it sits in the text): "
    )
    states = ("VT", "WY", *(st for st, _ in parking))
    return lead + "; ".join(parts) + ". " + _readings_use(root, states)


_READING_OPTIONS = {
    ("local_rights", "town_bylaws"),
    ("minimums", "local_readings"),
    ("legal", "municipal_readings"),
}
"""Variant engine options that read the local readings (``assumptions/variants.yaml``)."""

_STATE_NAMES = {
    "PA": "Pennsylvania",
    "VT": "Vermont",
    "MA": "Massachusetts",
    "WY": "Wyoming",
    "OH": "Ohio",
    "NC": "North Carolina",
    "MI": "Michigan",
    "OR": "Oregon",
    "WA": "Washington",
    "ME": "Maine",
}

_PARKING_READING_STATES = ("OH", "ME", "NC")
"""States whose local readings (``assumptions/law/local_readings.yaml``) are parking only."""

_READING_NAMES = {**_STATE_NAMES, "ME": "Maine"}
"""State names for the local-readings lines (Maine added here only)."""


def _reading_variants(root: Path, st: str) -> list[str]:
    """The named variants that read the state's local readings, from the variant and row files.

    A variant reads the readings when one of its options is in ``_READING_OPTIONS``; it
    belongs to a state when its row in ``assumptions/alternatives.yaml`` names that state
    (or names no state) and its ``readings_state`` option, if any, is that state.
    """
    var = yaml.safe_load((root / "assumptions/variants.yaml").read_text("utf-8")) or {}
    alt_path = root / "assumptions/alternatives.yaml"
    alt = yaml.safe_load(alt_path.read_text("utf-8")) if alt_path.is_file() else {}
    limits: dict[str, list[str] | None] = {}
    for fam in (alt or {}).get("reforms", alt or {}).values():
        for row in (fam or {}).get("rows", []) if isinstance(fam, dict) else []:
            if row.get("variant"):
                limits[row["variant"]] = row.get("states")
    readers = [
        name
        for name, v in ((var.get("variants") or {}).items())
        if any((k, str(x)) in _READING_OPTIONS for k, x in ((v or {}).get("options") or {}).items())
    ]
    mine = [n for n in readers if limits.get(n) is None or st in (limits.get(n) or [])]
    return [n for n in mine if (var["variants"][n].get("options") or {}).get(
        "readings_state", st) == st]  # fmt: skip


def _readings_use(root: Path, states: tuple[str, ...]) -> str:
    """Which named variants read each state's local readings, from the variant and row files.

    A variant reads the readings when one of its options is in ``_READING_OPTIONS``; it
    belongs to a state when its row in ``assumptions/alternatives.yaml`` names that state
    (or names no state).
    """
    out = []
    for st in states:
        own = _reading_variants(root, st)
        name = _READING_NAMES.get(st, st)
        if own:
            out.append(
                f"The {name} readings enter only named variants ("
                + ", ".join(f"`{n}`" for n in own)
                + "), never a benchmark headline."
            )
        else:
            out.append(f"The {name} readings are kept with their citations; no estimate uses them.")
    return " ".join(out)


RESTATEMENT_TABLE = "docs/restatement_2026-12.json"
RESTATEMENT_PENDING = (
    "*Not run yet. This table is written by `scripts/restatement.py --step table "
    f"--docs-copy {RESTATEMENT_TABLE}`.*"
)


def _restatement(root: Path) -> dict[str, Any] | None:
    f = root / RESTATEMENT_TABLE
    return json.loads(f.read_text("utf-8")) if f.is_file() else None


def restatement_table(root: Path) -> str:
    """The restatement's old -> new table per state, from its saved repository copy."""
    table = _restatement(root)
    if table is None or _restate is None:
        return RESTATEMENT_PENDING
    return _restate.table_markdown(table, level=2).strip()


def restatement_causes(root: Path) -> str:
    """One line per cause the restatement table names, from the cause register."""
    table = _restatement(root)
    if table is None or _restate is None:
        return RESTATEMENT_PENDING
    reg = yaml.safe_load((root / "assumptions/restatement_causes.yaml").read_text("utf-8"))
    return _restate.causes_markdown(table, reg)


# --------------------------------------------------------------------------- county model

COUNTY_MODEL = "US/county_model.json"
COUNTY_MODEL_SETTINGS = "assumptions/context/county_model.yaml"
COUNTY_MODEL_RESULTS = "assumptions/context/county_model_results.yaml"
COUNTY_MODEL_PENDING = (
    "*Not built yet. `make county-model` writes it (`web/public/data/US/county_model.json`).*"
)
COUNTY_MODEL_NOTE = (
    "*Generated from `web/public/data/US/county_model.json`, written by `visionhousing context "
    "county-model static` from `assumptions/context/county_model_results.yaml`"
)
_CM_FITTED = ("poisson", "trees")
_CM_MAIN = ("out_of_time", "space_and_time")


def _county_model(root: Path) -> dict[str, Any] | None:
    """The saved national county model reply, or None when it is absent or not built."""
    d = _saved_json(root, COUNTY_MODEL)
    return d if isinstance(d, dict) and d.get("status") == "ok" else None


def _cm_words(root: Path) -> dict[str, Any]:
    """The county model's own words (verdicts, band words) from its settings file."""
    path = root / COUNTY_MODEL_SETTINGS
    data = yaml.safe_load(path.read_text("utf-8")) if path.is_file() else {}
    return (data or {}).get("words") or {}


def _cm_pct(x: Any) -> str:
    """A share as a whole percent, rounded half up as the county model card prints it."""
    return f"{int(float(x) * 100 + 0.5)}%"


def _cm_rows(columns: Mapping[str, list[Any]]) -> list[dict[str, Any]]:
    """Column lists (the reply's layout) as one dict per row."""
    n = len(next(iter(columns.values()), []))
    return [{k: v[i] for k, v in columns.items()} for i in range(n)]


def _cm_and(items: list[str]) -> str:
    """``a``, ``a and b``, ``a, b and c``."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _cm_count(n: int) -> str:
    """Small counts in words (``three``), larger ones as digits."""
    return {2: "two", 3: "three", 4: "four", 5: "five"}.get(n, f"{n:,}")


def _cm_name(label: str) -> str:
    """A model or hold-out label without its bracket or "held out": ``Poisson model``."""
    return label.split(" (")[0].removesuffix(" held out")


def _cm_prose(label: str) -> str:
    """A model name for running text: ``boosted tree model``; a proper name keeps its capital."""
    name = _cm_name(label)
    return name if name.startswith("Poisson") else name[:1].lower() + name[1:]


def _cm_state_name(d: dict[str, Any], code: str) -> str:
    st = d.get("states") or {}
    names = dict(zip(st.get("code", []), st.get("name", []), strict=False))
    return names.get(code, code)


def _cm_results(root: Path) -> dict[str, Any]:
    """The county model's results file (scores, every fit's chosen setting), or ``{}``."""
    path = root / COUNTY_MODEL_RESULTS
    return (yaml.safe_load(path.read_text("utf-8")) or {}) if path.is_file() else {}


def _cm_grid(root: Path) -> list[float]:
    """The Poisson penalty grid fixed in the pre-registered ``scoring`` block."""
    path = root / COUNTY_MODEL_SETTINGS
    data = yaml.safe_load(path.read_text("utf-8")) if path.is_file() else {}
    poisson = (((data or {}).get("scoring") or {}).get("models") or {}).get("poisson") or {}
    return [float(x) for x in poisson.get("penalty_grid") or []]


def _cm_sentences(root: Path, d: dict[str, Any]) -> dict[str, str]:
    """The plain findings, every number read from the saved reply or the results file.

    Keys: ``verdict``, ``coverage``, ``regions``, ``beside``, ``amendment``, ``penalty``,
    ``counties``, ``types``. The result comes first; regions are described by the same
    template for each (share of windows caught, and whether the middle missed by more than
    the shipped rule), never as a place where the model "works".
    """
    words = _cm_words(root)
    rows = _cm_rows(d["scores"]["rows"])
    models = {m["id"]: _cm_prose(m["label"]) for m in d["models"]}
    holdouts = {h["id"]: _cm_name(h["label"]) for h in d["holdouts"]}
    by = {(r["holdout"], r["model"]): r for r in rows}
    oot = {r["model"]: r for r in rows if r["holdout"] == "out_of_time"}
    lo, hi = (round(b * 100) for b in d["scores"]["band"])
    ed = d["edition"]
    origins = d["folds"]["origins"]
    first_target = origins[0] + ed["lead"]
    last_target = origins[-1] + ed["lead"] + ed["horizon"] - 1
    out: dict[str, str] = {}

    verdicts = d["scores"]["verdicts"]
    vwords = words.get("verdicts") or {}
    kinds = {verdicts[m]["verdict"] for m in _CM_FITTED}
    miss = _cm_and([_cm_pct(oot[m]["typical_miss"]) for m in _CM_FITTED])
    rule = _cm_pct(oot["shipped_rule"]["typical_miss"])
    fitted = _cm_and(["a " + models[m] for m in _CM_FITTED])
    if len(kinds) == 1:
        out["verdict"] = (
            f"Tested on earlier years, both fitted models ({fitted}) are "
            f"{vwords.get(kinds.pop(), '?')}: their typical miss was {miss}, against {rule} for "
            f"the shipped rule, over {int(oot['poisson']['windows']):,} past five-year windows "
            f"of {len(d['counties']['fips']):,} counties."
        )
    else:
        out["verdict"] = " ".join(verdicts[m]["text"] for m in _CM_FITTED)

    main = [r for r in rows if r["holdout"] in _CM_MAIN]
    under = all(r["band"] == "under" for r in main)
    caught = _cm_and([f"{_cm_pct(oot[m]['coverage'])} ({models[m]})" for m in models])
    periods = _cm_and([str(p) for p in sorted({int(r["independent"]) for r in main})])
    lead = (
        f"Every model's likely ranges fall under the {lo}% to {hi}% band, the shipped rule "
        "included, out of time and with a Census division held out: out of time they caught "
        if under
        else f"Out of time (band {lo}% to {hi}%), the likely ranges caught "
    )
    out["coverage"] = (
        f"{lead}{caught} of past county windows, and the overlapping windows (target years "
        f"{first_target} to {last_target}) hold only about {periods} independent five-year "
        "periods, all in the recovery after the late-2000s housing crash."
    )

    named = [h for h in holdouts if h not in _CM_MAIN]
    shown_m = d.get("named_model") or "poisson"
    worse = all(
        by[(h, shown_m)]["middle_error"] > by[(h, "shipped_rule")]["middle_error"] for h in named
    )
    low = {m: min(named, key=lambda h, m=m: by[(h, m)]["coverage"]) for m in models}
    text = (
        f"With a named region held out whole, the {models[shown_m]}'s ranges caught "
        + _cm_and(
            [
                f"{_cm_pct(by[(h, shown_m)]['coverage'])} of windows in the {holdouts[h]}"
                for h in named
            ]
        )
        + (
            f"; in all {_cm_count(len(named))} its middle missed by more than the shipped rule's"
            if worse
            else ""
        )
    )
    if len(set(low.values())) == 1:
        g = next(iter(low.values()))
        text += (
            f", and the {holdouts[g]} has the lowest coverage for every model, the shipped rule "
            f"included ({_cm_pct(by[(g, 'shipped_rule')]['coverage'])})"
        )
    out["regions"] = text + "."

    every = d.get("beside") or []
    # A state the model could not compare (counties left out, files that do not match) has
    # no county-model range; it is named apart with the payload's own reason.
    beside = [b for b in every if b.get("county_model")]
    apart = [b for b in every if not b.get("county_model")]
    if beside:
        names = [_cm_state_name(d, b["state"]) for b in beside]
        overlap = [_cm_state_name(d, b["state"]) for b in beside if b["overlap"]]
        inside = [_cm_state_name(d, b["state"]) for b in beside if b["middle_inside"]]
        if len(overlap) == len(names):
            where = f"all {_cm_count(len(names))} states compared"
        else:
            where = _cm_and(overlap) if overlap else "no state"
        text = f"Beside the shipped baseline, the two ranges overlap in {where}"
        if inside:
            text += (
                f", and the county model's middle is inside the shipped range in {_cm_and(inside)}"
            )
        for b in beside:
            if b["middle_inside"]:
                continue
            cm, sh = b["county_model"], b["shipped"]
            side = "above" if cm["p50"] > sh["p90"] else "below"
            text += (
                f"; in {_cm_state_name(d, b['state'])} its middle ({shown(cm['p50'])}) sits "
                f"{side} the shipped range ({shown(sh['p10'])} to {shown(sh['p90'])}), and as the "
                "county model is the less accurate of the two on past years, this is not a "
                "correction of the estimate"
            )
        # States on the site whose runs came after the county model's comparison was saved.
        listed = {str(b.get("state")) for b in every}
        site = [
            s
            for s in (_saved_json(root, "states.json") or {}).get("states") or []
            if not s.get("synthetic") and str(s.get("code")) not in listed
        ]
        if site:
            later = _cm_and([str(s.get("name") or s.get("code")) for s in site])
            text += (
                f"; {later} {'is' if len(site) == 1 else 'are'} not compared yet (the county "
                "model's saved comparison predates "
                f"{'its' if len(site) == 1 else 'their'} runs)"
            )
        for b in apart:
            why = " ".join(b.get("sentences") or []).strip().rstrip(".")
            why = why[:1].lower() + why[1:]
            text += f"; {_cm_state_name(d, b['state'])} is not set beside it ({why})"
        out["beside"] = text + "."
    else:
        out["beside"] = "No state with saved runs was set beside it."

    p = oot["poisson"]
    out["amendment"] = (
        "The correction for a shared bad year (made before any real fit) moves ranges, not "
        "middles, so the verdicts do not depend on it. It changed little for counties (the "
        f"{models['poisson']} caught {_cm_pct(p['coverage_first'])} of windows with the ranges "
        f"as first registered, {_cm_pct(p['coverage'])} with the correction) and lowered its "
        f"state-total coverage from {_cm_pct(p['state_coverage_first'])} to "
        f"{_cm_pct(p['state_coverage'])}."
    )

    fits = ((_cm_results(root).get("study") or {}).get("fits") or {}).get("poisson_penalty") or []
    grid = _cm_grid(root)
    if fits and grid:
        chosen = sorted({float(x) for x in fits})
        if chosen == [min(grid)]:
            out["penalty"] = (
                f"Every one of the {len(fits)} fits chose the smallest Poisson penalty on the "
                f"pre-registered grid ({plain(min(grid))}, of {_cm_and([plain(x) for x in grid])})."
            )
        else:
            out["penalty"] = (
                f"Across the {len(fits)} fits the Poisson penalty chosen was "
                f"{_cm_and([plain(x) for x in chosen])}, from the grid "
                f"{_cm_and([plain(x) for x in grid])}."
            )
    left = d.get("left_out") or {}
    kept, gone = len(d["counties"]["fips"]), int(left.get("count", 0))
    out["counties"] = (
        f"{kept:,} of the {kept + gone:,} counties of the 50 states and DC have a result; the "
        f"other {gone:,} are left out and listed with their reason (grey on the map)."
    )
    types = d.get("types") or {}
    if types:
        pairs = zip(types.get("names", []), types.get("count", []), strict=False)
        out["types"] = (
            "Growth types (three, the question asked, not a finding): "
            + _cm_and([f"{n} {c:,}" for n, c in pairs])
            + " counties."
        )
    return out


def county_model_overview(root: Path) -> str:
    """At most five sentences on the county model for the Overview, from its saved reply."""
    d = _county_model(root)
    if d is None:
        return COUNTY_MODEL_PENDING
    s = _cm_sentences(root, d)
    return (
        "**National county model (a check beside the baseline, never part of the estimate):** "
        + " ".join(s[k] for k in ("verdict", "coverage", "regions", "beside"))
    )


def county_model_counts(root: Path) -> str:
    """How many counties have a result and how many are grey, for the user guide."""
    d = _county_model(root)
    if d is None:
        return "The county model is not in this build yet; every county is shown grey."
    s = _cm_sentences(root, d)
    return s["counties"] + " " + s["verdict"]


def county_model_findings(root: Path) -> str:
    """The county model's findings as a list, result first, for its methods page and note."""
    d = _county_model(root)
    if d is None:
        return COUNTY_MODEL_PENDING
    s = _cm_sentences(root, d)
    named = d.get("named_model") or "poisson"
    imp = (d.get("importance") or {}).get(named) or {}
    top = []
    if imp.get("label") and imp.get("rise"):
        top = [
            f"The input the {_cm_prose(next(m['label'] for m in d['models'] if m['id'] == named))} "
            f"leans on most is the {imp['label'][0]}: shuffling it raises the median log miss by "
            f"{plain(imp['rise'][0])}, against {plain(imp['rise'][1])} for the next input."
        ]
    keys = ("verdict", "coverage", "regions", "beside", "amendment", "penalty")
    items = [s[k] for k in keys if k in s]
    items += [d.get("named_model_text") or "", s["counties"], s.get("types", ""), *top]
    stamp = f"{COUNTY_MODEL_NOTE}, built {d['edition'].get('built_on', '?')}.*"
    return stamp + "\n\n" + "\n".join(f"- {t}" for t in items if t)


def county_model_scores(root: Path) -> str:
    """Every model on every hold-out: coverage, typical miss, width, independent periods."""
    d = _county_model(root)
    if d is None:
        return COUNTY_MODEL_PENDING
    models = {m["id"]: _cm_name(m["label"]) for m in d["models"]}
    holdouts = {h["id"]: h["label"] for h in d["holdouts"]}
    band_words = {"inside": "inside", "under": "under", "over": "over"}
    rows = [
        [
            holdouts.get(r["holdout"], r["holdout"]),
            models.get(r["model"], r["model"]),
            f"{_cm_pct(r['coverage'])} ({int(r['covered']):,} of {int(r['windows']):,})",
            band_words.get(r["band"], r["band"]),
            _cm_pct(r["coverage_first"]) if r.get("coverage_first") is not None else "-",
            _cm_pct(r["typical_miss"]),
            _cm_pct(r["width"]),
            str(int(r["independent"])),
        ]
        for r in _cm_rows(d["scores"]["rows"])
    ]
    lo, hi = (round(b * 100) for b in d["scores"]["band"])
    head = [
        "Test",
        "Model",
        "Caught (windows)",
        f"Band {lo}%-{hi}%",
        "Caught, ranges as first registered",
        "Typical miss",
        "Width",
        "Independent periods",
    ]
    note = (
        f"{COUNTY_MODEL_NOTE}, built {d['edition'].get('built_on', '?')}. Caught: share of past "
        "county windows inside the likely range. Typical miss: exp(median |log error|) - 1. "
        "Width: mean of (P90 - P10) / P50.*"
    )
    return note + "\n\n" + table(head, rows)


def county_model_beside(root: Path) -> str:
    """The county model's state total beside each state's shipped baseline."""
    d = _county_model(root)
    if d is None:
        return COUNTY_MODEL_PENDING
    rows = [
        [
            _cm_state_name(d, b["state"]),
            _span(b["shipped"]),
            _span(b["county_model"]),
            " ".join(b.get("sentences") or []),
        ]
        for b in d.get("beside") or []
    ]
    if not rows:
        return "*No state with saved runs was set beside the county model.*"
    head = ["State", "Shipped baseline, 2027-2031", "County model, 2027-2031", "Read"]
    note = (
        f"{COUNTY_MODEL_NOTE}, from each state's saved baseline run. Homes authorized by permit, "
        "likely range (P10 to P90) and middle (P50).*"
    )
    return note + "\n\n" + table(head, rows)


def county_model_groups(root: Path) -> str:
    """How the shown model's ranges did out of time, by kind of place."""
    d = _county_model(root)
    if d is None:
        return COUNTY_MODEL_PENDING
    named = d.get("named_model") or "poisson"
    kinds = {
        "census_region": "Census region",
        "size_class": "Size (residents)",
        "trend_class": "Permit trend at the start",
        "growth_type_today": "Growth type (today's)",
    }
    rows = [
        [
            kinds[g["kind"]],
            g["label"],
            f"{_cm_pct(g['coverage'])} ({int(g['covered']):,} of {int(g['windows']):,})",
            _cm_pct(g["typical_miss"]),
        ]
        for g in _cm_rows(d.get("groups") or {})
        if g["holdout"] == "out_of_time" and g["model"] == named and g["kind"] in kinds
    ]
    label = next((_cm_name(m["label"]) for m in d["models"] if m["id"] == named), named)
    note = f"{COUNTY_MODEL_NOTE}. {label}, out of time.*"
    return note + "\n\n" + table(["Group", "Place", "Caught (windows)", "Typical miss"], rows)


# --------------------------------------------------------------------------- take-up fit

TAKEUP_FILE = "assumptions/calibration/takeup_fit.yaml"
TAKEUP_PENDING = "*Not run yet. `visionhousing validate-takeup` writes the study file.*"
TAKEUP_VARIANT = "adu_takeup_ca_fit"
"""The one named variant that swaps in the fitted ADU take-up (an upper reference)."""


def _takeup(root: Path) -> dict[str, Any] | None:
    """The take-up study file, or None when it has not been written."""
    path = root / TAKEUP_FILE
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else None


def _entry_text(e: Mapping[str, Any]) -> str:
    """A ledger-style range in words: low to high, central value, shape."""
    shape = e.get("shape", "")
    return f"{plain(e['low'])} to {plain(e['high'])}, central value {plain(e['central'])} ({shape})"


def _ledger_entry_text(root: Path, pid: str) -> str:
    """The same words for an entry read from the Assumption Ledger itself."""
    ledger = _ledger(root)
    if pid not in ledger:
        return "not in the ledger"
    p = ledger[pid]
    return f"{plain(p.low)} to {plain(p.high)}, central value {plain(p.central)} ({p.kind})"


def _prereg_note(doc: Mapping[str, Any], block: str) -> str:
    rows = {r.get("block"): r for r in doc.get("preregistration") or []}
    sha = str((rows.get(block) or {}).get("sha256") or "")[:12]
    return (
        f"*Generated from `{TAKEUP_FILE}` (written by `visionhousing validate-takeup`; rules "
        f"fixed in advance in block `{block}`, fingerprint `{sha}`).*"
    )


def takeup_fit_adu(root: Path) -> str:
    """The ADU bridge: what was measured, what was bounded, the fitted and benchmark entries."""
    doc = _takeup(root)
    if doc is None:
        return TAKEUP_PENDING
    a = doc["adu"]
    q, phi, j = a["rate_quantiles"], a["feasible_share"], a["jurisdictions"]
    years = a.get("years") or []
    span = f"{years[0]} to {years[-1]}" if years else "the study years"
    rows = [
        ["Cities kept", f"{number(j['kept'])} of {number(j['with_min_detached_homes'])} with "
                        f"at least 5,000 detached homes ({number(j['dropped_missing_report'])} "
                        "left out for a missing yearly report)"],
        [f"ADU permits per detached home a year, {span} (10th / 50th / 90th percentile, "
         "weighted by detached homes)", f"{plain(q['low'])} / {plain(q['central'])} / "
                                        f"{plain(q['high'])}"],
        ["Feasible share of host lots, bounded, not measured (bottom / middle / top)",
         f"{plain(phi['low'])} / {plain(phi['middle'])} / {plain(phi['high'])}"],
        ["Fitted take-up per feasible lot a year (`" + str(a["ledger_id"]) + "`)",
         _ledger_entry_text(root, str(a["ledger_id"]))],
        ["Benchmark take-up, unchanged (`adu.takeup_feasible_annual`)",
         _ledger_entry_text(root, "adu.takeup_feasible_annual")],
    ]  # fmt: skip
    bridge = "\n".join(f"- {b}" for b in a.get("bridge") or [])
    return (
        _prereg_note(doc, "takeup_fit_adu")
        + "\n\n"
        + table(["", "Value"], rows)
        + ("\n\n" + bridge if bridge else "")
    )


def takeup_fit_mm(root: Path) -> str:
    """The six-city record, its bridge (evidence only) and the benchmark in the record's units."""
    doc = _takeup(root)
    if doc is None:
        return TAKEUP_PENDING
    m = doc["missing_middle"]
    p, s, lots = m["primary"], m["sensitivity"], m["lots_per_home"]

    def eff(e: Mapping[str, Any]) -> str:
        lo, hi = e["interval"]
        return f"{e['point']:+.3f} ({lo:+.2f} to {hi:+.2f})"

    rows = [
        [f"Change in 2-4 unit permits per 1,000 homes a year, {p['label']} (used)", eff(p)],
        [f"Same, {s['label']} (printed, not used)", eff(s)],
        ["Feasible single-family lots per home, bounded, not measured (bottom / middle / top)",
         f"{plain(lots['low'])} / {plain(lots['middle'])} / {plain(lots['high'])}"],
        ["What the pre-registered bridge gives per feasible lot a year (not used: evidence only)",
         _entry_text(p["entry"])],
        ["Benchmark rate, unchanged (`missing_middle.redevelopment_hazard_annual`)",
         _ledger_entry_text(root, "missing_middle.redevelopment_hazard_annual")],
    ]  # fmt: skip
    space = ((doc.get("engine_bounds") or {}).get("outcome_space") or {}).get(
        "mm_units_2_6_per_1000_homes_per_year_state"
    )
    if space:
        rows.append(
            ["The benchmark in the record's own units: new homes in 2-6 unit buildings per 1,000 "
             "existing homes a year, Pennsylvania (middle of the draws, 10th to 90th percentile)",
             f"{plain(space['p50'])} ({plain(space['p10'])} to {plain(space['p90'])})"]
        )  # fmt: skip
    cities = table(
        ["Place", "Change per 1,000 homes a year", "90% interval"],
        [[c["name"], f"{c['point']:+.3f}", f"{c['interval'][0]:+.2f} to {c['interval'][1]:+.2f}"]
         for c in m.get("per_city") or []],
    )  # fmt: skip
    why = " ".join(str(m.get("use_reason") or "").split())
    bridge = "\n".join(f"- {b}" for b in m.get("bridge") or [])
    parts = [_prereg_note(doc, "takeup_fit_mm"), table(["", "Value"], rows)]
    if why:
        parts.append(f"*Use: {m.get('use', 'evidence only')}. {why}*")
    if bridge:
        parts.append(bridge)
    parts.append("Each place on its own (for reading only; none is a variant):\n\n" + cities)
    return "\n\n".join(parts)


def _saved_states(root: Path) -> list[tuple[str, str]]:
    """``(code, name)`` of every real state the static site holds, in its own order."""
    index = _saved_json(root, "states.json") or {}
    return [
        (str(s["code"]), str(s.get("name") or s["code"]))
        for s in index.get("states") or []
        if not s.get("synthetic")
    ]


def takeup_fit_states(root: Path) -> str:
    """The fitted ADU row beside the ADU benchmark, per state, from the saved Alternatives."""
    rows, stamp = [], None
    for code, name in _saved_states(root):
        alt = _saved_json(root, f"{code}/alternatives.json")
        stamp = stamp or (alt and (alt.get("seed"), alt.get("draws")))
        view = ((alt or {}).get("reforms") or {}).get("adu")
        if not view:
            rows.append([name, "not in this build", "", "", ""])
            continue
        head = view.get("headline") or {}
        r = {x.get("id"): x for x in view.get("rows") or []}.get(TAKEUP_VARIANT)
        bench = f"{head.get('mid', '-')} ({head.get('range', '-')})"
        if not r or r.get("status") != "built":
            rows.append([name, bench, "not in the saved run", "", ""])
            continue
        a, d, above = r.get("added") or {}, r.get("diff") or {}, r.get("above") or {}
        rows.append([
            name,
            bench,
            f"{a.get('mid', '-')} ({a.get('range', '-')})",
            f"{d.get('mid', '-')} ({d.get('range', '-')})",
            f"{above.get('text', '-')} (MC SE {above.get('se_text', '-')})",
        ])  # fmt: skip
    if not rows:
        return "*No saved states: run `make export-static STATE=PA` first.*"
    header = [
        "State",
        "ADU benchmark, middle (likely range)",
        "Fitted upper reference, middle of the draws (likely range)",
        "Paired change against the benchmark (same draws)",
        "Draws above the benchmark",
    ]
    seed, draws = stamp or (None, None)
    note = (
        f"*Generated from `web/public/data/<state>/alternatives.json` (row `{TAKEUP_VARIANT}`, "
        f"seed {seed}, {number(draws or 0)} draws, on the benchmark's headline scope). The "
        "change is worked out draw "
        "by draw, never as a difference of two middles. The fitted row is a reference, never the "
        "headline, and it is never named the widest swing.*"
    )
    return note + "\n\n" + table(header, rows)


# --------------------------------------------------------------------------- states at a glance

STATE_RIGHTS_FILE = "assumptions/law/statutory_rights.yaml"
_THIN_WORDS = ("not read", "not in this build", "left out", "withheld", "refuse")


def _short_label(label: str) -> str:
    """The first clause of a report-card label (before a colon, bracket or comma)."""
    return re.split(r"[:(,]", str(label), maxsplit=1)[0].strip()


LAW_PARTS = ("adu", "missing_middle", "parking", "tod", "fees")
"""Parts an application block may hold, in the order the documents name them."""

_PART_WORDS = {
    "adu": "ADU",
    "missing_middle": "missing middle",
    "parking": "parking",
    "tod": "transit-oriented density",
    "fees": "fees",
}
"""Short words for the reform parts (labels only; no fact is typed here)."""


def _application_keys() -> tuple[str, ...]:
    """Every application block the engine reads for state rights in the no-reform case.

    Both lists the engine applies, ``law.state_rights.APPLICATION_KEYS`` and
    ``law.place_rights.APPLICATION_KEYS``, so a state is named only when its runs apply
    the rights.
    """
    keys: list[str] = []
    try:
        from visionhousing.law.state_rights import APPLICATION_KEYS as STATE_KEYS

        keys += list(STATE_KEYS)
    except ImportError:  # a tree without the state-rights module
        pass
    try:
        from visionhousing.law.place_rights import APPLICATION_KEYS as PLACE_KEYS

        keys += list(PLACE_KEYS)
    except ImportError:  # a tree without the place-rights module
        pass
    return tuple(dict.fromkeys(keys))


def _in_force_provisions(root: Path) -> set[str]:
    """Provision ids with a verified timeline record whose status is in force.

    Read from ``assumptions/law/timeline.yaml`` with the engine's own loader and its own
    list of in-force statuses (``law.timeline.IN_FORCE``).
    """
    path = root / "assumptions" / "law" / "timeline.yaml"
    if not path.is_file():
        return set()
    from visionhousing.law.timeline import IN_FORCE, load_timeline

    return {
        r.provision_id
        for r in load_timeline(path)
        if r.provision_id and r.review == "verified" and r.status in IN_FORCE
    }


def _state_provisions(root: Path, code: str) -> dict[str, Mapping[str, Any]]:
    """The provision rows of ``assumptions/law/states/<st>.yaml``, by provision id."""
    path = root / "assumptions" / "law" / "states" / f"{code.lower()}.yaml"
    if not path.is_file():
        return {}
    d = yaml.safe_load(path.read_text("utf-8")) or {}
    return {str(r.get("provision_id")): r for r in d.get("provisions") or [] if isinstance(r, dict)}


def _row_in_force(row: Mapping[str, Any]) -> bool:
    """A state-file provision row that is law: an in-force status, or enacted with a start date."""
    from visionhousing.law.timeline import IN_FORCE

    status = str(row.get("status") or "")
    return status in IN_FORCE or (status == "enacted" and row.get("effective") is not None)


def _rights_states(root: Path) -> dict[str, list[str]]:
    """Which states carry enacted state law in the no-reform case, and for which reforms.

    A reform part of an application block counts for a state when (a) the block names the
    state, (b) the state's law file lists the part's provision as law (an in-force status,
    or enacted with a start date) and (c) a verified timeline record has it in force (the
    record the engine reads). Parts come back in :data:`LAW_PARTS` order.
    """
    path = root / STATE_RIGHTS_FILE
    data = (yaml.safe_load(path.read_text("utf-8")) if path.is_file() else {}) or {}
    in_force = _in_force_provisions(root)
    found: dict[str, set[str]] = {}
    for key in _application_keys():
        block = data.get(key)
        if not isinstance(block, dict):
            continue
        for st in block.get("states") or []:
            code = str(st).upper()
            rows = _state_provisions(root, code)
            for part in LAW_PARTS:
                part_block = block.get(part)
                pid = part_block.get("provision") if isinstance(part_block, dict) else None
                row = rows.get(str(pid)) if pid else None
                if row is not None and _row_in_force(row) and pid in in_force:
                    found.setdefault(code, set()).add(part)
    return {st: [p for p in LAW_PARTS if p in parts] for st, parts in found.items()}


def _law_words(root: Path, code: str, card: Mapping[str, Any] | None) -> str:
    """How far the state's own law is read into the model, in words, from the law files."""
    words = []
    if (root / "assumptions" / "calibration" / f"already_legal_{code.lower()}.yaml").is_file():
        words.append("state law read into the already-legal share")
    rights = _rights_states(root).get(code)
    if rights:
        words.append(
            "enacted state laws read and applied: "
            + _and([_PART_WORDS[r] for r in rights])
            + " (in the no-reform baseline from their start dates)"
        )
    ids = {r.get("id") for r in (card or {}).get("inputs") or []}
    if "state_bills" in ids:
        words.append("state bills and statutes read")
    law = root / "assumptions" / "law" / "states" / f"{code.lower()}.yaml"
    if not words and law.is_file():
        d = yaml.safe_load(law.read_text("utf-8")) or {}
        rows = [p for p in d.get("provisions") or [] if isinstance(p, dict)]
        dates = [str(p.get("checked_on")) for p in rows if p.get("checked_on")]
        when = f" (checked {max(dates)})" if dates else ""
        benchmark = [p for p in rows if p.get("reform") in LAW_PARTS and _row_in_force(p)]
        if not d.get("records") and not benchmark:
            words.append(f"searched, no state reform law found{when}: national default ranges")
        else:
            words.append(f"state law read{when}")
    return "; ".join(words) or "not read: national default ranges"


def _local_words(root: Path, code: str) -> str:
    """How many places have local zoning rules read and verified, and what uses them.

    Pennsylvania's municipal rules feed its runs through the law hooks. Elsewhere a
    reading feeds only the named variants that read it (:func:`_reading_variants`), so the
    words name them; readings no variant reads say "not yet used", so a table never reads as
    if they fed a number. Where only parking variants read them, the words also say how many
    places give a minimum on the run's as-of date (:func:`_parking_places_used`).
    """
    from visionhousing.law.local_readings import load_local_readings

    n = 0
    if code == "PA":
        data = yaml.safe_load((root / "assumptions/law/municipal_rules.yaml").read_text("utf-8"))
        n = sum(r.get("status") == "verified" for r in data["rules"])
    local = load_local_readings(root / "assumptions/law/local_readings.yaml")
    n += sum(p.state == code and p.status == "verified" for p in local.places)
    if not n:
        return "none read"
    words = f"{number(n)} place" + ("" if n == 1 else "s")
    own = _reading_variants(root, code) if code != "PA" else []
    if not own:
        return words if _local_used(root, code) else words + ", not yet used"
    which = ("named variant " if len(own) == 1 else "named variants ") + _and(
        [f"`{v}`" for v in own]
    )
    used = _parking_places_used(root, code, own)
    if used is None:
        return f"{words}, used in {which}"
    k, on = used
    if not k:
        return f"{words}, read for {which}; none counts on the as-of date ({on})"
    return f"{words}, {'' if k == n else number(k) + ' '}used in {which}"


def _run_as_of(root: Path) -> Any:
    """The runs' as-of date (``assumptions/outcome.yaml`` of ``root``, else the repository's)."""
    from visionhousing.law.inforce import run_as_of

    path = root / "assumptions/outcome.yaml"
    return run_as_of(path if path.is_file() else None)


def _parking_places_used(root: Path, code: str, variants: list[str]) -> tuple[int, str] | None:
    """Places whose verified parking minimum the state's parking variants read on the as-of date.

    ``None`` unless every variant that reads the state's readings is a parking one (option
    ``minimums: local_readings``). The count follows the engine's own rule
    (:func:`visionhousing.engine.law_floor.local_parking_minimums`: verified, checked by and
    in force on the as-of date, no open flag, a number), so the table and the runs agree.
    Whether the pack can place each one on tracts is the run's to say (its notes).

    Returns:
        ``(places, as-of date in ISO form)``.
    """
    from visionhousing.engine.law_floor import load_local_settings, local_parking_minimums
    from visionhousing.law.local_readings import load_local_readings

    var = yaml.safe_load((root / "assumptions/variants.yaml").read_text("utf-8")) or {}
    opts = [(((var.get("variants") or {}).get(v) or {}).get("options") or {}) for v in variants]
    if not opts or any(o.get("minimums") != "local_readings" for o in opts):
        return None
    on = _run_as_of(root)
    table, _ = local_parking_minimums(
        code,
        as_of=on,
        readings=load_local_readings(root / "assumptions/law/local_readings.yaml"),
        settings=load_local_settings(root / "assumptions/variants.yaml"),
    )
    return int(table["geoid"].astype(str).nunique()), on.isoformat()


def _headline_local(root: Path, code: str) -> int:
    """How many verified local readings feed the state's HEADLINE runs (0 when none does).

    Only Pennsylvania's municipal rules do (through the law hooks); a reading that feeds only
    a named variant (Vermont, Wyoming, Ohio, Maine, North Carolina) is not in a headline.
    """
    if code != "PA":
        return 0
    data = yaml.safe_load((root / "assumptions/law/municipal_rules.yaml").read_text("utf-8"))
    return sum(r.get("status") == "verified" for r in data["rules"])


def _local_used(root: Path, code: str) -> int:
    """How many verified local readings of the state a run uses (0 when none is used).

    Pennsylvania's municipal rules feed its runs through the law hooks; elsewhere a
    reading counts only in a state some named variant reads (:func:`_reading_variants`),
    and, where only parking variants read them, only the places that give a minimum on the
    run's as-of date (:func:`_parking_places_used`).
    """
    from visionhousing.law.local_readings import load_local_readings

    n = _headline_local(root, code)
    own = _reading_variants(root, code)
    if own:
        used = _parking_places_used(root, code, own) if code != "PA" else None
        if used is not None:
            return n + used[0]
        local = load_local_readings(root / "assumptions/law/local_readings.yaml")
        n += sum(p.state == code and p.status == "verified" for p in local.places)
    return n


def _unused_readings(root: Path, code: str) -> str:
    """``7 parking rules were read 2026-12-06, not yet used`` for read but unused readings.

    When a named variant reads them but they were checked after the run's as-of date, the
    words say so instead.
    """
    from visionhousing.law.local_readings import load_local_readings

    if _local_used(root, code):
        return ""
    local = load_local_readings(root / "assumptions/law/local_readings.yaml")
    places = [p for p in local.places if p.state == code and p.status == "verified"]
    if not places:
        return ""
    topics = sorted({str(f.topic) for p in places for f in p.facts})
    kind = (topics[0] + " ") if len(topics) == 1 else ""
    when = max(str(p.reviewed_on) for p in places)
    rules = "rule was" if len(places) == 1 else "rules were"
    on = _run_as_of(root).isoformat()
    if _reading_variants(root, code) and when > on:
        late = f"read {when}, after the as-of date {on}, so none is used yet"
        return f"{number(len(places))} {kind}{rules} {late}"
    return f"{number(len(places))} {kind}{rules} read {when}, not yet used"


def _walk_words(alt: Mapping[str, Any] | None) -> str:
    """Whether the network-walk TOD variant was built (it needs the walksheds), from the data.

    Read from the state's saved alternatives: the row's status, and when it is not built,
    the first clause of the row's own reason (``absent``), so the table says why.
    """
    rows = (((alt or {}).get("reforms") or {}).get("tod") or {}).get("rows") or []
    row = {r.get("id"): r for r in rows}.get("tod_network_half_mile")
    if row is None:
        return "not in this build"
    if row.get("status") == "built":
        return "built"
    why = str(row.get("absent") or "").split(". ")[0].split(", ")[0].strip().rstrip(".")
    for lead in ("Not in this build:", "Not built:"):
        why = why.removeprefix(lead).strip()
    return f"not built: {why[:1].lower()}{why[1:]}" if why else "not built"


def states_at_a_glance(root: Path) -> str:
    """One row per state on the static site: inputs, what is thin, law read, local rules, walks."""
    rows = []
    for code, name in _saved_states(root):
        card = _saved_json(root, f"{code}/report-card.json")
        alt = _saved_json(root, f"{code}/alternatives.json")
        if card is None:
            rows.append([name, "not in this build", "-", _law_words(root, code, None),
                         _local_words(root, code), "-"])  # fmt: skip
            continue
        c = card.get("counts") or {}
        counts = " / ".join(
            number(c.get(k, 0)) for k in ("used", "available", "assumed", "missing")
        )
        thin = []
        for r in card.get("inputs") or []:
            limits = " ".join(r.get("limits") or []).lower()
            cov = r.get("coverage")
            if (r.get("status") == "missing" or (cov is not None and cov < 0.5)
                    or any(w in limits for w in _THIN_WORDS)):  # fmt: skip
                thin.append(_short_label(r.get("label", r.get("id"))))
        rows.append([name, counts, "; ".join(thin) or "-", _law_words(root, code, card),
                     _local_words(root, code), _walk_words(alt)])  # fmt: skip
    if not rows:
        return "*No saved states: run `make export-static STATE=PA` first.*"
    header = [
        "State",
        "Inputs used / available / assumed / missing",
        "Inputs thin or not in this build",
        "State law in the model",
        "Local zoning rules read",
        "Network walksheds",
    ]
    note = (
        "*Generated from `web/public/data/states.json`, each state's `report-card.json` and "
        "`alternatives.json`, `assumptions/law/` and `assumptions/calibration/`. The four "
        "counts sort the inputs on the state's data report card: used (in the state's data "
        "and read by the model), available (in the state's data but not read by the "
        "benchmark runs), assumed (not in the state's data, so a ledger range stands in) and "
        "missing (not in the state's data, with no ledger range standing in). An input is "
        "listed as thin when it is missing, less than half filled, or its card says it was not "
        'read. "National default ranges" means the ADU and missing-middle runs use the ledger\'s '
        "national ranges for the already-legal shares (`adu.already_legal_share`, "
        "`missing_middle.sf_only_zoned_share`).*"
    )
    return note + "\n\n" + table(header, rows)


def state_rights_notes(state: str) -> Builder:
    """The engine's own notes on state rights in the no-reform case, from the saved runs."""

    def build(root: Path) -> str:
        found = []
        for key in BENCHMARKS:
            run = _saved_run(root, state, key)
            if run is None:
                continue
            notes = ((run.get("reform_results") or {}).get(key) or {}).get("notes") or []
            found += [f"- {n}" for n in notes if str(n).startswith("State ") and "in force" in n]
        if not found:
            return (
                f"*No saved runs for {state} with state-rights notes: run "
                f"`make export-static STATE={state}`.*"
            )
        note = (
            "*Generated from the notes of the default runs saved in "
            f"`web/public/data/{state}/runs/`.*"
        )
        return note + "\n\n" + "\n".join(found)

    return build


def states_list(root: Path) -> str:
    """The states the static site holds, in words, with how far each state's law is read."""
    states = _saved_states(root)
    if not states:
        return "*No saved states: run `make export-static STATE=PA` first.*"
    # Thin = the state's HEADLINE runs on the national default ranges: no state reform law and
    # no local rule in a headline. A reading that feeds only a named variant does not count.
    thin = [(code, name) for code, name in states
            if "national default ranges" in _law_words(root, code, None)
            and not _headline_local(root, code)]  # fmt: skip
    names = [name for _, name in states]
    text = (
        f"The static site holds {number(len(states))} states: "
        + ", ".join(names[:-1])
        + (f" and {names[-1]}" if len(names) > 1 else names[0])
        + "."
    )
    if thin:
        unused = [
            f"{name}: {words}" if len(thin) > 1 else words
            for code, name in thin
            if (words := _unused_readings(root, code))
        ]
        text += (
            " "
            + _and([name for _, name in thin])
            + (" run" if len(thin) > 1 else " runs")
            + " on national data and the ledger's national default ranges: no state reform law "
            "was found there and no local zoning rule enters a headline"
            + (f" ({'; '.join(unused)})" if unused else "")
            + (", so their results rest" if len(thin) > 1 else ", so its results rest")
            + " on the least state-specific information in the tool."
        )
    return f"*Generated from `web/public/data/states.json` and `assumptions/law/`.* {text}"


def _and(items: list[str]) -> str:
    """``a``, ``a and b``, ``a, b and c``."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# ------------------------------------------------------- per-state blocks (review additions)

_STAGE_WORDS = (("headway", "frequent stop"), ("feasible", "feasible"))
"""The two status-ladder stages a TOD status line quotes, by stage key, with their words."""


def _tod_view(root: Path, code: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The saved TOD run's reform record and its status view (``status_views.tod``)."""
    run = _saved_run(root, code, "tod")
    if run is None or "tod" not in (run.get("reform_results") or {}):
        return None
    return run["reform_results"]["tod"], ((run.get("status_views") or {}).get("tod") or {})


def _window(root: Path) -> str:
    """The five-year window in words (``first-last``), from the ledger's baseline entries."""
    ledger = _ledger(root)
    first = int(ledger["baseline.first_year"].central)
    last = first + int(ledger["baseline.horizon_years"].central) - 1
    return f"{first}-{last}"


def tod_status_lines(root: Path) -> str:
    """One line per state whose transit-oriented density result is not shown or adds no homes.

    Every word is the saved run's: ``status_views.tod`` (``shown``, ``label``, ``rule``, the
    state cells of the "frequent stop" and "feasible" stages, the measured-part text) and
    ``reform_results.tod.added``. A state not measured statewide is never written as a zero.
    """
    lines = []
    for code, name in _saved_states(root):
        got = _tod_view(root, code)
        if got is None:
            continue
        o, view = got
        added = o.get("added") or {}
        cells = {
            c.get("stage"): c.get("word") for c in (view.get("state") or {}).get("cells") or []
        }
        stages = "; ".join(
            f"{word}: {str(cells[key]).lower()}" for key, word in _STAGE_WORDS if key in cells
        )
        label = str(view.get("label") or "").rstrip(".")
        if view.get("shown") is False or o.get("shown") is False:
            m = view.get("measured") or {}
            text = f"- **{name}: not measured statewide.** {label}. {view.get('rule', '')}"
            text += f" Status ladder, state: {stages}." if stages else ""
            if m.get("text"):
                text += f" {m['text']}." + (f" {m['help']}" if m.get("help") else "")
            lines.append(text.rstrip())
        elif added.get("p90") == 0:
            text = f"- **{name}: measured; adds no homes in its likely range.** {label}."
            text += f" Status ladder, state: {stages}." if stages else ""
            lines.append(text)
    if not lines:
        return "*No saved state has a transit-oriented density result that is zero or not shown.*"
    note = (
        "*Generated from each state's `web/public/data/<state>/runs/tod.json` (`status_views.tod` "
        "and `reform_results.tod.added`). Listed: every state where transit-oriented density is "
        "not shown statewide, or is measured and adds no homes in its likely range (P10 to P90 all "
        "zero; a few draws may add some).*"
    )
    return note + "\n\n" + "\n".join(lines)


def ten_state_medians(root: Path) -> str:
    """Every saved state's middle and likely range for each benchmark and all five together.

    Each reform cell is that reform's own saved run (``runs/<reform>.json``,
    ``package.combined``); all five together is ``runs/package.json``. A reform whose
    ``reform_results.<reform>.shown`` is false reads "Not measured" and no number.
    """
    rows, stamp = [], None
    titles: dict[str, str] = {}
    for code, name in _saved_states(root):
        cells, unmeasured = [name], False
        for key in BENCHMARKS:
            run = _saved_run(root, code, key)
            if run is None or not run.get("package"):
                cells.append("not in this build")
                continue
            stamp = stamp or (run.get("seed"), run.get("draws"))
            o = (run.get("reform_results") or {}).get(key) or {}
            titles.setdefault(key, str(o.get("title") or key))
            if o.get("shown") is False or _not_measured(o) is not None:
                cells.append("Not measured")
                unmeasured = True
                continue
            c = run["package"]["combined"]
            if all(shown(c[q]) == "0" for q in ("p10", "p50", "p90")):
                cells.append("0 (measured)")  # measured and found to add none, as in the deck
                continue
            cells.append(f"{shown(c['p50'])} ({shown(c['p10'])} to {shown(c['p90'])})")
        pkg = _saved_run(root, code, "package")
        if pkg is None or not pkg.get("package"):
            cells.append("not in this build")
        else:
            c = pkg["package"]["combined"]
            tail = " (measured parts only)" if unmeasured else ""
            cells.append(f"{shown(c['p50'])} ({shown(c['p10'])} to {shown(c['p90'])}){tail}")
        rows.append(cells)
    if not rows:
        return "*No saved states: run `make export-static STATE=PA` first.*"
    seed, draws = stamp or (None, None)
    header = ["State", *(titles.get(k, k) for k in BENCHMARKS), "All five together"]
    note = (
        f"*Generated from `web/public/data/<state>/runs/<reform>.json` (`package.combined`) and "
        f"`runs/package.json` (seed {seed}, {number(draws or 0)} draws). Each cell: homes "
        f'added {_window(root)}, middle (P10 to P90). "Not measured" means the saved run does not '
        "show the reform statewide (`reform_results.<reform>.shown` is false); it is not a "
        'zero, and the all-five cell then counts the measured parts only. "0 (measured)" is a '
        "reform measured and found to add no homes.*"
    )
    return note + "\n\n" + table(header, rows)


MATRIX_WORDS = {
    "local": "local evidence",
    "law": "official law",
    "transfer": "transferred data",
    "judgement": "judgement",
    "none": "not measured",
    "no_law": "none in force",
}
"""The words a cell of the state input matrix may hold."""

_KIND_WORDS = {"calibrated": "local", "sourced": "transfer", "benchmark": "law"}
"""Ledger kinds mapped to matrix words; any other kind (judgement) reads as judgement."""


def _ledger_kind(root: Path, pid: str) -> str:
    """The matrix word key for one ledger entry, from its ``kind``."""
    ledger = _ledger(root)
    if pid not in ledger:
        return "none"
    return _KIND_WORDS.get(ledger[pid].kind, "judgement")


def _legal_share_cell(root: Path, code: str) -> str:
    """The ADU already-legal share: a town-rule table, a state-law table, or the ledger's range."""
    from visionhousing.scenarios.adu import legal_share_paths, parse_legal_share, read_yaml

    folder = root / "assumptions" / "calibration"
    for path in legal_share_paths(folder):
        t = parse_legal_share(read_yaml(path), name=path.name)
        if t.state.upper() == code:
            return "local" if t.kind == "calibrated" else "law"
    return _ledger_kind(root, "adu.already_legal_share")


def _reliability_states(root: Path) -> set[str]:
    """States the baseline hold-out reliability study was run for."""
    path = root / "assumptions" / "calibration" / "baseline_reliability.yaml"
    if not path.is_file():
        return set()
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(s).upper() for s in d.get("states") or {}}


def state_input_matrix(root: Path) -> str:
    """One row per saved state: what kind of evidence stands behind each key input.

    Every cell is derived from the files: the already-legal tables
    (``assumptions/calibration/``) and the ledger kind, the TOD status view of the saved run,
    the local readings, the application blocks and law files (``assumptions/law/``), the
    baseline reliability study and the saved alternatives' walkshed row.
    """
    index = {
        str(s["code"]): s for s in (_saved_json(root, "states.json") or {}).get("states") or []
    }
    reliability = _reliability_states(root)
    rights = _rights_states(root)
    rows, thin, mismatch = [], [], []
    for code, name in _saved_states(root):
        got = _tod_view(root, code)
        bus = "none" if got is None or got[1].get("shown") is False else "local"
        local = "none" if _local_words(root, code) == "none read" else "local"
        law_file = (root / "assumptions" / "law" / "states" / f"{code.lower()}.yaml").is_file()
        card = _saved_json(root, f"{code}/report-card.json")
        bills = any(r.get("id") == "state_bills" for r in (card or {}).get("inputs") or [])
        legal = _legal_share_cell(root, code)
        if rights.get(code) or legal == "law":
            law = "law"
        else:
            law = "no_law" if (law_file or bills) else "none"
        walk = (
            "local"
            if _walk_words(_saved_json(root, f"{code}/alternatives.json")) == "built"
            else "none"
        )
        hold = "local" if code in reliability else "none"
        if (index.get(code) or {}).get("thin"):
            (thin if hold == "none" else mismatch).append(name)
        rows.append([
            name + (" (thin data)" if (index.get(code) or {}).get("thin") else ""),
            MATRIX_WORDS[legal],
            MATRIX_WORDS[_ledger_kind(root, "missing_middle.sf_only_zoned_share")],
            MATRIX_WORDS[bus],
            MATRIX_WORDS[local],
            MATRIX_WORDS[law] + (
                ": " + _and([_PART_WORDS[r] for r in rights[code]]) if rights.get(code) else ""
            ),
            MATRIX_WORDS[hold],
            MATRIX_WORDS[walk],
        ])  # fmt: skip
    if not rows:
        return "*No saved states: run `make export-static STATE=PA` first.*"
    header = [
        "State",
        "Already-legal share (ADU)",
        "Single-family-only share (missing middle)",
        "Bus schedules measured",
        "Local zoning rules read",
        "State law applied",
        "Baseline hold-out study",
        "Walksheds",
    ]
    note = (
        "*Generated from `web/public/data/states.json` (`thin`), each state's saved "
        "`runs/tod.json` (`status_views.tod`) and `alternatives.json`, `assumptions/law/` "
        "(application blocks, state law files, local readings), `assumptions/calibration/` "
        "(already-legal tables, `baseline_reliability.yaml`) and the ledger kind of "
        "`adu.already_legal_share` and `missing_middle.sf_only_zoned_share`. Words: local "
        "evidence (read or measured for this state), official law (a statute applied by the "
        "engine), judgement (the ledger's national range), not measured, none in force (state "
        "law was read and no benchmark reform law is in force). Bus schedules count as measured "
        "only when the run shows a statewide transit-oriented density range.*"
    )
    tail = ""
    if thin:
        tail += (
            f'\n\n*"Thin data" ({_and(thin)}): the baseline hold-out reliability study was not '
            "re-run for these states (no entry in `baseline_reliability.yaml`).*"
        )
    if mismatch:
        tail += (
            f"\n\n*Tagged thin data although the hold-out study holds them: {_and(mismatch)}. "
            "The tag and the study file disagree; re-export the static site.*"
        )
    return note + "\n\n" + table(header, rows) + tail


def ledger_evidence_counts(root: Path) -> str:
    """Ledger entries in all, by kind and by status, and the judgements that cite no source."""
    ledger = _ledger(root)
    items = list(ledger.items())
    kinds = Counter(p.kind for _, p in items)
    statuses = Counter(p.status for _, p in items)
    bare = sum(1 for _, p in items if p.kind == "judgement" and not p.source)
    by_kind = ", ".join(f"{k} {number(n)}" for k, n in sorted(kinds.items(), key=lambda t: -t[1]))
    by_status = ", ".join(
        f"{s} {number(n)}" for s, n in sorted(statuses.items(), key=lambda t: -t[1])
    )
    return (
        "*Generated from `assumptions/parameters.yaml`.* "
        f"The Assumption Ledger holds {number(len(items))} entries. By kind: {by_kind}. "
        f"By status: {by_status}. {number(bare)} of the {number(kinds.get('judgement', 0))} "
        "judgement entries cite no source (an empty `source` list): their ranges rest on the "
        "team's reasoning, written in each entry's rationale."
    )


FEE_PARKING_VARIANTS = (
    ("parking", ("parking_verified_minimums", "parking_no_response", "parking_all_surface",
                 "parking_all_structured")),
    ("fees", ("fees_documented_local", "fees_delayed_capacity", "fees_funded_backfill",
              "fees_deferral")),
)  # fmt: skip
"""The existing fee and parking variants shown beside their benchmark (Technical Appendix D)."""


def variants_fees_parking(state: str) -> Builder:
    """Existing fee and parking variants beside the benchmark, from the saved Alternatives.

    Each cell is the row's own shown text (``alternatives.json``: ``added.mid``,
    ``added.range``). The fee benchmark's public cost per added home is the saved run's
    readout (``runs/fees.json``, ``readouts.cost_per_added_home``) when it carries one.
    """

    def build(root: Path) -> str:
        alt = _saved_json(root, f"{state}/alternatives.json")
        reforms = (alt or {}).get("reforms") or {}
        if not reforms:
            return f"*No saved alternatives for {state}: run `make export-static STATE={state}`.*"
        fees_run = _saved_run(root, state, "fees")
        cost = (((fees_run or {}).get("reform_results") or {}).get("fees") or {}).get(
            "readouts"
        ) or {}
        cost = cost.get("cost_per_added_home") or {}
        rows = []
        for reform, ids in FEE_PARKING_VARIANTS:
            view = reforms.get(reform) or {}
            head = view.get("headline") or {}
            title = view.get("title") or reform
            bench_cost = "-"
            if reform == "fees" and cost.get("p50") is not None:
                bench_cost = (
                    f"${shown(cost['p50'])} (${shown(cost['p10'])} to ${shown(cost['p90'])})"
                )
            bench = f"{head.get('mid', '-')} ({head.get('range', '-')})"
            rows.append([f"{title}: benchmark", bench, bench_cost])
            by_id = {r.get("id"): r for r in view.get("rows") or []}
            for vid in ids:
                r = by_id.get(vid)
                if not r or r.get("status") != "built":
                    rows.append([f"`{vid}`", "not in the saved run", "-"])
                    continue
                a = r.get("added") or {}
                rows.append([f"`{vid}`: {r.get('title', vid)}",
                             f"{a.get('mid', '-')} ({a.get('range', '-')})",
                             "not in the saved run" if reform == "fees" else "-"])  # fmt: skip
        seed, draws = (alt or {}).get("seed"), (alt or {}).get("draws")
        note = (
            f"*Existing variants; sensitivity, not validation. Generated from "
            f"`web/public/data/{state}/alternatives.json` (seed {seed}, {number(draws or 0)} "
            f"draws) and the fee run's public-cost readout (`runs/fees.json`, "
            "`readouts.cost_per_added_home`: fee revenue given up / added homes, in each draw). "
            "A variant's cost per added home is not in the saved run.*"
        )
        header = ["Run", f"Added homes {_window(root)}, middle (likely range)",
                  "Public cost per added home, middle (likely range)"]  # fmt: skip
        return note + "\n\n" + table(header, rows)

    return build


# --------------------------------------------------------------------------- static-site size

STATIC_SITE_SETTINGS = "assumptions/static_site.yaml"


def static_budget(root: Path) -> str:
    """The static site's two size limits (from the exporter) and the folder as measured now."""
    from visionhousing import export_static as ex

    folder = root / "web" / "public" / "data"
    mib = 2**20
    raw, packed = ex.folder_size(folder), ex.folder_gzip_size(folder)
    rows = [
        ["Whole folder, uncompressed", f"{ex.SIZE_LIMIT_BYTES / mib:g} MB", f"{raw / mib:.2f} MB"],
        [f"Whole folder, each file gzip-compressed (level {ex.GZIP_LEVEL})",
         f"{ex.GZIP_LIMIT_BYTES / mib:g} MB", f"{packed / mib:.2f} MB"],
    ]  # fmt: skip
    settings = root / STATIC_SITE_SETTINGS
    own = (yaml.safe_load(settings.read_text("utf-8")) or {}) if settings.is_file() else {}
    budget = (own.get("state_budget") or {}) if isinstance(own, dict) else {}
    for code, name in _saved_states(root):
        mb = budget.get("mb") if code in (budget.get("for") or []) else None
        cap = f"{mb:g} MB (its own budget)" if mb else "no budget of its own"
        rows.append([f"{name} folder, uncompressed", cap,
                     f"{ex.folder_size(folder / code) / mib:.2f} MB"])  # fmt: skip
    note = (
        "*Generated from the limits in `src/visionhousing/export_static.py` (`SIZE_LIMIT_BYTES`, "
        "`GZIP_LIMIT_BYTES`) and the files in `web/public/data/` as they are now; MB = 2^20 "
        "bytes. A state's own budget is read from `state_budget` in "
        f"`{STATIC_SITE_SETTINGS}` when it is set there.*"
    )
    return note + "\n\n" + table(["Part", "Limit", "Now"], rows)


# --------------------------------------------------------------------------- Ask assistant

ASK_DIR = "assumptions/ask"
ASK_EVAL_DIR = "docs/ask_eval"
ASK_NOT_RUN = (
    "**Not run yet.** No live score exists. The live question set needs the model key and "
    "real-state runs. Until a live run is saved in `docs/ask_eval/`, the only run is the "
    "scripted dry run inside the tests: a plumbing check of the loop, the tools and the "
    "scorer, never a measure of the model's answers."
)


def _ask_yaml(root: Path, name: str) -> dict[str, Any]:
    """One settings file of the Ask assistant, or an empty dict when it is not there."""
    path = root / ASK_DIR / name
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data if isinstance(data, dict) else {}


def _first_sentence(text: str) -> str:
    """The first sentence of a description (up to the first full stop and a space)."""
    words = " ".join(str(text).split())
    cut = re.search(r"\.\s", words)
    return words[: cut.start() + 1] if cut else words


def ask_settings(root: Path) -> str:
    """The Ask assistant's model and limits, copied from its settings file."""
    s = _ask_yaml(root, "settings.yaml")
    if not s:
        return "*The Ask assistant is not in this build.*"
    model, loop, req, lim = s["model"], s["loop"], s["request"], s["limits"]
    retries = int(model.get("retries", 0))
    rows = [
        [
            "Model, by default (the `VISIONHOUSING_ASK_MODEL` variable replaces it)",
            f"`{model['id']}`",
        ],
        ["Model service address", str(model["url"])],
        [
            "Wait for one model reply",
            f"{number(model['timeout_seconds'])} seconds, then "
            f"{number(retries)} more {'try' if retries == 1 else 'tries'} on a busy or failed "
            "service",
        ],
        ["Model requests in one ask (the last may not call a tool)", number(loop["max_rounds"])],
        ["Most tokens the model may write in one reply", number(loop["max_output_tokens"])],
        ["Most characters of one tool result sent to the model", number(loop["max_result_chars"])],
        ["Length of a question", f"1 to {number(req['max_question_chars'])} characters"],
        ["Earlier turns sent back with a new question", number(req["max_past_turns"])],
        [
            "Asks from one client address",
            f"{number(lim['asks_per_window'])} in {plain(lim['window_seconds'] / 60)} minutes",
        ],
        [
            "Model requests a day, whole server (each round and each retry counts)",
            number(lim["daily_model_requests"]),
        ],
    ]
    if "max_concurrent_asks" in lim:
        wait = lim.get("busy_retry_seconds")
        rows.append(
            [
                "Asks the server runs at once",
                f"{number(lim['max_concurrent_asks'])}; one more is told to wait"
                + (f" {number(wait)} seconds" if wait is not None else ""),
            ]
        )
    if req.get("routes"):
        rows.append(["Screens a question's context may name",
                     ", ".join(f"`{r}`" for r in req["routes"])])  # fmt: skip
    note = (
        f"*Generated from `{ASK_DIR}/settings.yaml`. The counters live in the server's memory, "
        "so a restart resets them.*"
    )
    return note + "\n\n" + table(["Setting", "Value"], rows)


def ask_tools(root: Path) -> str:
    """The tools the model may call: name, the module that runs it, its first sentence."""
    tools = _ask_yaml(root, "tools.yaml").get("tools") or {}
    if not tools:
        return "*The Ask assistant is not in this build.*"
    where: dict[str, str] = {}
    folder = root / "src" / "visionhousing" / "ask" / "tools"
    for path in sorted(folder.glob("*.py")) if folder.is_dir() else []:
        text = path.read_text(encoding="utf-8")
        found = re.search(r"^EXECUTORS\b[^=]*=\s*\{(.*?)\}", text, re.S | re.M)
        for name in re.findall(r"[\"'](\w+)[\"']\s*:", found.group(1) if found else ""):
            where[name] = path.name
    order = sorted(tools, key=lambda n: (int(tools[n].get("order", 1000)), n))
    rows = [
        [f"`{n}`", f"`{where[n]}`" if n in where else "not in this build",
         _first_sentence(tools[n].get("description", ""))]
        for n in order
    ]  # fmt: skip
    note = (
        f"*Generated from `{ASK_DIR}/tools.yaml` (the words the model sees) and the "
        "`EXECUTORS` of each module in `src/visionhousing/ask/tools/`.*"
    )
    return note + "\n\n" + table(["Tool", "Module", "What it returns"], rows)


def _ask_live_run(root: Path) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The latest saved live run (its ``run.json`` and ``score.json``), or None."""
    folder = root / ASK_EVAL_DIR
    found = []
    for meta_path in sorted(folder.glob("*/run.json")) if folder.is_dir() else []:
        score_path = meta_path.with_name("score.json")
        if not score_path.is_file():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("mode") != "live":
            continue
        score = json.loads(score_path.read_text(encoding="utf-8"))
        found.append((str(meta.get("finished") or ""), meta_path.parent.name, meta, score))
    if not found:
        return None
    _, _, meta, score = max(found, key=lambda f: (f[0], f[1]))
    return meta, score


def _pct(share: Any) -> str:
    """A share (0 to 1) as a percent, never in exponent form."""
    return "-" if share is None else f"{plain(100 * float(share))}%"


def ask_eval_score(root: Path) -> str:
    """The question set, its targets, and the latest saved live score (or "not run yet")."""
    targets = _ask_yaml(root, "eval.yaml").get("targets") or {}
    sizes = []
    for path in sorted((root / ASK_DIR / "questions").glob("*.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        sizes.append((str(doc.get("category") or path.stem), len(doc.get("specs") or [])))
    lines = [
        f"*Generated from `{ASK_DIR}/questions/`, the `targets` in `{ASK_DIR}/eval.yaml` and "
        f"the latest live run saved in `{ASK_EVAL_DIR}/` (its `run.json` and `score.json`). "
        "No score is typed by hand.*",
        "",
        f"The question set: {number(sum(n for _, n in sizes))} questions in "
        f"{number(len(sizes))} groups ({', '.join(f'{c} {n}' for c, n in sizes)}). A question "
        "can expand to one copy per state.",
        "",
    ]
    share_aim = targets.get("share_correct")
    cite_aim = targets.get("made_up_citations")
    runs_aim = targets.get("full_runs_after_change")
    aims = [
        ["Answers scored correct", "-" if share_aim is None else f"at least {_pct(share_aim)}"],
        ["Made-up citations", "-" if cite_aim is None else f"at most {number(cite_aim)}"],
        ["Full runs of the set after any change to the instructions or a tool",
         "-" if runs_aim is None else number(runs_aim)],
    ]  # fmt: skip
    run = _ask_live_run(root)
    if run is None:
        return "\n".join(lines) + table(["Target", "Aim"], aims) + "\n\n" + ASK_NOT_RUN
    meta, score = run
    s = score.get("summary") or {}
    share, made_up = s.get("share_correct"), s.get("made_up_citations")
    got = [_pct(share), "-" if made_up is None else number(made_up), "-"]
    met = [
        "-" if share is None or share_aim is None else ("yes" if share >= share_aim else "no"),
        "-" if made_up is None or cite_aim is None else ("yes" if made_up <= cite_aim else "no"),
        "-",
    ]
    rows = [[a, b, g, m] for (a, b), g, m in zip(aims, got, met, strict=True)]
    states = meta.get("states") or []
    lines += [
        table(["Target", "Aim", "Latest live run", "Met"], rows),
        "",
        f"Latest live run: `{meta.get('run_id', '-')}`, model `{meta.get('model') or '-'}`, "
        f"finished {str(meta.get('finished') or '-')[:10]}, states "
        f"{', '.join(states) if states else '-'}; {number(s.get('correct', 0))} of "
        f"{number(s.get('asked', 0))} answers correct. One run is one run: the score moves by a "
        "few questions between runs.",
        "",
        table(["Group", "Asked", "Correct"],
              [[c, number(v.get("asked", 0)), number(v.get("correct", 0))]
               for c, v in (s.get("by_category") or {}).items()]),
    ]  # fmt: skip
    return "\n".join(lines)


# --------------------------------------------------------------------------- driver

Builder = Callable[[Path], str]

DOCUMENTS: dict[str, dict[str, Builder]] = {
    "README.md": {
        "states_list": states_list,
        "results_pa": headline_table("PA", bills=False, docs_link=RESTATEMENT_DOC),
    },
    "DATA_PROVENANCE.md": {
        "provenance_table": provenance_table,
        "calibration_provenance": calibration_provenance,
        "feeds_without_terms": feeds_without_terms,
    },
    "DISCLOSURES.md": {
        "browser_libraries": browser_libraries,
        "dependency_table": dependency_table,
        "licence_exceptions": licence_exceptions,
        "composite_licences": composite_licences,
        "dataset_licences": dataset_licences,
    },
    "docs/MODEL_AND_ASSUMPTIONS.md": {
        "tod_status_wy": tod_status("WY"),
        "key_assumptions": key_assumptions,
        "ledger_summary": ledger_summary,
        "sparse_state_comparison": sparse_state_comparison,
        "baseline_contest_pa": baseline_contest("PA"),
        "baseline_reliability": baseline_reliability,
        "headline_table_pa": headline_table("PA", docs_link="restatement_2026-12.md"),
        "top_drivers_pa": top_drivers("PA"),
        "law_readings": law_readings,
        "states_at_a_glance": states_at_a_glance,
        "ledger_evidence_counts": ledger_evidence_counts,
        "county_model_overview": county_model_overview,
    },
    "docs/methods/fees.md": {
        "local_fee_prototypes": local_fee_prototypes,
    },
    "docs/methods/tod.md": {
        "tod_status_lines": tod_status_lines,
    },
    "docs/methods/adu.md": {
        "zoning_district_variants_pa": variant_table("PA", "adu", ZONING_DISTRICT_VARIANTS),
    },
    "docs/modules/zone_rules.md": {
        "zoning_district_variants_pa": variant_table("PA", "adu", ZONING_DISTRICT_VARIANTS),
    },
    "docs/modules/baseline.md": {
        "baseline_reconciliation": baseline_reconciliation,
    },
    "docs/TECHNICAL_APPENDIX.md": {
        "tod_status_wy_appendix": tod_status("WY"),
        "assumption_table_sourced": assumption_table_sourced,
        "assumption_table_judgement": assumption_table_judgement,
        "sparse_state_inputs": sparse_state_inputs,
        "annual_table_pa": annual_table("PA"),
        "baseline_calibration": baseline_calibration,
        "baseline_rule_table": baseline_rule_table,  # moved from the Overview (plain-language pass)
        "baseline_reconciliation": baseline_reconciliation,
        "headline_table_ma": headline_table("MA"),
        "headline_table_wy": headline_table("WY"),
        "county_model_scores": county_model_scores,
        "county_model_beside": county_model_beside,
        "county_model_groups": county_model_groups,
        "takeup_fit_states": takeup_fit_states,
        "state_rights_notes_nc": state_rights_notes("NC"),
        "headline_table_oh": headline_table("OH"),
        "headline_table_nc": headline_table("NC"),
        "headline_table_mi": headline_table("MI"),
        "state_rights_notes_or": state_rights_notes("OR"),
        "tod_status_or_appendix": tod_status("OR"),
        "headline_table_or": headline_table("OR"),
        "state_rights_notes_wa": state_rights_notes("WA"),
        "tod_status_wa_appendix": tod_status("WA"),
        "headline_table_wa": headline_table("WA"),
        "state_rights_notes_me": state_rights_notes("ME"),
        "tod_status_me_appendix": tod_status("ME"),
        "headline_table_me": headline_table("ME"),
        "ten_state_medians": ten_state_medians,
        "tod_status_lines": tod_status_lines,
        "state_input_matrix": state_input_matrix,
        "variants_fees_parking_pa": variants_fees_parking("PA"),
    },
    "docs/methods/county_model.md": {
        "county_model_findings": county_model_findings,
        "county_model_beside": county_model_beside,
        "county_model_scores": county_model_scores,
        "county_model_groups": county_model_groups,
    },
    "docs/modules/context_county_model.md": {
        "county_model_findings": county_model_findings,
        "county_model_scores": county_model_scores,
    },
    "docs/USER_GUIDE.md": {
        "county_model_counts": county_model_counts,
    },
    "docs/methods/takeup_fit.md": {
        "takeup_fit_adu": takeup_fit_adu,
        "takeup_fit_mm": takeup_fit_mm,
        "takeup_fit_states": takeup_fit_states,
    },
    "docs/modules/web.md": {
        "static_budget": static_budget,
    },
    "docs/methods/ask_assistant.md": {
        "ask_settings": ask_settings,
        "ask_eval_score": ask_eval_score,
    },
    "docs/modules/ask.md": {
        "ask_tools": ask_tools,
    },
    "docs/restatement_2026-12.md": {
        "restatement_table": restatement_table,
        "restatement_causes": restatement_causes,
    },
    "docs/POLICY_SCENARIO_COMPARISON.md": {
        "headline_table_pa": headline_table(
            "PA", docs_link="restatement_2026-12.md", bill_scope=False
        ),  # the bills' scope lines repeat the ADU line: 4-page limit
        "package_waterfall_pa": package_waterfall("PA"),
        "top_drivers_pa": top_drivers("PA", per_reform=1),  # one per reform: 4-page limit
        "near_tie_pa": near_tie("PA", ("adu", "fees"), first="adu.already_legal_share", limit=0),
    },
}


def render(
    root: Path, documents: Mapping[str, Mapping[str, Builder]] = DOCUMENTS
) -> dict[Path, str]:
    """Return the new text of every document, with each generated block rebuilt."""
    out = {}
    for rel, builders in documents.items():
        path = root / rel
        text = path.read_text(encoding="utf-8")
        for name, build in builders.items():
            try:
                text = replace_block(text, name, build(root))
            except BlockError as err:
                raise BlockError(f"{rel}: {err}") from None
        out[path] = text
    return out


def stale(root: Path) -> list[str]:
    """Return the documents whose generated blocks differ from what would be written."""
    return [
        path.relative_to(root).as_posix()
        for path, text in render(root).items()
        if path.read_text(encoding="utf-8") != text
    ]


def main(argv: list[str] | None = None) -> int:
    """Regenerate the blocks, or with ``--check`` report stale ones; return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="write nothing, fail if stale")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.check:
            old = stale(root)
            if old:
                print("generated blocks are stale in: " + ", ".join(old), file=sys.stderr)
                print("run: uv run python scripts/gen_docs_tables.py", file=sys.stderr)
                return 1
            print("generated blocks: up to date")
            return 0
        changed = []
        for path, text in render(root).items():
            if path.read_text(encoding="utf-8") != text:
                path.write_text(text, encoding="utf-8")
                changed.append(path.relative_to(root).as_posix())
    except BlockError as err:
        print(f"gen_docs_tables: {err}", file=sys.stderr)
        return 1
    print("generated blocks: " + (", ".join(changed) + " updated" if changed else "no change"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
