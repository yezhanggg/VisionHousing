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
    "assumptions/law",
    "assumptions/static_site.yaml",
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
    "docs/methods/takeup_fit.md",
    "docs/modules/web.md",
    "web/public/data/states.json",
    "docs/methods/ask_assistant.md",
    "docs/modules/ask.md",
    "assumptions/ask",
    "src/visionhousing/ask/tools",
]
INPUTS += ["docs/methods/tod.md"]
# Every other saved state's runs, cards and alternatives, for the ten-state blocks only
# (fixture ``repo_all``; kept out of ``repo`` so the other tests stay quick).
SAVED_STATES = ("MA", "ME", "MI", "NC", "OH", "OR", "WA", "WY")
ALL_STATE_INPUTS = [
    f"web/public/data/{st}/{part}"
    for st in SAVED_STATES
    for part in ("runs", "pool.json", "report-card.json", "alternatives.json")
]
# Written once by the restatement run; before it, the block says the table is to come.
# The Ask assistant's live score is saved only after a live run; before it, "not run yet".
WHEN_PRESENT = ["docs/restatement_2026-12.json", "docs/ask_eval"]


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


@pytest.fixture
def repo_all(repo: Path) -> Path:
    """``repo`` plus every saved state's runs, report card and alternatives."""
    for rel in ALL_STATE_INPUTS:
        src, dst = ROOT / rel, repo / rel
        if not src.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    return repo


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
    outside, rebuilt = before, after
    for name in g.DOCUMENTS["DATA_PROVENANCE.md"]:
        outside = g.block_pattern(name).sub("", outside)
        rebuilt = g.block_pattern(name).sub("", rebuilt)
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
    assert "middle 4 (7.25% of baseline)" in text  # the display rule: three figures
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
    assert "| Cost |" in drv and "adu.x" not in drv  # the plain name, never the code id
    assert g.plain(0.00001) == "0.00001" and g.plain(0.035) == "0.035"


def test_comparison_tables_name_inputs_plainly(tmp_path):
    """The Comparison's driver and near-tie tables: plain names, ends with their units."""
    import json

    data = tmp_path / "web" / "public" / "data" / "PA"
    (data / "runs").mkdir(parents=True)
    (data / "comparisons").mkdir()
    cites = [{"field": "low", "shown": "0.3% a year"}, {"field": "high", "shown": "2.5% a year"}]
    item = {"label": "Share of feasible lots that add an ADU each year",
            "parameter": "adu.takeup_feasible_annual", "total_low": 1504.7, "total_high": 12539.4,
            "low": 0.003, "high": 0.025, "text": {"text": "t", "cites": cites}}  # fmt: skip
    run = {"seed": 0, "draws": 10, "reform_results": {},
           "explanation": {"drivers": {"adu": {"title": "Accessory dwelling units",
                                               "items": [item]}}}}  # fmt: skip
    (data / "runs" / "adu.json").write_text(json.dumps(run))
    drv = g.top_drivers("PA")(tmp_path)
    assert "| Share of feasible lots that add an ADU each year |" in drv
    assert "1,500 at 0.3% a year" in drv and "12,500 at 2.5% a year" in drv
    assert "adu.takeup" not in drv and "at 0.003" not in drv
    card = {"seed": 0, "draws": 2000, "titles": {"adu": "ADUs", "fees": "Fees"},
            "benchmark": {"order": ["fees", "adu"]},
            "inputs": [{"parameter": "adu.already_legal_share", "label": "Share already legal"}],
            "pairs": [{"higher": "fees", "lower": "adu",
                       "text": "Fees adds more (Monte Carlo standard error 1.1 points)."}],
            "cases": [{"parameter": "adu.already_legal_share", "end": "low",
                       "value_text": "9%", "order": ["adu", "fees"],
                       "p50_text": {"adu": "4,920", "fees": "4,640"}}]}  # fmt: skip
    (data / "comparisons" / "ranking.json").write_text(json.dumps({"ranking": card}))
    tie = g.near_tie("PA", ("adu", "fees"), first="adu.already_legal_share")(tmp_path)
    assert "| Input | The order flips when the input is | Then this adds more |" in tie
    assert "| Share already legal | at its low end (9%) | ADUs |" in tie
    assert "adu.already_legal_share" not in tie
    # A flip point is one plain row (below or above about the value), and the same input's
    # pinned end is then not repeated.
    card["flip_points"] = [{"parameter": "adu.already_legal_share", "end": "low",
                            "leader": "fees", "other": "adu", "value_text": "14%",
                            "text": "long engine sentence"}]  # fmt: skip
    (data / "comparisons" / "ranking.json").write_text(json.dumps({"ranking": card}))
    flip = g.near_tie("PA", ("adu", "fees"), first="adu.already_legal_share")(tmp_path)
    assert "| Share already legal | below about 14% | ADUs |" in flip
    assert "at its low end" not in flip and "long engine sentence" not in flip
    del card["flip_points"]
    assert g.SE_NOTE in tie and tie.count("simulation noise") == 1  # the term said plainly once
    card["pairs"][0]["text"] = "Fees adds more (give or take 1 point of simulation noise)."
    (data / "comparisons" / "ranking.json").write_text(json.dumps({"ranking": card}))
    plain_now = g.near_tie("PA", ("adu", "fees"))(tmp_path)
    assert g.SE_NOTE not in plain_now and plain_now.count("simulation noise") == 1
    missing = g.near_tie("PA", ("adu", "fees"), first="fees.passthrough_k")(tmp_path)
    assert "does not pin fees.passthrough_k yet" in missing  # no label known: the id, unquoted


