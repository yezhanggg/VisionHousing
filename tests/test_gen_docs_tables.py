"""Document table generator: blocks rebuilt in place, deterministic, and --check catches drift."""

import shutil
from pathlib import Path

import pytest

import gen_docs_tables as g

ROOT = Path(__file__).resolve().parent.parent

INPUTS = [
    "README.md",
    "DATA_PROVENANCE.md",
    "DISCLOSURES.md",
    "docs/MODEL_AND_ASSUMPTIONS.md",
    "docs/POLICY_SCENARIO_COMPARISON.md",
    "docs/TECHNICAL_APPENDIX.md",
    "docs/modules/baseline.md",
    "docs/methods/fees.md",
    "docs/methods/adu.md",
    "docs/modules/zone_rules.md",
    "docs/restatement_2026-12.md",
    "assumptions/restatement_causes.yaml",
    "src/visionhousing/data/sources.yaml",
    "assumptions/parameters.yaml",
    "assumptions/variants.yaml",
    "assumptions/alternatives.yaml",
    "assumptions/fee_schedules.yaml",
    "assumptions/law/municipal_rules.yaml",
    "assumptions/law/local_readings.yaml",
    "assumptions/calibration",
    "uv.lock",
    "web/package.json",
    "web/package-lock.json",
    "web/public/data/PA/runs",
    "web/public/data/PA/alternatives.json",
    "web/public/data/PA/pool.json",
    "web/public/data/PA/report-card.json",
    "web/public/data/PA/validation.json",
    "web/public/data/VT/runs",
    "web/public/data/VT/pool.json",
    "web/public/data/VT/report-card.json",
    "docs/methods/county_model.md",
    "docs/modules/context_county_model.md",
    "docs/USER_GUIDE.md",
    "web/public/data/US/county_model.json",
    "assumptions/context/county_model.yaml",
    "assumptions/context/county_model_results.yaml",
]
# Written once by the restatement run; before it, the block says the table is to come.
WHEN_PRESENT = ["docs/restatement_2026-12.json"]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A copy of the documents and the records they are built from."""
    for rel in INPUTS + [r for r in WHEN_PRESENT if (ROOT / r).exists()]:
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    return tmp_path


def test_replace_block_changes_only_the_block():
    text = "before\n<!-- generated: x -->\nold\n<!-- /generated: x -->\nafter\n"
    new = g.replace_block(text, "x", "new body\n")
    assert new == "before\n<!-- generated: x -->\nnew body\n<!-- /generated: x -->\nafter\n"
    assert g.replace_block(new, "x", "new body") == new


def test_replace_block_needs_both_markers_once():
    with pytest.raises(g.BlockError):
        g.replace_block("<!-- generated: x -->\nno end marker\n", "x", "body")
    twice = "<!-- generated: x -->\n<!-- /generated: x -->\n" * 2
    with pytest.raises(g.BlockError):
        g.replace_block(twice, "x", "body")


def test_cells_are_one_line_with_pipes_escaped():
    assert g.cell("a |b\n  c") == "a \\|b c"
    assert g.cell("") == "-"
    assert g.number(13002700.0) == "13,002,700"
    assert g.number(0.066) == "0.066"


def test_check_passes_after_generation(repo):
    assert g.main(["--root", str(repo)]) == 0
    assert g.main(["--root", str(repo), "--check"]) == 0
    for rel, builders in g.DOCUMENTS.items():
        text = (repo / rel).read_text(encoding="utf-8")
        for name in builders:
            found = g.block_pattern(name).search(text)
            if found is None:  # the marker named in running text, not a block
                continue
            body = found.group(0)
            assert body.count("\n") >= 2, (rel, name)  # every block has content


def test_check_fails_on_a_stale_block(repo, capsys):
    g.main(["--root", str(repo)])
    path = repo / "DISCLOSURES.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(g.replace_block(text, "dependency_table", "hand-typed"), encoding="utf-8")
    assert g.main(["--root", str(repo), "--check"]) == 1
    assert "DISCLOSURES.md" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8").count("hand-typed") == 1  # --check writes nothing


def test_check_fails_when_a_record_changes(repo):
    g.main(["--root", str(repo)])
    ledger = repo / "assumptions" / "parameters.yaml"
    text = ledger.read_text(encoding="utf-8")
    ledger.write_text(text.replace('    label: "', '    label: "Changed ', 1), "utf-8")
    # The full tables (appendix) and the ledger fingerprint (overview) both follow the ledger.
    assert g.stale(repo) == ["docs/MODEL_AND_ASSUMPTIONS.md", "docs/TECHNICAL_APPENDIX.md"]


def test_key_assumptions_are_all_in_the_ledger(repo):
    """The Overview's key-assumption table names only real ledger entries, in its fixed order."""
    text = g.key_assumptions(repo)
    assert "Not in the ledger" not in text
    positions = [text.index(f"`{pid}`") for pid in g.KEY_ASSUMPTIONS]
    assert positions == sorted(positions)
    assert "`adu.unit_size_sqft`" in text  # the ADU size range the Overview's wording refers to


