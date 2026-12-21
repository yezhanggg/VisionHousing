"""Alternatives at a glance (api/alternatives.py): rows equal the API, paired diffs from draws.

Runs on Testland with few draws. Checks that every built row's paired difference is
worked out draw by draw from the two runs (never from percentiles), that the address
returns exactly the table the builder writes, that every named variant of a family has
a row, that absent variants show "not built" with a reason, and that the static file
and the hearing appendix read the same rows.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from tests.asgi_client import AsgiClient
from visionhousing.api import alternatives as alt
from visionhousing.api import create_app
from visionhousing.engine.context import load_context
from visionhousing.engine.core import run
from visionhousing.engine.variants import load_variants

DRAWS = 120


@pytest.fixture(scope="module")
def ctx():
    return load_context("TL")


@pytest.fixture(scope="module")
def table(ctx):
    return alt._clean(alt.build_alternatives(ctx, seed=0, draws=DRAWS))


def test_paired_row_takes_differences_draw_by_draw():
    a = np.array([1.0, 2.0, 3.0])
    b = np.array([3.0, 1.0, 2.0])
    row = alt.paired_row(a, b)
    diff = a - b
    assert row["diff"]["p50"] == pytest.approx(float(np.percentile(diff, 50)))
    # Not the difference of the two middles (2.0 - 2.0 = 0.0).
    assert row["diff"]["p50"] != pytest.approx(np.percentile(a, 50) - np.percentile(b, 50))
    assert row["below"]["share"] == pytest.approx(1 / 3)
    assert row["above"]["share"] == pytest.approx(2 / 3)
    assert row["below"]["se"] == pytest.approx(np.sqrt((1 / 3) * (2 / 3) / 3))
    assert not row["same_every_draw"]
    with pytest.raises(ValueError):
        alt.paired_row(a, b[:2])


def test_hidden_rows_write_no_range():
    row = alt.paired_row(np.arange(10.0), np.zeros(10), hidden=True)
    assert row["added"]["range"] == "not shown"
    assert row["diff"]["range"] == "not shown"
    # Not measured: no figure in the text either, only the word.
    assert row["added"]["mid"] == row["diff"]["mid"] == "Not measured"


def test_not_measured_summary_and_hearing_rows_hold_no_figure():
    """A hidden benchmark (the transit status rule) gives "Not measured", never "middle 0"."""
    b = np.zeros(10)
    head = alt._summary(b, hidden=True)
    row = {"id": "r1", "title": "A row", "status": "built", "basis": "judgement",
           **alt.paired_row(np.arange(10.0), b, hidden=True)}  # fmt: skip
    s = alt._reform_summary("Transit-oriented density", head, [row], True)
    assert s["headline"] == "Not measured"
    assert s["widest"] is None
    assert s["widest_text"] == "Not measured statewide, so no swing is named"
    view = {"headline": {**head, "hidden": True, "what": "added units"}, "rows": [row],
            "summary": s, "statuses": {"built": "Built"}}  # fmt: skip
    brief = alt.hearing_rows(view)
    assert brief["headline"].startswith("Benchmark: Not measured;")
    assert brief["rows"] == [["A row", "Not measured", "Not measured", "Built"]]
    # An older table whose summary text still says "middle 0" is read by its flag.
    old = {**view, "summary": {**s, "headline": "Measured contribution only: middle 0"}}
    assert "middle 0" not in json.dumps(alt.hearing_rows(old))
    # Shown (measured, even as zero): the figures as before.
    shown = alt._reform_summary("t", alt._summary(b), [], False)
    assert shown["headline"] == "0 (measured)"
    some = alt._summary(np.arange(10.0))
    assert (
        alt._reform_summary("t", some, [], False)["headline"] == f"{some['mid']} ({some['range']})"
    )


def test_variant_rows_match_their_own_runs(ctx, table):
    known = load_variants()
    adu = table["reforms"]["adu"]
    bench = run("TL", ["adu"], seed=0, draws=DRAWS, context=ctx).reforms["adu"].state_draws
    assert adu["headline"]["p50"] == pytest.approx(float(np.percentile(bench, 50)))
    for row in adu["rows"]:
        if row["kind"] != "variant" or row["status"] != "built":
            continue
        assert row["id"] in known
        v = run("TL", {"adu": {"variant": row["id"]}}, seed=0, draws=DRAWS, context=ctx)
        d = np.asarray(v.reforms["adu"].state_draws) - np.asarray(bench)
        assert row["diff"]["p10"] == pytest.approx(float(np.percentile(d, 10)))
        assert row["diff"]["p50"] == pytest.approx(float(np.percentile(d, 50)))
        assert row["diff"]["p90"] == pytest.approx(float(np.percentile(d, 90)))
        assert row["below"]["share"] == pytest.approx(float((d < -1e-9).mean()))
        assert row["above"]["share"] == pytest.approx(float((d > 1e-9).mean()))
        assert f"variants.{row['id']}" in row["assumption_ids"]


def test_every_named_variant_has_a_row(table):
    known = load_variants()
    cfg = alt.load_settings()
    for key, part in table["reforms"].items():
        ids = {r["id"] for r in part["rows"]}
        rows = cfg["reforms"].get(key, {}).get("rows", [])
        elsewhere = {
            r["variant"] for r in rows if r.get("variant") and "TL" not in r.get("states", ["TL"])
        }
        for name, v in known.items():
            if v.reform != key or name.endswith("_capacity_screen") or name in elsewhere:
                continue
            assert name in ids, (key, name)
        assert "capacity_screen" in ids
        assert {"market_choice", "market_choice_capacity"} <= ids


def test_absent_rows_say_why(table):
    for part in table["reforms"].values():
        for row in part["rows"]:
            assert row["status"] in ("built", "not_built")
            if row["status"] == "not_built":
                assert row["absent"]
                assert "diff" not in row
            else:
                assert row["reason"] and row["added"]["mid"] and row["diff"]["mid"]
    planned = [r for r in table["reforms"]["parking"]["rows"] if r["kind"] == "planned"]
    assert all(r["status"] == "not_built" for r in planned)


def test_network_walk_rows_are_not_built_without_a_walkshed_table(ctx, table):
    # Testland's pack has no walkshed table: the street-network rows say so, with no numbers.
    assert ctx.transit_walk is None
    rows = {r["id"]: r for r in table["reforms"]["tod"]["rows"]}
    for name in ("tod_network_half_mile", "tod_network_quarter_mile",
                 "tod_network_three_quarter_mile"):  # fmt: skip
        row = rows[name]
        assert row["status"] == "not_built", row
        assert "walkshed" in row["absent"]
        assert "added" not in row and "diff" not in row


def test_correlated_row_pairs_the_sensitivity_run(ctx, table):
    from visionhousing.engine import correlated

    res, _ = correlated.run_scenario(
        ctx, "correlated", list(table["reforms"]), seed=0, draws=DRAWS,
        settings=correlated.load_settings(),
    )  # fmt: skip
    bench = run("TL", ["fees"], seed=0, draws=DRAWS, context=ctx).reforms["fees"].state_draws
    row = next(r for r in table["reforms"]["fees"]["rows"] if r["id"] == "correlated_stress")
    assert row["status"] == "built"
    d = np.asarray(res.reforms["fees"].state_draws) - np.asarray(bench)
    assert row["diff"]["p50"] == pytest.approx(float(np.percentile(d, 50)))


def test_capacity_row_carries_joint_bounds(table):
    row = next(r for r in table["reforms"]["adu"]["rows"] if r["id"] == "capacity_screen")
    assert row["status"] == "built"
    assert row["bounds"]["low_p50"] <= row["bounds"]["high_p50"]
    assert row["bounds"]["text"].startswith("joint bounds")
    assert row["diff"]["p50"] <= 0  # the screen only removes homes


def test_summary_counts_rows(table):
    for part in table["reforms"].values():
        s = part["summary"]
        built = sum(r["status"] == "built" for r in part["rows"])
        assert s["built"] == built
        assert s["built"] + s["not_built"] == len(part["rows"])
        if s["widest"]:
            assert any(r["id"] == s["widest"] for r in part["rows"])


def test_address_rows_equal_the_builder(tmp_path, monkeypatch, table):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(tmp_path / "cmp"))
    client = AsgiClient(create_app(packs_dir=tmp_path))
    reply = client.get(f"/api/v1/states/TL/alternatives?r=adu&draws={DRAWS}")
    assert reply.status == 200
    body = reply.json()
    assert body["rows"] == table["reforms"]["adu"]["rows"]
    assert body["headline"] == table["reforms"]["adu"]["headline"]
    assert body["formula"] == table["formula"]
    # Kept on disk: the second ask reads the same rows back.
    again = client.get(f"/api/v1/states/TL/alternatives?r=adu&draws={DRAWS}").json()
    assert again["rows"] == body["rows"]
    assert client.get("/api/v1/states/TL/alternatives?r=nope").status == 400
    assert client.get("/api/v1/states/TL/alternatives?zz=1").status == 400


def test_static_file_and_hearing_rows(tmp_path, table):
    folder = tmp_path / "TL"
    folder.mkdir()
    (folder / "index.json").write_text(json.dumps({"state": "TL"}), encoding="utf-8")
    alt.write_static(table, folder, small=False)
    assert json.loads((folder / alt.STATIC_FILE).read_text(encoding="utf-8")) == table
    size = alt.write_static(table, folder)
    saved = json.loads((folder / alt.STATIC_FILE).read_text(encoding="utf-8"))
    assert saved == alt.compact(table)
    assert "p90" not in json.dumps(saved) and "assumption_ids" in json.dumps(saved)
    assert json.loads((folder / "index.json").read_text())["alternatives"] is True
    assert size == len((folder / alt.STATIC_FILE).read_bytes())
    view = alt.reform_view(saved, "parking")
    brief = alt.hearing_rows(view)
    assert len(brief["rows"]) == len(view["rows"])
    built = next(r for r in view["rows"] if r["status"] == "built")
    line = next(x for x in brief["rows"] if x[0] == built["title"])
    assert line[1] == f"{built['added']['mid']} ({built['added']['range']})"
    assert line[2] == f"{built['diff']['mid']} ({built['diff']['range']})"


def test_hearing_brief_appendix(table):
    from visionhousing.report.hearing import _alternatives_html

    view = alt.reform_view(table, "fees")
    html = _alternatives_html(alt.hearing_rows(view))
    assert "alternatives at a glance" in html
    for row in view["rows"]:
        assert row["title"].split("(")[0].strip()[:20] in html.replace("&#x27;", "'")


def test_deck_summary_slide_reads_the_saved_table(tmp_path, table):
    """Each reform slide's Variants note is read from the saved alternatives table."""
    import build_deck as bd

    folder = tmp_path / "TL"
    folder.mkdir()
    alt.write_static(table, folder)
    data = bd.Data(tmp_path, "TL")
    saved = data.either(["TL/alternatives.json"], "/states/TL/alternatives")
    assert saved is not None
    keys = [k for k in table["reforms"] if k in bd.BENCHMARKS]
    assert keys
    for key in keys:
        rec = {"p10": 1.0, "p50": 2.0, "p90": 3.0}
        run = bd.Got({"reform_results": {key: {"title": key, "added": rec}}}, f"run {key}")
        deck = bd.Deck()
        bd._reform_slide(data, deck, key, run, "2026-2030", saved)
        slide = deck.slides[-1]
        s = table["reforms"][key]["summary"]
        # The Variants note sits in the slide's detail (its speaker notes), not on its face.
        text = slide.body + slide.detail
        assert "<b>Variants:</b>" in text, key
        assert bd.esc(s["count_text"]) in text, key
        assert bd.esc(s["widest_text"]) in text, key
        assert saved.source in slide.sources, key
        assert all(n.source for n in deck.numbers)
    empty = bd.Deck()
    none = bd.Data(tmp_path / "none", "TL").either(["TL/alternatives.json"], "/x")
    assert none is None
    run = bd.Got({"reform_results": {keys[0]: {"title": keys[0], "added": rec}}}, "run")
    bd._reform_slide(data, empty, keys[0], run, "2026-2030", none)
    assert "Variants" not in empty.slides[-1].body


def test_old_uncapped_variants_say_so_in_their_titles():
    """The two financing variants with no appropriation limit say so in their own title.

    Every surface that prints the title (Alternatives, deck, briefs) then says so too.
    """
    from visionhousing.report.hearing import UNCAPPED, UNCAPPED_TAG

    variants = load_variants()
    for vid in UNCAPPED:
        title = variants[vid].title
        assert "uncapped" in title and title.endswith(UNCAPPED_TAG), vid
    others = [v.title for k, v in variants.items() if k not in UNCAPPED]
    assert not any("uncapped" in t for t in others)
