"""CI configuration: the workflows and Dependabot cover every required check."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def load(name):
    return yaml.safe_load((ROOT / ".github" / name).read_text(encoding="utf-8"))


def triggers(workflow):
    # PyYAML reads the bare key `on` as the boolean True
    return workflow.get("on", workflow.get(True))


def run_lines(job):
    return [step.get("run", "") for step in job["steps"]]


def all_runs(workflow):
    return "\n".join(r for job in workflow["jobs"].values() for r in run_lines(job))


@pytest.fixture(scope="module")
def ci():
    return load("workflows/ci.yml")


def test_ci_runs_on_push_and_pull_request(ci):
    on = triggers(ci)
    assert "push" in on and "pull_request" in on
    assert ci["permissions"] == {"contents": "read"}


@pytest.mark.parametrize(
    "command",
    [
        "uv sync --locked",
        "make lint",
        "make licence",
        "make secrets",
        "make docs",
        "make sbom-check",
        "make test-unit",
        "make test-browser",
        "npm ci",
        "npm audit --audit-level=high",
        "npm run build",
        "npm run build:static",
        "playwright install --with-deps chromium",
    ],
)
def test_ci_has_required_step(ci, command):
    assert command in all_runs(ci)


def test_unit_and_browser_targets_cover_make_test():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert 'pytest -m "not realdata" --ignore=tests/e2e' in makefile
    assert 'pytest -m "not realdata" tests/e2e' in makefile
    # `make test` runs both halves, the unit tests first, so the core logic reports early.
    recipe = makefile.split("\ntest:  ## ", 1)[1].split("\n\n", 1)[0]
    unit = recipe.index('pytest -m "not realdata" --ignore=tests/e2e')
    assert unit < recipe.index('pytest -m "not realdata" tests/e2e')


def test_verify_runs_docs_and_sbom_checks():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    verify = next(line for line in makefile.splitlines() if line.startswith("verify:"))
    prereqs = verify.split("##")[0].split(":", 1)[1].split()
    assert {"lint", "test", "licence", "secrets", "docs", "sbom-check"} <= set(prereqs)
    assert "gen_docs_tables.py --check" in makefile and "sbom.py --check" in makefile


def test_tests_job_needs_no_optional_extras(ci):
    runs = "\n".join(run_lines(ci["jobs"]["tests"]))
    assert "uv sync --locked" in runs and "--all-extras" not in runs and "--extra" not in runs


def test_browser_job_installs_its_browser_before_testing(ci):
    runs = run_lines(ci["jobs"]["e2e"])
    install = next(i for i, r in enumerate(runs) if "playwright install" in r)
    npm = next(i for i, r in enumerate(runs) if r.strip() == "npm ci")
    test = next(i for i, r in enumerate(runs) if "make test-browser" in r)
    assert install < test and npm < test


def test_actions_are_pinned():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        for job in workflow["jobs"].values():
            for step in job["steps"]:
                if "uses" in step:
                    ref = step["uses"].split("@", 1)
                    assert len(ref) == 2 and ref[1] not in {"main", "master", "latest"}, path


def test_no_workflow_reads_secrets():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        assert "secrets." not in path.read_text(encoding="utf-8"), path


def test_codeql_covers_python_and_javascript():
    codeql = load("workflows/codeql.yml")
    languages = codeql["jobs"]["analyze"]["strategy"]["matrix"]["language"]
    assert "python" in languages and "javascript-typescript" in languages
    assert "pull_request" in triggers(codeql) and "schedule" in triggers(codeql)


def test_dependabot_covers_every_ecosystem():
    config = load("dependabot.yml")
    seen = {(u["package-ecosystem"], u["directory"]) for u in config["updates"]}
    assert ("uv", "/") in seen or ("pip", "/") in seen
    assert ("npm", "/web") in seen
    assert ("github-actions", "/") in seen


# ---------------------------------------------------------------- perf_budget (machine timing)

PERF_MARK = "perf_budget"
CI_BROWSER_MARK = 'BROWSER_MARK="not realdata and not perf_budget"'
# Words in a browser check that measure the machine: CPU throttling, long tasks, layout shift.
PERF_WORDS = ("setCPUThrottlingRate", "__long", "long tasks", "layout shift")


def test_perf_budget_marker_is_registered():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'"{PERF_MARK}: ' in pyproject
    assert "--strict-markers" in pyproject


def test_ci_browser_shards_leave_out_only_perf_budget(ci):
    runs = [r for r in run_lines(ci["jobs"]["e2e"]) if "make test-browser" in r]
    assert runs and all(CI_BROWSER_MARK in r for r in runs), runs
    # The unit job keeps the plain selection; no other job deselects anything.
    assert all("BROWSER_MARK" not in r for r in run_lines(ci["jobs"]["tests"]))
    assert PERF_MARK not in "\n".join(run_lines(ci["jobs"]["tests"]))


def test_local_targets_still_run_perf_budget():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "BROWSER_MARK ?= not realdata\n" in makefile
    browser = makefile.split("\ntest-browser:  ## ", 1)[1].split("\n\n", 1)[0]
    assert 'pytest -m "$(BROWSER_MARK)" tests/e2e' in browser
    recipe = makefile.split("\ntest:  ## ", 1)[1].split("\n\n", 1)[0]
    assert PERF_MARK not in recipe and "BROWSER_MARK" not in recipe


def test_every_machine_timing_check_is_marked_perf_budget():
    """A browser check that throttles the CPU or limits long tasks or layout shift is marked."""
    import ast

    unmarked, marked = [], 0
    for path in sorted((ROOT / "tests" / "e2e").glob("test_*.py")):
        src = path.read_text(encoding="utf-8")
        for node in ast.parse(src).body:
            if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
                continue
            marks = {ast.unparse(d) for d in node.decorator_list}
            if f"pytest.mark.{PERF_MARK}" in marks:
                marked += 1
                continue
            body = ast.get_source_segment(src, node) or ""
            if any(word in body for word in PERF_WORDS):
                unmarked.append(f"{path.name}::{node.name}")
    assert unmarked == [], unmarked
    assert marked >= 17, marked