def test_generation_is_deterministic_and_idempotent(repo):
    first = g.render(repo)
    assert g.render(repo) == first
    g.main(["--root", str(repo)])
    after = {p: p.read_text(encoding="utf-8") for p in first}
    assert after == first
    g.main(["--root", str(repo)])
    assert {p: p.read_text(encoding="utf-8") for p in first} == after


def test_text_outside_the_blocks_is_kept(repo):
    before = (repo / "DATA_PROVENANCE.md").read_text(encoding="utf-8")
    g.main(["--root", str(repo)])
    after = (repo / "DATA_PROVENANCE.md").read_text(encoding="utf-8")
    outside = g.block_pattern("provenance_table").sub("", before)
    outside = g.block_pattern("calibration_provenance").sub("", outside)
    rebuilt = g.block_pattern("provenance_table").sub("", after)
    rebuilt = g.block_pattern("calibration_provenance").sub("", rebuilt)
    assert outside == rebuilt


def test_tables_cover_every_record(repo):
    from visionhousing.data.registry import load_registry
    from visionhousing.ledger.loader import load_ledger

    sources = load_registry(g.registry_path(repo))
    provenance = g.provenance_table(repo)
    assert all(f"(`{sid}`)" in provenance for sid in sources)
    assert "not yet fetched" not in provenance  # never depends on a local manifest
    ledger = load_ledger(repo / "assumptions" / "parameters.yaml")
    tables = g.assumption_table_sourced(repo) + g.assumption_table_judgement(repo)
    assert all(f"`{pid}`" in tables for pid in ledger)
    calibration = g.calibration_provenance(repo)
    assert "microsoft_building_footprints" in calibration and "ODbL" in calibration
    browser = g.browser_libraries(repo)
    for lib in ("preact", "htm", "@preact/signals", "maplibre-gl"):
        assert f"| {lib} |" in browser


def test_uv_groups_follow_the_dependency_graph():
    lock = {
        "package": [
            {
                "name": "visionhousing",
                "dependencies": [{"name": "a"}],
                "dev-dependencies": {"dev": [{"name": "b"}]},
            },
            {"name": "a", "dependencies": [{"name": "c"}]},
            {"name": "b", "dependencies": [{"name": "c"}]},
            {"name": "c"},
        ]
    }
    assert g.uv_groups(lock) == {"a": ["run time"], "b": ["dev"], "c": ["run time", "dev"]}


