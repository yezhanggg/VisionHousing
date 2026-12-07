"""CI shards (tests/ci_shard.py): every test runs in exactly one shard, and CI uses them."""

from pathlib import Path

import pytest
import yaml

from tests import ci_shard

ROOT = Path(__file__).resolve().parent.parent


def ids(files: dict[str, int]) -> list[str]:
    return [f"{path}::test_{n}" for path, count in files.items() for n in range(count)]


SAMPLE = ids(
    {
        "tests/test_a.py": 30,
        "tests/test_b.py": 3,
        "tests/test_c.py": 400,
        "tests/e2e/test_shell.py": 64,
        "tests/e2e/test_small.py": 2,
        "tests/e2e/test_mid.py": 9,
    }
)


@pytest.mark.parametrize("total", [1, 2, 3, 6, 8])
def test_shards_cover_every_test_exactly_once(total):
    shards = ci_shard.plan(SAMPLE, total, {"tests/test_b.py": 400.0})
    assert len(shards) == total
    flat = [nodeid for shard in shards for nodeid in shard]
    assert sorted(flat) == sorted(SAMPLE)
    assert len(flat) == len(set(flat))
    for shard in shards:  # each shard keeps collection order
        assert shard == sorted(shard, key=SAMPLE.index)


def test_plan_is_the_same_on_every_runner():
    durations = {"tests/test_a.py": 12.5}
    assert ci_shard.plan(SAMPLE, 4, durations) == ci_shard.plan(list(SAMPLE), 4, dict(durations))


def test_a_long_file_is_cut_into_runs_of_consecutive_tests():
    shards = ci_shard.plan(SAMPLE, 8, {})
    shell = [s for s in shards if any(n.startswith("tests/e2e/test_shell.py") for n in s)]
    assert len(shell) >= 2
    for shard in shell:
        numbers = [int(n.rsplit("_", 1)[1]) for n in shard if "test_shell" in n]
        assert numbers == list(range(numbers[0], numbers[0] + len(numbers)))


def test_shards_are_balanced():
    seconds = ci_shard.expected_seconds(SAMPLE, 4, {})
    assert max(seconds) <= 1.5 * (sum(seconds) / 4)


@pytest.mark.parametrize("bad", ["", "3", "0/4", "5/4", "a/b", "1/0"])
def test_a_bad_shard_value_is_an_error(bad):
    with pytest.raises(ValueError):
        ci_shard.parse(bad)


def test_measured_timings_name_real_test_files():
    for path, seconds in ci_shard.load_durations().items():
        assert (ROOT / path).is_file(), path
        assert seconds >= 0


def test_ci_runs_the_unit_and_browser_halves_in_shards():
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    for name, command in [("tests", "make test-unit"), ("e2e", "make test-browser")]:
        job = ci["jobs"][name]
        shards = job["strategy"]["matrix"]["shard"]
        assert shards == list(range(1, len(shards) + 1)) and len(shards) >= 2
        assert job["strategy"]["fail-fast"] is False
        step = next(s for s in job["steps"] if command in s.get("run", ""))
        assert step["env"][ci_shard.ENV] == "${{ matrix.shard }}/" + str(len(shards))