def test_reading_use_comes_from_the_variant_records():
    """The Vermont and Wyoming line names the variants that read the readings."""
    text = g._readings_use(ROOT, ("VT", "WY"))
    assert "`vt_parking_town_bylaws`" in text and "`wy_parking_local`" in text
    assert "`vt_missing_middle_town_bylaws`" in text and "never a benchmark headline" in text
    assert "do not enter an estimate yet" not in text


def test_local_words_name_the_variant_that_reads_the_readings(repo, monkeypatch):
    """Ohio, Maine and North Carolina: the state table names the variant, never "not yet used".

    Places count as used only from the run's as-of date (readings checked after it do not).
    """
    from datetime import date

    for st in ("OH", "ME", "NC"):
        words = g._local_words(repo, st)
        assert f"`{st.lower()}_parking_local`" in words and "not yet used" not in words, words
    monkeypatch.setattr(g, "_run_as_of", lambda root: date(2026, 12, 5))
    assert g._local_words(repo, "OH").endswith("none counts on the as-of date (2026-12-05)")
    assert g._local_used(repo, "OH") == 0
    assert "after the as-of date 2026-12-05, so none is used yet" in g._unused_readings(repo, "OH")
    monkeypatch.setattr(g, "_run_as_of", lambda root: date(2026, 12, 15))
    assert g._local_words(repo, "OH") == "7 places, 6 used in named variant `oh_parking_local`"
    assert g._local_words(repo, "ME") == "5 places, 1 used in named variant `me_parking_local`"
    assert g._local_words(repo, "NC") == "4 places, 2 used in named variant `nc_parking_local`"
    assert g._local_used(repo, "OH") == 6 and g._unused_readings(repo, "OH") == ""
    assert g._local_words(repo, "WY") == "1 place, used in named variant `wy_parking_local`"
    assert g._local_words(repo, "VT").startswith("11 places, used in named variants ")
    pa = g._local_words(repo, "PA")  # municipal rules feed the runs: no variant named
    assert pa.endswith(" places") and "variant" not in pa
    text = g.law_readings(repo)
    assert "parking minimums only: Ohio: " in text and "`nc_parking_local`" in text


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


# --------------------------------------------------------------------------- wave of new states


def _states(root: Path, codes: list[tuple[str, str]]) -> None:
    import json

    folder = root / "web" / "public" / "data"
    folder.mkdir(parents=True, exist_ok=True)
    rows = [{"code": c, "name": n, "synthetic": False} for c, n in codes]
    (folder / "states.json").write_text(json.dumps({"states": rows}))


def test_states_at_a_glance_reads_each_saved_state_and_its_law_files(repo):
    """One row per saved state; law words come from the law files, never typed per state."""
    _states(repo, [("PA", "Pennsylvania"), ("VT", "Vermont"), ("OH", "Ohio"), ("NC", "NC")])
    text = g.states_at_a_glance(repo)
    lines = {ln.split(" | ")[0].strip("| "): ln for ln in text.splitlines() if ln.startswith("| ")}
    assert set(lines) >= {"Pennsylvania", "Vermont", "Ohio", "NC"}
    assert "places" in lines["Pennsylvania"]  # municipal rules read
    assert "already-legal share" in lines["Vermont"]  # already_legal_vt.yaml
    assert "not in this build" in lines["Ohio"]  # no saved report card
    if (repo / "assumptions/law/states/oh.yaml").is_file():
        assert "national default ranges" in lines["Ohio"]
    if "nc_application" in (repo / "assumptions/law/statutory_rights.yaml").read_text():
        assert "no-reform baseline" in lines["NC"]


