"""The Ask ``search_docs`` tool: which files it reads, what it removes, how it ranks, how fast."""

from __future__ import annotations

import dataclasses
import os
import re
import statistics
import time
from pathlib import Path

import pytest

from visionhousing.ask import docs_search as ds
from visionhousing.ask.settings import load_settings
from visionhousing.ask.tools import search_docs as tool
from visionhousing.ask.tools.envelope import check_envelope, size
from visionhousing.ask.tools.registry import ToolContext, load_registry

# Private-looking strings are put together at run time, so this file itself holds none.
HOME = "/" + "Users" + "/someone/private/notes.md"
DRIVE = "/" + "Volumes" + "/drive/raw/x.csv"
TILDE = "~" + "/Documents/plan.md"
MAIL = "someone" + "@" + "example.org"
KEY = "sk-" + "ant-" + "A1b2C3d4" * 5
RANDOM = "".join(["aB3dE5fG7h", "J9kL1mN3pQ", "5rS7tU9vW1", "xY"])
HIDDEN_WORD = "zebracanary"

GLOSSARY = """# Glossary

Plain definitions of the words on the screens.

| Term | Meaning |
|---|---|
| **Likely range** | The span from P10 to P90 of the added homes. The tool reports ranges. |
| **Thin data** | The tag on a state whose range was not checked in the hold-out study. |
| **Permits** | Building permits counted by the national survey. |
| **Draw** | One sampled set of inputs. |
"""

MISSING_MIDDLE = """# Method: missing middle

## The question

How many more homes in buildings of 2 to 6 units, on lots zoned for one house.

## Why the added homes are few

The missing middle result is small because few lots are large enough, and a small apartment
building is worth more than the house on the lot on only a small share of them.

## Parameters

`missing_middle.min_lot_sqft` sets the smallest lot.
"""

