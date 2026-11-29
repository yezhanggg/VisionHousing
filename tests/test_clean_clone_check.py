"""Clean-clone check: only publishable regular files are copied.

Also: `make context` runs from a clean checkout (no `.env`, no key) and the documents say
plainly what the key is for.
"""

import shutil
import subprocess
from pathlib import Path

import clean_clone_check as ccc


def test_copy_skips_symlinks_and_missing(tmp_path):
    src = tmp_path / "src"
    (src / "pkg").mkdir(parents=True)
    (src / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (src / "secret.txt").write_text("hidden\n", encoding="utf-8")
    (src / "link").symlink_to(src / "secret.txt")
    dest = tmp_path / "dest"
    copied = ccc.copy_files(src, ["pkg/a.py", "link", "gone.txt"], dest)
    assert copied == ["pkg/a.py"]
    assert (dest / "pkg" / "a.py").read_text(encoding="utf-8") == "x = 1\n"
    assert not (dest / "link").exists()
    assert not (dest / "secret.txt").exists()


def test_publishable_files_excludes_ignored():
    files = ccc.publishable_files(ccc.ROOT)
    assert "pyproject.toml" in files
    assert not any(f.startswith(("nopush/", ".venv/", ".claude/")) for f in files)
    assert ".env" not in files and "CLAUDE.local.md" not in files


def test_clean_env_drops_active_venv(monkeypatch):
    monkeypatch.setenv("VIRTUAL_ENV", "/somewhere")
    assert "VIRTUAL_ENV" not in ccc.clean_env()


ROOT = Path(__file__).resolve().parents[1]


def _make_n_context(folder: Path) -> subprocess.CompletedProcess:
    shutil.copy(ROOT / "Makefile", folder / "Makefile")
    make = shutil.which("make")
    assert make, "make is needed for this check"
    return subprocess.run(  # noqa: S603 - a fixed command on a copy of the Makefile
        [make, "-n", "context", "STATE=VT", "UV=uv"],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
    )


def test_make_context_needs_no_env_file(tmp_path):
    done = _make_n_context(tmp_path)
    assert done.returncode == 0, done.stderr
    assert "--env-file" not in done.stdout
    lines = [ln.strip() for ln in done.stdout.splitlines() if ln.strip()]
    acs = [i for i, ln in enumerate(lines) if "indicators.acs fetch" in ln]
    keyless = [i for i, ln in enumerate(lines) if "migration fetch" in ln or "hmda fetch" in ln]
    assert acs and keyless and max(keyless) < min(acs)  # the keyless fetches run first
    # The two survey lines may fail (no key) without stopping the build.
    recipe = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert all(ln.startswith("\t-") for ln in recipe.splitlines() if "indicators.acs fetch" in ln)


def test_make_context_loads_the_env_file_when_there_is_one(tmp_path):
    (tmp_path / ".env").write_text("", encoding="utf-8")
    done = _make_n_context(tmp_path)
    assert done.returncode == 0, done.stderr
    assert done.stdout.count("--env-file .env") == 2


def test_acs_fetch_without_a_key_says_so_and_returns_non_zero(monkeypatch, capsys, tmp_path):
    from visionhousing.context.indicators import acs
    from visionhousing.data.http import KEY_ENV

    monkeypatch.delenv(KEY_ENV, raising=False)
    code = acs.main(["fetch", "--state", "VT", "--out", str(tmp_path)])
    assert code != 0
    err = capsys.readouterr().err
    assert KEY_ENV in err and "Traceback" not in err
    assert not any(tmp_path.iterdir())  # nothing fetched or written


def test_readme_and_env_example_say_the_key_is_for_make_context_only():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "No key is required" not in readme
    paragraphs = [" ".join(p.split()) for p in readme.split("\n\n")]
    assert any(
        "make context" in p and "CENSUS_API_KEY" in p and "needs" in p and "make data" in p
        for p in paragraphs
    )
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "every data source works without a key" not in example
    assert "make context" in example