def test_states_list_names_states_on_national_defaults_only_from_the_files(repo):
    """The README line names a state as thin only when its headline runs on national defaults."""
    _states(repo, [("PA", "Pennsylvania"), ("VT", "Vermont")])
    text = g.states_list(repo)
    assert "holds 2 states: Pennsylvania and Vermont." in text
    assert "national default ranges" not in text
    if (repo / "assumptions/law/states/mi.yaml").is_file():
        _states(repo, [("PA", "Pennsylvania"), ("MI", "Michigan")])
        assert "Michigan runs on national data" in g.states_list(repo)


def test_state_rights_notes_copy_only_the_engine_rights_notes(tmp_path):
    """The North Carolina block copies the runs' own rights notes and nothing else."""
    import json

    runs = tmp_path / "web" / "public" / "data" / "NC" / "runs"
    runs.mkdir(parents=True)
    for key in ("adu", "parking"):
        notes = ["Draft inputs: x.", f"State {key} right in force in the window (record r): y."]
        (runs / f"{key}.json").write_text(json.dumps({"reform_results": {key: {"notes": notes}}}))
    text = g.state_rights_notes("NC")(tmp_path)
    assert "- State adu right in force" in text and "- State parking right in force" in text
    assert "Draft inputs" not in text
    assert "No saved runs for OH" in g.state_rights_notes("OH")(tmp_path)


def test_takeup_blocks_read_the_study_file_and_the_ledger(repo, tmp_path):
    """Every take-up number comes from the study file or the ledger; no file, no number."""
    import yaml

    study = repo / "assumptions/calibration/takeup_fit.yaml"
    if not study.is_file():
        pytest.skip("no take-up study file in this tree yet")
    doc = yaml.safe_load(study.read_text("utf-8"))
    adu = g.takeup_fit_adu(repo)
    assert f"{doc['adu']['jurisdictions']['kept']} of" in adu
    assert g.plain(doc["adu"]["feasible_share"]["middle"]) in adu
    assert "adu.takeup_feasible_annual" in adu and doc["preregistration"][0]["sha256"][:12] in adu
    mm = g.takeup_fit_mm(repo)
    assert "evidence only" in mm and "not used" in mm
    assert f"{doc['missing_middle']['primary']['point']:+.3f}" in mm
    for word in ("forecast", "validated", "works in", "reliable in"):
        assert word not in (adu + mm).lower(), word
    assert "Not run yet" in g.takeup_fit_adu(tmp_path / "empty")  # repo is tmp_path itself


def test_takeup_states_reads_the_fitted_row_of_each_saved_state(tmp_path):
    """The fitted row's figures are the saved Alternatives row's own text."""
    import json

    _states(tmp_path, [("PA", "Pennsylvania"), ("VT", "Vermont")])
    folder = tmp_path / "web" / "public" / "data" / "PA"
    folder.mkdir(parents=True)
    head = {"mid": "4,570", "range": "1,970 to 9,030"}
    row = {"id": g.TAKEUP_VARIANT, "status": "built", "basis": "fitted",
           "added": {"mid": "24,100", "range": "4,180 to 73,500"},
           "diff": {"mid": "+19,200", "range": "+2,000 to +64,000"},
           "above": {"text": "97%", "se_text": "0.4 points"}}  # fmt: skip
    alt = {"seed": 0, "draws": 2000, "reforms": {"adu": {"headline": head, "rows": [row]}}}
    (folder / "alternatives.json").write_text(json.dumps(alt))
    text = g.takeup_fit_states(tmp_path)
    assert "| Pennsylvania | 4,570 (1,970 to 9,030) | 24,100 (4,180 to 73,500) |" in text
    assert "97% (MC SE 0.4 points)" in text and "seed 0, 2,000 draws" in text
    assert "| Vermont | not in this build |" in text