def test_long_public_addresses_are_excused_but_keys_are_not():
    url = "https://example.gov/AbCdEf0123" + "/GhIjKl4567/MnOpQr89" + "/StUvWx/Yz-_aBcD.html"
    line = g.mark_public_urls(f"| [x]({url}) |")
    assert not g._scan.scan_text("doc", line, [])  # a long address passes the scan
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    flagged = g.mark_public_urls(f"| [x]({url}) | {key} |")
    assert g.ALLOW_URL not in flagged  # a real key is never excused
    assert g._scan.scan_text("doc", flagged, [])


def test_sparse_state_tables_come_from_the_saved_runs(repo):
    """Section 3.4 is built from the static-site runs; without them it says how to make them."""
    text = g.sparse_state_comparison(repo)
    assert "| Accessory dwelling units |" in text and "VT width / PA width" in text
    assert "No town-rule index for VT" in g.sparse_state_inputs(repo)
    shutil.rmtree(repo / "web" / "public" / "data" / "VT")
    assert "make export-static" in g.sparse_state_comparison(repo)
    assert "make export-static" in g.sparse_state_inputs(repo)


def test_uv_groups_name_optional_extras():
    lock = {
        "package": [
            {"name": "visionhousing", "optional-dependencies": {"geo": [{"name": "s"}]}},
            {"name": "s", "dependencies": [{"name": "n"}]},
            {"name": "n"},
        ]
    }
    assert g.uv_groups(lock) == {"s": ["geo (extra)"], "n": ["geo (extra)"]}


def _rec(p10, p50, p90):
    return {"p10": p10, "p50": p50, "p90": p90}


def test_results_blocks_read_the_current_run_format(tmp_path):
    """A run saved under the outcome contract (as-of date, gross/net, years) fills every block."""
    import json

    runs = tmp_path / "web" / "public" / "data" / "PA" / "runs"
    runs.mkdir(parents=True)
    years = {"years": [2027, 2028], "state": [_rec(1, 2, 3), _rec(4, 5, 6)]}
    base = {"seed": 0, "draws": 10, "as_of": "2026-11-24", "baseline": _rec(10, 20, 30),
            "reform_results": {}, "package": None,
            "annual": {"baseline": years, "package": None}}  # fmt: skip
    mm = {"title": "Missing middle", "added": _rec(1, 2, 3), "pct_change": _rec(0.1, 0.2, 0.3),
          "gross_net": {"net_stock": _rec(0, 1, 2)}}  # fmt: skip
    package = {**base, "reform_results": {"missing_middle": mm},
               "package": {"combined": _rec(1, 2, 3), "pct_change": _rec(0.1, 0.2, 0.3),
                           "sum_of_parts": _rec(1, 2, 3), "overlap": _rec(0, 0, 0),
                           "interaction": _rec(0, 0, 0)},
               "annual": {"baseline": years, "package": years}}  # fmt: skip
    (runs / "baseline.json").write_text(json.dumps(base))
    (runs / "missing_middle.json").write_text(json.dumps({**base, "reform_results": {
        "missing_middle": mm}}))  # fmt: skip
    (runs / "package.json").write_text(json.dumps(package))
    head = g.headline_table("PA")(tmp_path)
    assert "Frozen as of 2026-11-24" in head and "before the current outcome rules" not in head
    assert (
        "| Missing middle | 1 to 3 (middle 2) | 0.1% to 0.3% (middle 0.2%) | 0 to 2 (middle 1) |"
        in head
    )
    assert "| 2028 | 4 to 6 (middle 5) | 4 to 6 (middle 5) |" in g.annual_table("PA")(tmp_path)
    wf = g.package_waterfall("PA")(tmp_path)
    assert "Then all five together | 1 to 3 (middle 2)" in wf
    assert "middle values need not add up" in wf
    assert "No saved runs for VT" in g.headline_table("VT")(tmp_path)