MODULE = f"""# Module: notes

## Where files live

The raw files were saved at {HOME} and {DRIVE}, see {TILDE}.
Questions to {MAIL}. The service key {KEY} was rotated; token {RANDOM}.
Links stay: https://www.census.gov/construction/bps/ and the data/raw folder.

## Fees

The fee reduction cuts every fee category by half.
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture()
def corpus(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    write(root / ".gitignore", "nopush/\n.env\n.env.*\ndata/*\n* 2\n* 2.*\n")
    write(root / "README.md", "# VisionHousing\n\nAn open tool for housing reforms.\n")
    write(root / "DISCLOSURES.md", "# Disclosures\n\n## Data\n\nPublic data only.\n")
    write(root / "DATA_PROVENANCE.md", "# Data provenance\n\nEvery source by script.\n")
    write(root / "docs" / "glossary.md", GLOSSARY)
    write(root / "docs" / "methods" / "missing_middle.md", MISSING_MIDDLE)
    write(root / "docs" / "modules" / "notes.md", MODULE)
    # Never read: private, hidden, ignored, environment, not Markdown, linked outside.
    for rel in (
        "nopush/plan.md",
        "docs/nopush/x.md",
        "docs/.hidden/x.md",
        "docs/secrets/x.md",
        "docs/glossary 2.md",
        "docs/notes.txt",
        "CONTRIBUTING.md",
        "data/README.md",
    ):
        write(root / rel, f"# Private\n\n{HIDDEN_WORD} likely range thin data\n")
    write(root / ".env", f"{HIDDEN_WORD}=1\n")
    outside = tmp_path / "outside.md"
    write(outside, f"# Outside\n\n{HIDDEN_WORD}\n")
    os.symlink(outside, root / "docs" / "linked.md")
    # Links inside docs/ that lead into private or ignored places of the same repository.
    os.symlink(Path("..") / "nopush" / "plan.md", root / "docs" / "link.md")
    os.symlink(Path("..") / "data" / "README.md", root / "docs" / "data_link.md")
    write(root / "notes" / ".hidden.md", f"# Hidden\n\n{HIDDEN_WORD}\n")
    os.symlink(Path("..") / "notes" / ".hidden.md", root / "docs" / "hidden_link.md")
    return root


@pytest.fixture()
def settings() -> ds.SearchSettings:
    return dataclasses.replace(ds.load_search_settings(), recheck_seconds=0)


def test_reads_only_the_public_list(corpus: Path, settings: ds.SearchSettings) -> None:
    assert ds.corpus_files(corpus, settings.include) == [
        "DATA_PROVENANCE.md",
        "DISCLOSURES.md",
        "README.md",
        "docs/glossary.md",
        "docs/methods/missing_middle.md",
        "docs/modules/notes.md",
    ]
    index = ds.DocsIndex.build(corpus, settings)
    assert index.search(HIDDEN_WORD) == []
    assert all(HIDDEN_WORD not in p.text for p in index.passages)


@pytest.mark.parametrize(
    ("question", "source_id", "heading"),
    [
        ("what is a likely range", "docs/glossary.md#glossary", "Glossary > Likely range"),
        (
            "why is missing middle small",
            "docs/methods/missing_middle.md#why-the-added-homes-are-few",
            "Method: missing middle > Why the added homes are few",
        ),
        ("what does thin data mean", "docs/glossary.md#glossary", "Glossary > Thin data"),
    ],
)
def test_known_questions_rank_first(corpus, settings, question, source_id, heading) -> None:
    hits = ds.DocsIndex.build(corpus, settings).search(question)
    assert hits, question
    assert (hits[0].passage.source_id, hits[0].passage.heading) == (source_id, heading)
    assert [h.rank for h in hits] == list(range(1, len(hits) + 1))


def test_reader_pages_come_before_module_notes(tmp_path, settings) -> None:
    """The same words in the user guide and in other pages: the guide comes first."""
    text = "## Share link\n\nThe share link reopens this exact view with its reforms.\n"
    write(tmp_path / "docs" / "AAA.md", f"# A page\n\n{text}")
    write(tmp_path / "docs" / "USER_GUIDE.md", f"# User guide\n\n{text}")
    write(tmp_path / "docs" / "modules" / "web.md", f"# Module: web\n\n{text}")
    flat = dataclasses.replace(settings, weights=())
    hits = ds.DocsIndex.build(tmp_path, flat).search("share link")
    assert hits[0].passage.path == "docs/AAA.md"  # no weights: equal scores, path order
    hits = ds.DocsIndex.build(tmp_path, settings).search("share link")
    assert hits[0].passage.path == "docs/USER_GUIDE.md"
    assert hits[0].score > hits[1].score
    assert ds.weight_of("docs/USER_GUIDE.md", settings.weights) > 1
    assert ds.weight_of("docs/methods/fees.md", settings.weights) > 1
    assert ds.weight_of("docs/modules/web.md", settings.weights) == 1.0


def test_a_weight_out_of_range_is_refused(tmp_path) -> None:
    raw = (ds.SETTINGS_DIR / ds.SETTINGS_FILE).read_text(encoding="utf-8")
    write(
        tmp_path / ds.SETTINGS_FILE, raw.replace("docs/USER_GUIDE.md: 1.5", "docs/USER_GUIDE.md: 0")
    )
    with pytest.raises(ValueError, match="weight"):
        ds.load_search_settings(tmp_path)


def test_term_table_rows_are_their_own_passages(corpus, settings) -> None:
    rows = [p for p in ds.DocsIndex.build(corpus, settings).passages if "Glossary >" in p.heading]
    assert [p.heading.split(" > ")[1] for p in rows] == [
        "Likely range",
        "Thin data",
        "Permits",
        "Draw",
    ]
    assert all(p.text.startswith("| Term | Meaning |\n|---|---|\n| **") for p in rows)


def test_private_text_is_removed(corpus, settings) -> None:
    text = "\n".join(p.text for p in ds.DocsIndex.build(corpus, settings).passages)
    for private in (HOME, DRIVE, TILDE, MAIL, KEY, RANDOM, "/Users/", "/Volumes/", "@example"):
        assert private not in text
    assert "[local path removed]" in text and "[e-mail removed]" in text
    assert "[key removed]" in text and "[token removed]" in text
    assert "https://www.census.gov/construction/bps/" in text  # public links stay
    assert "data/raw folder" in text


def test_scrub_keeps_ordinary_words_and_hashes() -> None:
    plain = (
        "acs/2024/ACS20245YR_Table_Shells.txt, run TL/abc/f424cbb7bf94.0bbb948b3f5a, "
        "sha 313c6e85" + "0" * 56 + ", `@pytest.mark.realdata`, see https://example.org/home/x"
    )
    assert ds.scrub(plain) == plain
    assert ds.scrub("password = hunter2hunter2") == "password = [removed]"


def test_links_are_judged_by_where_they_lead(corpus, settings) -> None:
    """A link in docs/ that leads into nopush/, an ignored folder or a hidden file is not read."""
    files = ds.corpus_files(corpus, settings.include)
    for rel in ("docs/link.md", "docs/data_link.md", "docs/hidden_link.md", "docs/linked.md"):
        assert rel not in files
    index = ds.DocsIndex.build(corpus, settings)
    assert all(HIDDEN_WORD not in p.text for p in index.passages)


@pytest.mark.parametrize(
    ("raw", "gone"),
    [
        ("see file://" + HOME + " now", "/Users/"),
        ("PATH=/usr/bin:" + "/" + "Users/x/bin and more", "/Users/"),
        ("the folder ~someone/notes/plan.md here", "~someone"),
        ("Authorization: Bearer abc123XYZ", "abc123XYZ"),
        ("authorization: bearer short1", "short1"),
        ("ANTHROPIC_API_KEY=value", "value"),
        ("export MY_SERVICE_TOKEN=abc", "abc"),
        ("saved under " + "/" + "Volumes/drive/My Folder/raw x.csv today", "Folder/raw"),
    ],
)
def test_scrub_second_line_cases(raw: str, gone: str) -> None:
    """Cleaning catches file links, paths after a colon, ~name, short Bearer tokens, env keys."""
    out = ds.scrub(raw)
    assert gone not in out, out
    assert "removed]" in out


def test_anchors_match_page_links() -> None:
    assert ds.anchor_for("3.4 A state with thin data: Vermont next to Pennsylvania") == (
        "34-a-state-with-thin-data-vermont-next-to-pennsylvania"
    )
    assert ds.anchor_for("Step 1 · Eligible lots `E`") == "step-1--eligible-lots-e"
    assert ds.anchor_for("**Bold** and [a link](x.md)") == "bold-and-a-link"
    passages = ds.split_passages("p.md", "# A\n\nx\n\n## Same\n\ny\n\n## Same\n\nz\n", 1600)
    assert [p.anchor for p in passages] == ["a", "same", "same-1"]


def test_headings_inside_code_are_not_headings() -> None:
    text = "# Page\n\nIntro.\n\n```\n# not a heading\n```\n\nMore.\n"
    passages = ds.split_passages("p.md", text, 1600)
    assert len(passages) == 1 and "# not a heading" in passages[0].text


def test_long_sections_are_cut_to_size() -> None:
    para = "word " * 150
    table = "| A | B |\n|---|---|\n" + "\n".join(f"| row {i} | {'cell ' * 20} |" for i in range(60))
    text = f"# Long\n\n{para}\n\n{para}\n\n{para}\n\n{table}\n\n{'x' * 4000}\n"
    passages = ds.split_passages("p.md", text, 600)
    assert len(passages) > 8
    assert all(len(p.text) <= 600 for p in passages)
    table_parts = [p for p in passages if "| row" in p.text]
    assert len(table_parts) > 1 and all(
        p.text.startswith("| A | B |\n|---|---|") for p in table_parts
    )


def test_tokens_are_plain() -> None:
    words = ds.tokenize(
        "What does Thin-Data mean? Ranges, homes, 2027-2031.", frozenset({"what", "does", "mean"})
    )
    assert words == ["thin", "data", "range", "home", "2027", "2031"]
    assert ds.pairs(["likely", "range", "p10"]) == ["likely range", "range p10"]


def test_order_is_deterministic(corpus, settings) -> None:
    first = ds.DocsIndex.build(corpus, settings)
    second = ds.DocsIndex.build(corpus, settings)
    assert first.passages == second.passages
    for q in ("range", "missing middle", "fee", "the data"):
        a = [(h.passage.source_id, h.passage.order, h.score) for h in first.search(q, 5)]
        b = [(h.passage.source_id, h.passage.order, h.score) for h in second.search(q, 5)]
        assert a == b
    # Equal scores fall back to the file path, then the place in the file.
    write(corpus / "docs" / "a.md", "# Twin\n\nquokka\n")
    write(corpus / "docs" / "b.md", "# Twin\n\nquokka\n")
    hits = ds.DocsIndex.build(corpus, settings).search("quokka", 5)
    assert [h.passage.path for h in hits] == ["docs/a.md", "docs/b.md"]
    assert hits[0].score == hits[1].score


def test_nothing_scores(corpus, settings) -> None:
    index = ds.DocsIndex.build(corpus, settings)
    assert index.search("pizza recipe") == []
    assert index.search("the of and what") == []
    assert index.search("") == []
    # Half the question's words must be in a passage: one known word of four is not enough.
    assert index.search("quantum pizza recipe permits") == []


def test_rebuilt_when_a_document_changes(corpus, settings) -> None:
    first = ds.get_index(corpus, settings)
    assert ds.get_index(corpus, settings) is first
    path = corpus / "docs" / "methods" / "missing_middle.md"
    path.write_text(MISSING_MIDDLE + "\n## Wombats\n\nwombat wombat\n", encoding="utf-8")
    os.utime(path, ns=(time.time_ns() + 10**9, time.time_ns() + 10**9))
    second = ds.get_index(corpus, settings)
    assert second is not first
    assert second.search("wombat")[0].passage.heading.endswith("Wombats")


# --------------------------------------------------------------------------- the tool


@pytest.fixture()
def tc() -> ToolContext:
    def no_call(*_args):
        raise AssertionError("search_docs must not call the app")

    return ToolContext(
        call=no_call, api="/api/v1", context={"state": "TL"}, settings=load_settings()
    )


@pytest.fixture()
def fixture_root(corpus: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(ds, "ROOT", corpus)
    return corpus


def test_tool_result(fixture_root, tc) -> None:
    result = tool.search_docs({"query": "what does thin data mean", "k": 2}, tc)
    assert check_envelope(result) == []
    assert result["status"] == "ok"
    assert 1 <= len(result["facts"]) <= 2
    first = result["facts"][0]
    assert first["label"] == "Passage 1: docs/glossary.md, Glossary > Thin data"
    assert "**Thin data**" in first["value"]
    assert first["p50"] is None and first["record_id"] is None
    assert result["sources"][0] == {
        "id": "docs/glossary.md#glossary",
        "title": "Glossary > Thin data",
        "url": None,
        "date": None,
    }
    assert any(h.startswith("Quote, do not extend") for h in result["how_to_answer"])
    assert result["say_exactly"] is None


@pytest.mark.parametrize("args", [{"query": "pizza recipe"}, {"query": "   "}, {}, {"query": 7}])
def test_tool_not_found(fixture_root, tc, args) -> None:
    result = tool.search_docs(args, tc)
    assert check_envelope(result) == []
    assert result["status"] == "not_found"
    assert result["say_exactly"] == "Not found in the project documents."
    assert result["facts"] == [] and result["sources"] == []


@pytest.mark.parametrize(("k", "most"), [(1, 1), ("2", 2), (99, 5), (0, 1), ("x", 3), (True, 3)])
def test_tool_k_is_capped(fixture_root, tc, k, most) -> None:
    write(
        fixture_root / "docs" / "many.md",
        "".join(f"## Part {i}\n\nquokka {i}\n\n" for i in range(9)),
    )
    result = tool.search_docs({"query": "quokka", "k": k}, tc)
    assert len(result["facts"]) == most


def test_tool_fits_the_size_limit(fixture_root, tc) -> None:
    long = "".join(f"## Part {i}\n\n{'quokka words ' * 120}\n\n" for i in range(6))
    write(fixture_root / "docs" / "long.md", long)
    small = dataclasses.replace(tc, settings=tc.settings.with_changes(max_result_chars=3500))
    result = tool.search_docs({"query": "quokka", "k": 5}, small)
    assert size(result) <= 3500
    assert len(result["facts"]) == len(result["sources"]) >= 1  # dropped text and citation together


def test_registered_through_the_tool_words(fixture_root, tc) -> None:
    registry = load_registry()
    assert "search_docs" in registry.names()
    schema = registry.tools["search_docs"].input_schema
    assert schema["required"] == ["query"] and "state" not in schema["properties"]
    used, result = registry.run("search_docs", {"query": "likely range"}, tc)
    assert used == {"query": "likely range"}
    assert result["facts"][0]["label"].endswith("Glossary > Likely range")


# --------------------------------------------------------------------------- the real documents

REAL_QUESTIONS = {
    "what is a likely range": ("docs/glossary.md", "Likely range"),
    "why is missing middle small": (None, "missing middle"),
    "what does thin data mean": (None, "thin data"),
}


@pytest.fixture(scope="module")
def real_index() -> tuple[ds.DocsIndex, float]:
    start = time.perf_counter()
    index = ds.DocsIndex.build(ds.ROOT, ds.load_search_settings())
    return index, time.perf_counter() - start


def test_real_documents_build_fast_and_answer(real_index) -> None:
    index, seconds = real_index
    assert len(index.passages) > 200
    assert seconds < 2.0, f"index took {seconds:.2f} s"
    files = {p.path for p in index.passages}
    assert {"README.md", "DISCLOSURES.md", "DATA_PROVENANCE.md", "docs/glossary.md"} <= files
    assert any(f.startswith("docs/methods/") for f in files)
    assert all(
        f in {"README.md", "DISCLOSURES.md", "DATA_PROVENANCE.md"} or f.startswith("docs/")
        for f in files
    )
    for question, (path, words) in REAL_QUESTIONS.items():
        hits = index.search(question)
        assert hits, question
        top = hits[0].passage
        assert words.lower() in f"{top.heading}\n{top.text}".lower(), (question, top.source_id)
        if path:
            assert top.path == path, (question, top.source_id)


# How to use the tool: each question finds the user guide among its first three passages.
HOW_TO = (
    "how do I share a link",
    "pick a state",
    "turn on a reform switch",
    "open a county in the results",
    "compare reforms",
    "story slides",
    "export a table",
)


def test_real_documents_cover_the_tool(real_index) -> None:
    """Every reader page the assistant must answer from is in the corpus; how-to finds the guide."""
    index, _ = real_index
    files = {p.path for p in index.passages}
    reader = {
        "README.md",
        "DISCLOSURES.md",
        "DATA_PROVENANCE.md",
        "docs/USER_GUIDE.md",
        "docs/MODEL_AND_ASSUMPTIONS.md",
        "docs/POLICY_SCENARIO_COMPARISON.md",
        "docs/glossary.md",
    }
    assert reader <= files
    methods = {f"docs/methods/{p.name}" for p in (ds.ROOT / "docs" / "methods").glob("*.md")}
    assert methods and methods <= files
    for question in HOW_TO:
        top = [h.passage.path for h in index.search(question, 3)]
        assert "docs/USER_GUIDE.md" in top, (question, top)
    top = [h.passage.path for h in index.search("run it on my own computer", 3)]
    assert "README.md" in top, top


def test_real_queries_are_fast(real_index) -> None:
    index, _ = real_index
    times = []
    for _ in range(5):
        for question in (*REAL_QUESTIONS, "how are development fees cut", "pizza recipe"):
            start = time.perf_counter()
            index.search(question, 5)
            times.append(time.perf_counter() - start)
    assert statistics.median(times) < 0.05 and max(times) < 0.25


_URL = re.compile(r"https?://\S+")
_PRIVATE = re.compile(
    r"/Users/|/home/|/Volumes/|(?<![\w/])~/|\b[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b"
    r"|\bsk-[\w-]{16,}|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bgh[pousr]_\w{20,}|PRIVATE KEY"
)


def test_no_private_text_in_any_real_passage(real_index) -> None:
    index, _ = real_index
    found = [
        p.source_id
        for p in index.passages
        if _PRIVATE.search(_URL.sub(" ", f"{p.heading}\n{p.text}"))
    ]
    assert found == []
    assert all("nopush" not in p.path and ".env" not in p.path for p in index.passages)