def test_static_budget_prints_the_exporter_limits(repo):
    """The size words are the exporter's own constants and the folder as measured."""
    from visionhousing import export_static as ex

    _states(repo, [("PA", "Pennsylvania")])
    text = g.static_budget(repo)
    assert f"| {ex.SIZE_LIMIT_BYTES / 2**20:g} MB |" in text
    assert f"| {ex.GZIP_LIMIT_BYTES / 2**20:g} MB |" in text
    assert "| Pennsylvania folder, uncompressed | no budget of its own |" in text


def test_ask_settings_copy_the_settings_file(repo):
    """The Ask assistant's limits on the method page are the settings file's own values."""
    import yaml

    s = yaml.safe_load((repo / "assumptions/ask/settings.yaml").read_text("utf-8"))
    text = g.ask_settings(repo)
    assert f"`{s['model']['id']}`" in text
    assert f"| {g.number(s['loop']['max_rounds'])} |" in text
    assert f"| {g.number(s['limits']['daily_model_requests'])} |" in text
    assert f"1 to {g.number(s['request']['max_question_chars'])} characters" in text
    assert "not in this build" in g.ask_settings(repo / "empty")


def test_ask_tools_list_every_tool_with_its_module(repo):
    """Every tool the model may call is listed once, with the module that runs it."""
    import yaml

    tools = yaml.safe_load((repo / "assumptions/ask/tools.yaml").read_text("utf-8"))["tools"]
    text = g.ask_tools(repo)
    for name in tools:
        assert text.count(f"| `{name}` |") == 1, name
    assert "| `search_docs` | `search_docs.py` |" in text
    assert "| `get_reform_result` | `results.py` |" in text


def _ask_run(folder, run_id, mode, finished, asked, correct, made_up):
    import json

    d = folder / "docs" / "ask_eval" / run_id
    d.mkdir(parents=True)
    meta = {"run_id": run_id, "mode": mode, "model": "model-x", "states": ["TL"],
            "finished": finished}  # fmt: skip
    summary = {"asked": asked, "correct": correct, "share_correct": correct / asked,
               "made_up_citations": made_up,
               "by_category": {"law": {"asked": asked, "correct": correct}}}  # fmt: skip
    (d / "run.json").write_text(json.dumps(meta))
    (d / "score.json").write_text(json.dumps({"summary": summary, "scores": []}))


def test_ask_score_says_not_run_yet_until_a_live_run_is_saved(repo):
    """No live run saved (a dry run does not count): the block says so, with the targets."""
    import yaml

    targets = yaml.safe_load((repo / "assumptions/ask/eval.yaml").read_text("utf-8"))["targets"]
    shutil.rmtree(repo / "docs" / "ask_eval", ignore_errors=True)
    _ask_run(repo, "dry-1", "dry", "2026-12-01T10:00:00", 10, 10, 0)
    text = g.ask_eval_score(repo)
    assert "Not run yet" in text and "No live score exists" in text
    assert f"at least {g.plain(100 * targets['share_correct'])}%" in text
    assert "Latest live run" not in text
    for word in ("forecast", "validated"):
        assert word not in text.lower()


def test_ask_score_reads_the_latest_saved_live_run(repo):
    """The newest live run's own summary is printed; nothing is typed."""
    shutil.rmtree(repo / "docs" / "ask_eval", ignore_errors=True)
    _ask_run(repo, "live-old", "live", "2026-12-01T10:00:00", 20, 10, 3)
    _ask_run(repo, "live-new", "live", "2026-12-02T10:00:00", 20, 19, 0)
    text = g.ask_eval_score(repo)
    assert "Not run yet" not in text
    assert "`live-new`" in text and "`live-old`" not in text
    assert "| 95% | yes |" in text and "| 0 | yes |" in text
    assert "19 of 20 answers correct" in text
    assert g.main(["--root", str(repo)]) == 0 and g.main(["--root", str(repo), "--check"]) == 0


# --------------------------------------------------------------------------- review additions

PLACE_RIGHTS_STATES = {"OR": "Oregon", "WA": "Washington", "ME": "Maine"}


def _rights_notes(root: Path, state: str) -> set[str]:
    """Reforms whose saved run carries the engine's own "State ... in force" note."""
    found = set()
    for key in g.BENCHMARKS:
        run = g._saved_run(root, state, key)
        notes = (((run or {}).get("reform_results") or {}).get(key) or {}).get("notes") or []
        if any(str(n).startswith("State ") and "in force" in str(n) for n in notes):
            found.add(key)
    return found