def test_sparse_state_share_reads_the_per_draw_record(tmp_path):
    """Percent of baseline comes from ``pct_change.p50``, never P50 / P50."""
    import json

    for st in g.SPARSE_STATES:
        runs = tmp_path / "web" / "public" / "data" / st / "runs"
        runs.mkdir(parents=True)
        base = {"seed": 0, "draws": 10, "baseline": _rec(10, 100, 300),
                "reform_results": {}, "package": None}  # fmt: skip
        adu = {"title": "Accessory dwelling units", "added": _rec(1, 4, 9),
               "pct_change": _rec(1.0, 7.25, 12.0)}  # fmt: skip
        (runs / "baseline.json").write_text(json.dumps(base))
        (runs / "adu.json").write_text(json.dumps({**base, "reform_results": {"adu": adu}}))
    text = g.sparse_state_comparison(tmp_path)
    assert "middle 4 (7.2% of baseline)" in text or "middle 4 (7.3% of baseline)" in text
    assert "4.0% of baseline" not in text  # 100 x 4 / 100 would be the divided middles


def test_generator_words_new_run_format(tmp_path):
    """Means column, scope companion line, no exponent, no 'forecast', no 'posted None'."""
    import json

    runs = tmp_path / "web" / "public" / "data" / "PA" / "runs"
    runs.mkdir(parents=True)
    head = {"is_comparable": True, "scope": "comparable", "scope_label": "detached ADUs",
            "line": "4,573 (1,970-9,030) detached; up to 6,000 with attached"}  # fmt: skip
    adu = {"title": "Accessory dwelling units", "added": _rec(1, 2, 3),
           "accounting": {"headline": head},
           "explanation": None}  # fmt: skip
    drivers = {"adu": {"title": "ADU", "items": [{"label": "Cost", "parameter": "adu.x",
               "total_low": 1, "total_high": 2, "low": 1000.0, "high": 1500.5}]}}  # fmt: skip
    base = {"seed": 0, "draws": 10, "as_of": "2026-11-30", "baseline": _rec(10, 20, 30),
            "reform_results": {}, "package": None}  # fmt: skip
    means = {
        k: {"value": v}
        for k, v in {
            "sum_of_parts": 5.0,
            "overlap": 1.0,
            "interaction": 2.0,
            "combined": 6.0,
        }.items()
    }
    pkg = {**base, "package": {"combined": _rec(1, 2, 3), "sum_of_parts": _rec(1, 2, 3),
           "overlap": _rec(0, 0, 0), "interaction": _rec(0, 0, 0), "means": means}}  # fmt: skip
    (runs / "baseline.json").write_text(json.dumps(base))
    (runs / "adu.json").write_text(json.dumps({**base, "reform_results": {"adu": adu},
                                              "explanation": {"drivers": drivers}}))  # fmt: skip
    (runs / "package.json").write_text(json.dumps(pkg))
    text = g.headline_table("PA", bills=False)(tmp_path)
    assert "likely range" not in text.split("\n\n")[1].split("\n")[0]
    assert "the headline counts detached ADUs. By permit scope: 4,573" in text
    wf = g.package_waterfall("PA")(tmp_path)
    assert (
        "Mean over the draws" in wf and "| Then all five together | 1 to 3 (middle 2) | 6 |" in wf
    )
    drv = g.top_drivers("PA")(tmp_path)
    assert "e+" not in drv and "at 1,000" in drv and "at 1,500" in drv
    assert g.plain(0.00001) == "0.00001" and g.plain(0.035) == "0.035"


def test_reading_use_comes_from_the_variant_records():
    """The Vermont and Wyoming line names the variants that read the readings."""
    text = g._readings_use(ROOT, ("VT", "WY"))
    assert "`vt_parking_town_bylaws`" in text and "`wy_parking_local`" in text
    assert "`vt_missing_middle_town_bylaws`" in text and "never a benchmark headline" in text
    assert "do not enter an estimate yet" not in text