def test_law_words_name_the_state_laws_the_engine_applies(repo_all):
    """Oregon, Washington and Maine: enacted law read and applied, never 'no law found'."""
    for code in PLACE_RIGHTS_STATES:
        card = g._saved_json(repo_all, f"{code}/report-card.json")
        words = g._law_words(repo_all, code, card)
        assert "enacted state laws read and applied" in words, (code, words)
        assert "no state reform law found" not in words and "national default" not in words
        applied = set(g._rights_states(repo_all)[code])
        # the reforms named are exactly the ones whose saved run applies a state right
        assert applied == _rights_notes(repo_all, code), code
        for part in applied:
            assert g._PART_WORDS[part] in words
    for code in ("OH", "MI", "WY"):  # no application block, no benchmark law in force
        if (repo_all / f"assumptions/law/states/{code.lower()}.yaml").is_file():
            assert "no state reform law found" in g._law_words(repo_all, code, None), code
            assert code not in g._rights_states(repo_all)


def test_law_words_drop_a_reform_whose_provision_is_not_law(repo_all):
    """A part counts only while the state file lists its provision as law."""
    path = repo_all / "assumptions/law/states/or.yaml"
    text = path.read_text(encoding="utf-8")
    pid = "provision_id: or_197a_425_adu"
    assert pid in text
    head, tail = text.split(pid, 1)
    path.write_text(head + pid + tail.replace("status: legally_effective", "status: pending", 1))
    parts = g._rights_states(repo_all)["OR"]
    assert "adu" not in parts and "missing_middle" in parts


def test_states_list_thin_line_counts_only_local_rules_in_a_headline(repo, monkeypatch):
    """The thin line follows the headline, not the local readings a variant uses.

    Thin = the headline runs on the national default ranges. Local readings that feed only a
    named variant (Wyoming; Ohio once its readings count) keep a state in the line; a local rule
    in the headline (Pennsylvania's municipal rules, through the law hooks) takes it out.
    """
    real = g._headline_local
    if (repo / "assumptions/law/municipal_rules.yaml").is_file():
        assert real(repo, "PA") > 0
    assert real(repo, "OH") == 0 and real(repo, "WY") == 0
    _states(repo, [("OH", "Ohio"), ("PA", "Pennsylvania"), ("WY", "Wyoming")])
    words = "searched, no state reform law found: national default ranges"
    monkeypatch.setattr(g, "_law_words", lambda root, code, key: words)
    monkeypatch.setattr(g, "_local_used", lambda root, code: 3)  # every state's readings are used
    monkeypatch.setattr(g, "_headline_local", lambda root, code: 5 if code == "PA" else 0)
    text = g.states_list(repo)
    thin = text.split("holds")[-1].split(". ", 1)[1]
    assert thin.startswith("Ohio and Wyoming run on national data")
    assert "Pennsylvania" not in thin
    assert "no local zoning rule enters a headline" in thin


def test_states_list_no_longer_puts_place_rights_states_on_national_defaults(repo_all):
    text = g.states_list(repo_all)
    sentence = text.split("run on national data", 1)[0].rsplit(".", 1)[-1]
    for name in PLACE_RIGHTS_STATES.values():
        assert name not in sentence, (name, sentence)


def test_tod_status_lines_follow_each_saved_run(repo_all):
    """Each line follows its saved run's status: not measured, or measured with no homes.

    A measured line says "adds no homes in its likely range", never "in any draw": Maine's
    measured TOD has P90 zero but a few draws above zero.
    """
    lines = {
        ln.split("**")[1].split(":")[0]: ln
        for ln in g.tod_status_lines(repo_all).splitlines()
        if ln.startswith("- **")
    }
    for name, line in lines.items():
        code = next(c for c, n in g._saved_states(repo_all) if n == name)
        o, view = g._tod_view(repo_all, code)
        if view.get("shown") is False:
            assert "not measured statewide" in line and "adds no homes" not in line
        else:
            assert "measured; adds no homes in its likely range" in line
            assert "any draw" not in line
            assert o["added"]["p90"] == 0
    for name in ("Vermont", "Wyoming"):
        if name in lines:
            assert "measured; adds no homes" in lines[name]