def test_generated_docs_carry_no_old_words():
    """No 'forecast', 'posted None' or exponent in what the generator wrote."""
    import re

    for rel in ("docs/MODEL_AND_ASSUMPTIONS.md", "DATA_PROVENANCE.md", "README.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for name in re.findall(r"<!-- generated: (\S+) -->", text):
            found = g.block_pattern(name).search(text)
            if found is None:  # the marker named in running text, not a block
                continue
            body = found.group(0)
            assert "forecast gap" not in body and "posted None" not in body, (rel, name)
            assert not re.search(r"\d e[+-]\d|\de\+\d", body), (rel, name)


def test_variant_table_reads_the_saved_alternatives(tmp_path):
    """The zoning-district variants table is generated from the saved Alternatives rows.

    So the benchmark it names is the current headline, never a typed earlier figure.
    """
    import json

    folder = tmp_path / "web" / "public" / "data" / "PA"
    folder.mkdir(parents=True)
    head = {"p50": 4573.2, "mid": "4,570", "range": "1,970 to 9,030"}
    row = {"id": "adu_zoning_districts", "status": "built",
           "added": {"mid": "4,520", "range": "1,950 to 8,930"},
           "diff": {"mid": "\u221250", "range": "\u2212101 to \u221221"},
           "below": {"text": "100%", "se_text": "0.0 points"}}  # fmt: skip
    alt = {"seed": 0, "draws": 2000, "reforms": {"adu": {"headline": head, "rows": [row]}}}
    (folder / "alternatives.json").write_text(json.dumps(alt))
    build = g.variant_table("PA", "adu", ("adu_zoning_districts", "adu_zoning_districts_guidance"))
    text = build(tmp_path)
    assert "| Benchmark | 4,570 (1,970 to 9,030) |" in text
    assert (
        "| `adu_zoning_districts` | 4,520 (1,950 to 8,930) | \u221250 (\u2212101 to \u221221) |"
        in text
    )
    assert "100% (MC SE 0.0 points)" in text
    assert "| `adu_zoning_districts_guidance` | not in the saved run |" in text
    assert "seed 0, 2,000 draws" in text and "8,011" not in text
    assert "No saved alternatives" in g.variant_table("VT", "adu", ("x",))(tmp_path)
    for doc in ("docs/methods/adu.md", "docs/modules/zone_rules.md"):
        assert "zoning_district_variants_pa" in g.DOCUMENTS[doc], doc
        assert "benchmark 8,011" not in (ROOT / doc).read_text()


def test_county_model_blocks_read_the_saved_reply(repo, tmp_path):
    """Every county model number comes from the saved reply; the words follow the rules."""
    import json

    d = json.loads((repo / "web/public/data/US/county_model.json").read_text("utf-8"))
    rows = d["scores"]["rows"]
    i = next(
        k
        for k, (h, m) in enumerate(zip(rows["holdout"], rows["model"], strict=True))
        if (h, m) == ("out_of_time", "poisson")
    )
    overview = g.county_model_overview(repo)
    assert f"{rows['windows'][i]:,} past five-year windows" in overview
    assert f"{len(d['counties']['fips']):,} counties" in overview
    assert "never part of the estimate" in overview
    text = overview + g.county_model_findings(repo) + g.county_model_scores(repo)
    text += g.county_model_beside(repo) + g.county_model_groups(repo) + g.county_model_counts(repo)
    for word in ("forecast", "validated", "works in", "reliable in", "predicts"):
        assert word not in text.lower(), word
    for b in d["beside"]:
        assert " ".join(b["sentences"]) in g.county_model_beside(repo)
    # The Overview's block keeps to five sentences at most (bold label aside).
    body = overview.split(":** ", 1)[1]
    assert body.count(". ") + 1 <= 5
    # Without the saved reply every block says it is not built, and no number appears.
    empty = tmp_path / "empty"
    (empty / "web/public/data/US").mkdir(parents=True)
    assert "Not built yet" in g.county_model_scores(empty)
    assert "not in this build" in g.county_model_counts(empty)