def test_ten_state_medians_print_no_zero_for_a_reform_not_shown(repo_all):
    import re

    text = g.ten_state_medians(repo_all)
    rows = [ln.strip("|").split(" | ") for ln in text.splitlines() if ln.startswith("| ")][1:]
    header = [c.strip() for c in text.splitlines()[2].strip("|").split(" | ")]
    names = dict((n, c) for c, n in g._saved_states(repo_all))
    assert len(rows) == len(names)
    for row in rows:
        cells = [c.strip() for c in row]
        code = names[cells[0]]
        for key, cell in zip(g.BENCHMARKS, cells[1:6], strict=True):
            run = g._saved_run(repo_all, code, key)
            if run is None:
                continue
            if run["reform_results"][key].get("shown") is False:
                assert cell == "Not measured" and not re.search(r"\d", cell), (code, key)
                assert "(measured parts only)" in cells[6]
            else:
                c = run["package"]["combined"]
                assert cell.startswith(g.shown(c["p50"]) + " ("), (code, key, cell)
    assert header[0] == "State" and header[-1] == "All five together"
    if "Maine" in names:
        maine = next(r for r in rows if r[0].strip() == "Maine")
        tod = maine[1 + g.BENCHMARKS.index("tod")].strip()
        run = g._saved_run(repo_all, names["Maine"], "tod")
        if run["reform_results"]["tod"].get("shown") is False:
            assert tod == "Not measured" and "0" not in tod
        else:
            # A measured zero says so; never a range of zeros.
            assert "0 to 0" not in tod and not tod.startswith("Not measured")


def test_ledger_evidence_counts_equal_a_direct_count(repo_all):
    from collections import Counter

    import yaml

    entries = yaml.safe_load((repo_all / "assumptions/parameters.yaml").read_text("utf-8"))
    entries = entries["parameters"]
    kinds = Counter(e["kind"] for e in entries.values())
    statuses = Counter(e["status"] for e in entries.values())
    bare = sum(1 for e in entries.values() if e["kind"] == "judgement" and not e.get("source"))
    text = g.ledger_evidence_counts(repo_all)
    assert f"holds {g.number(len(entries))} entries" in text
    for k, n in kinds.items():
        assert f"{k} {g.number(n)}" in text
    for st, n in statuses.items():
        assert f"{st} {g.number(n)}" in text
    assert f"{g.number(bare)} of the {g.number(kinds['judgement'])} judgement entries" in text


def test_state_input_matrix_uses_only_its_words_and_matches_the_thin_tag(repo_all):
    import json

    text = g.state_input_matrix(repo_all)
    rows = [ln.strip("|").split(" | ") for ln in text.splitlines() if ln.startswith("| ")][1:]
    words = set(g.MATRIX_WORDS.values())
    index = {
        s["name"]: s
        for s in json.loads((repo_all / "web/public/data/states.json").read_text())["states"]
    }
    assert len(rows) == len([s for s in index.values() if not s.get("synthetic")])
    for row in rows:
        cells = [c.strip() for c in row]
        name = cells[0].removesuffix(" (thin data)")
        for cell in cells[1:]:
            assert cell.split(":")[0] in words, (name, cell)
        if index[name].get("thin"):
            assert cells[6] == "not measured", name  # the hold-out study was not re-run
        code = index[name]["code"]
        if code in PLACE_RIGHTS_STATES:
            assert cells[5].startswith("official law: "), (code, cells[5])
    assert "Tagged thin data although" not in text


def test_fee_and_parking_variants_come_from_the_saved_alternatives(repo_all):
    text = g.variants_fees_parking("PA")(repo_all)
    assert "existing variants; sensitivity, not validation" in text.lower()
    alt = g._saved_json(repo_all, "PA/alternatives.json")
    for reform, ids in g.FEE_PARKING_VARIANTS:
        rows = {r["id"]: r for r in alt["reforms"][reform]["rows"]}
        for vid in ids:
            a = rows[vid]["added"]
            assert f"{a['mid']} ({a['range']})" in text, vid
    cost = g._saved_run(repo_all, "PA", "fees")["reform_results"]["fees"]["readouts"]
    assert f"${g.shown(cost['cost_per_added_home']['p50'])}" in text


def test_check_passes_after_generation_with_every_state(repo_all):
    assert g.main(["--root", str(repo_all)]) == 0
    assert g.main(["--root", str(repo_all), "--check"]) == 0
    readme = (repo_all / "README.md").read_text(encoding="utf-8")
    body = g.block_pattern("states_list").search(readme).group(0)
    thin_sentence = body.split("holds")[-1].split(".")[1]  # the "run on national data" one
    for name in PLACE_RIGHTS_STATES.values():
        assert name not in thin_sentence, name
