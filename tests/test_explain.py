"""Explanations: golden text on Testland, the must-cite check, verdicts, funnels, slides."""

import json
import math
from pathlib import Path

import pytest

from visionhousing.engine import run
from visionhousing.engine.records import Record
from visionhousing.explain import (
    VERDICT_WORDS,
    LimitsError,
    cited_texts,
    explain,
    load_limits,
    num,
    numbers_in,
    record_index,
    resolve,
    round_sig,
    show,
    uncited,
    verdict_word,
)
from visionhousing.explain import wording as w
from visionhousing.explain.numbers import (
    DISPLAY_SIG,
    SENTENCE_SIG,
    TABLE_SIG,
    count,
    normalise,
)
from visionhousing.sensitivity import drivers, uncertainty

REFORMS = ["adu", "fees", "parking"]
CHARTS = {"interval", "funnel", "tornado", "waterfall"}


@pytest.fixture(scope="module")
def result():
    return run("TL", REFORMS, seed=0)


@pytest.fixture(scope="module")
def explained(result):
    return explain(result)


# ---------------------------------------------------------------- an independent resolver


def _driver_rows(result, key):
    d = drivers(result, key)
    rows = {str(r.parameter): r._asdict() for r in d.tornado.itertuples(index=False)}
    return [{**rows[x.parameter], **vars(x)} for x in d.top]


def make_resolver(result, explanation):
    """Look a cite up in the engine result itself (not in the explanation)."""
    data = result.to_dict()
    data["draws"] = result.draws
    data["seed"] = result.seed
    cache = {}

    def get(ref, field):
        if ref.startswith("ledger:"):
            owner, pid = ref[len("ledger:") :].split("/", 1)
            led = result.draws_obj.ledger if not owner else result.reforms[owner].result.ledger
            return getattr(led[pid], field)
        if ref.startswith("drivers."):
            _, key, i = ref.split(".")
            if key not in cache:
                cache[key] = _driver_rows(result, key)
            return cache[key][int(i)][field]
        if ref.startswith("uncertainty."):
            _, key, i = ref.split(".")
            n = uncertainty(result, key)
            if i == "leftover":
                return n.leftover.value
            item = n.items[int(i)]
            return {"share": item.share.value, "shrink": item.shrink.value, "label": item.label}[
                field
            ]
        if ref.startswith("county:"):
            geoid = ref.split(":", 1)[1]
            for f in result.run_context.state.boundaries["features"]:
                p = f["properties"]
                if p.get("level") == "county" and p.get("geoid") == geoid:
                    return p[field]
            raise KeyError(ref)
        if ref.startswith("pair:"):
            # Worked out here from the engine's own per-draw totals, independently.
            a, b = ref.split(":", 1)[1].split(">")
            x = result.reforms[a].state_draws
            y = result.reforms[b].state_draws
            share = float((x > y).mean())
            return share if field == "share" else math.sqrt(share * (1 - share) / x.size)
        if ref.startswith("source:"):
            return explanation["sources"][ref.split(":", 1)[1]][field]
        node = resolve(data, ref)
        return node if field == "" else node[field]

    return get


def consistent(token, value):
    """True when a written number is the engine value rounded the way the text layer rounds."""
    for v in (abs(value), 100.0 * abs(value)):
        for sig in range(2, 7):
            # A count under one is written "under 1": its number token is "1".
            counted = {normalise(x) for x in numbers_in(count(v, sig))}
            if token == normalise(num(v, sig)) or token in counted:
                return True
        if token == normalise(str(round(v))):
            return True
    return False


def check_cites(texts, get):
    """The must-cite check: every number written is cited, and every cite is in the result."""
    checked = 0
    for t in texts:
        assert uncited(t["text"], t["cites"]) == [], t["text"]
        for c in t["cites"]:
            found = get(c["ref"], c["field"])
            if isinstance(c["value"], str):
                assert found == c["value"], c
                assert set(numbers_in(c["shown"])) <= set(numbers_in(found)), c
            else:
                assert math.isclose(float(found), c["value"], rel_tol=0, abs_tol=0), c
                tokens = numbers_in(c["shown"])
                assert len(tokens) == 1, c
                assert consistent(tokens[0], c["value"]), c
            checked += 1
    return checked


# ---------------------------------------------------------------- numbers


def test_rounding_and_units():
    # The one display rule: three significant figures (explain.numbers.DISPLAY_SIG).
    assert DISPLAY_SIG == 3 and SENTENCE_SIG == TABLE_SIG == DISPLAY_SIG
    assert round_sig(8010.5) == 8010.0
    assert round_sig(8010.5, 2) == 8000.0
    assert num(8010.5) == "8,010"
    assert num(8010.5, 2) == "8,000"
    assert num(6.203) == "6.2"
    assert num(0.3333) == "0.333"
    assert num(99.96) == "100"
    assert num(25490) == "25,500"
    assert num(0) == "0"
    assert num(-1234) == "\u22121,230"
    assert show(0.0987, "share") == "9.87%"
    assert show(0.01, "share per year") == "1% a year"
    assert show(6.2, "% of baseline") == "6.2%"
    assert show(25000, "$/unit") == "$25,000/unit"
    assert show(1.05, "ratio") == "\u00d71.05"
    assert show(2030, "year") == "2030"
    assert count(34.22) == "34"
    assert count(0.587) == "under 1"  # homes are whole; under one is never "0.587"
    assert count(41903.9) == "41,900"
    # The PA near tie: two different records never print the same text.
    assert num(4573) == "4,570" and num(4636) == "4,640"


def test_numbers_in_skips_words_and_hashes():
    text = "P10 of B25031 is 1,234.50 in 2027-2031; hash 4f2f5804b2d and 9.9% ok"
    assert numbers_in(text) == ["1234.5", "2027", "2031", "9.9"]


def test_uncited_catches_a_typed_number():
    cites = [{"shown": "8,000"}]
    assert uncited("about 8,000 homes", cites) == []
    assert uncited("about 8,000 homes, or 12% more", cites) == ["12"]


# ---------------------------------------------------------------- golden text on Testland


def test_golden_sentence_on_testland(explained):
    """Golden text.

    Updated with the outcome contract: the pre-stated bias-correction rule
    (assumptions/backtest.yaml) dropped Testland's P50 pool-ratio correction out of
    time, so the baseline is the rule's own projection and the fee and parking
    reforms, which act on baseline permits, move with it. Updated again when the
    contest's ranges began to use earlier origins only and size classes as they
    stood at each origin: the out-of-time pools moved Testland's baseline. Updated
    again when the ADU headline moved to the permit survey's scope (detached ADUs
    only, like the baseline) and the fee and parking totals began to follow their
    start delay and ramp. The numbers now come from the fixture's own records,
    written by the one display rule, so only the words are golden.
    """
    assert explained["headline"]["sentence"]["text"] == _golden_headline(explained)


def _golden_headline(explained):
    nums = {n["key"]: n for n in explained["headline"]["numbers"]}
    b, a, p = nums["baseline"], nums["added"], nums["pct_change"]
    return (
        f"Over 2027\u20132031, Testland would likely permit between {num(a['p10'])} and "
        f"{num(a['p90'])} more homes ({num(p['p10'])}\u2013{num(p['p90'])}%) with accessory "
        "dwelling units (ADUs) allowed, development fees cut in half and parking minimums "
        f"removed, on top of a baseline of {num(b['p10'])}\u2013{num(b['p90'])} homes "
        "expected under current law."
    )


def test_golden_verdicts_on_testland(explained):
    """Golden verdicts.

    The ADU share rose from 2.1% to 2.5% when the bias-correction rule dropped the
    baseline's P50 correction (a smaller baseline, the same ADU permits), and
    fell to 2.4% when the contest's ranges began to use earlier origins only. It
    fell to 1.4% when the ADU headline moved to the permit survey's scope (detached
    ADUs only); the fee cut fell below 5% when its total began to follow its ramp.
    """
    words = {k: v["word"] for k, v in explained["verdicts"].items()}
    assert words == {"adu": "Adds some", "fees": "Adds some", "parking": "Adds some"}
    adu = explained["verdicts"]["adu"]
    mid = num(adu["pct_p50"])
    rule = (
        f"Middle estimate: {mid}% more homes than the baseline. “Adds some” means 1% to under 5%."
    )
    pair = adu["pair"]
    assert adu["why"]["text"] == (f"{rule} {pair['text']}" if pair else rule)


def test_testland_overlapping_pair_at_88_percent_is_not_a_near_tie(result, explained):
    """Testland's leading pair overlaps, but the leader adds more in most draws: plain words."""
    from visionhousing.explain import payload as pl

    pair = pl.leading_pair(result)
    a, b = (result.reforms[k].added for k in pair)
    assert a.p10 <= b.p90 and b.p10 <= a.p90  # the fixture's leading pair overlaps
    tie = pl.near_tie(result)
    assert tie is not None and (tie["higher"], tie["lower"]) == pair
    share = float(
        (result.reforms[pair[0]].state_draws > result.reforms[pair[1]].state_draws).mean()
    )
    assert tie["share"] == share and share > pl.near_tie_band()[1]  # 88%: outside the band
    assert tie["near_tie"] is False
    text = tie["text"]["text"]
    assert "too close to call" not in text.lower() and "ahead" not in text.lower()
    assert text.endswith("; the likely ranges overlap.")
    assert "of the modeled draws" in text and "Monte Carlo standard error" in text
    for k, v in explained["verdicts"].items():
        assert v["near_tie"] is None
        assert pl.NEAR_TIE_WORDS not in v["why"]["text"]
        if k in pair:
            assert v["pair"] == tie["text"] and v["why"]["text"].endswith(text)
        else:
            assert v["pair"] is None


def _stand_in(share_hi_wins: float, n: int = 1000):
    """Two overlapping reforms whose paired draws give the first-listed leader that share."""
    from types import SimpleNamespace

    import numpy as np

    wins = round(share_hi_wins * n)
    lead = np.full(n, 100.0)
    other = np.where(np.arange(n) < wins, 90.0, 110.0)

    def one(p50, draws):
        return SimpleNamespace(
            added=SimpleNamespace(p10=80.0, p50=p50, p90=120.0), shown=True,
            title="Reform", state_draws=draws,
        )  # fmt: skip

    return SimpleNamespace(reforms={"a": one(101.0, lead), "b": one(99.0, other)})


def test_pa_like_pair_at_51_percent_is_a_near_tie():
    """The PA fees-vs-ADU case: overlapping ranges, 51% of draws: too close to call."""
    from visionhousing.explain import payload as pl

    tie = pl.near_tie(_stand_in(0.51))
    assert tie["share"] == 0.51 and tie["near_tie"] is True
    assert tie["text"]["text"].startswith(pl.NEAR_TIE_WORDS + ":")
    assert "51% of the modeled draws" in tie["text"]["text"]
    assert "ahead" not in tie["text"]["text"].lower()


def test_near_tie_band_edges():
    """The band comes from assumptions/decision.yaml and includes its edges."""
    from visionhousing.explain import payload as pl

    low, high = pl.near_tie_band()
    assert (low, high) == (0.40, 0.60)
    assert pl.in_near_tie_band(low) and pl.in_near_tie_band(high)
    assert not pl.in_near_tie_band(high + 1e-9) and not pl.in_near_tie_band(low - 1e-9)
    assert pl.near_tie(_stand_in(0.60))["near_tie"] is True
    assert pl.near_tie(_stand_in(0.601))["near_tie"] is False
    assert pl.near_tie(_stand_in(0.40))["near_tie"] is True


def test_near_tie_band_is_checked(tmp_path):
    from visionhousing.explain import payload as pl

    bad = tmp_path / "decision.yaml"
    bad.write_text("near_tie_share: [0.6, 0.7]\n", encoding="utf-8")
    with pytest.raises(ValueError):
        pl.near_tie_band(bad)


def test_no_pair_sentence_when_the_ranges_are_apart():
    """Separate likely ranges: no pair sentence at all (checked on a stand-in result)."""
    from types import SimpleNamespace

    from visionhousing.explain import payload as pl

    def one(p10, p50, p90):
        return SimpleNamespace(
            added=SimpleNamespace(p10=p10, p50=p50, p90=p90), shown=True, title="x",
            state_draws=[p50],
        )  # fmt: skip

    far = SimpleNamespace(reforms={"a": one(10, 20, 30), "b": one(40, 50, 60)})
    assert pl.near_tie(far) is None
    near = SimpleNamespace(reforms={"a": one(10, 20, 45), "b": one(40, 50, 60)})
    assert pl.near_tie(near)["higher"] == "b"


def test_three_numbers_are_the_engine_ranges(result, explained):
    numbers = {n["key"]: n for n in explained["headline"]["numbers"]}
    assert list(numbers) == ["baseline", "added", "pct_change"]
    assert numbers["baseline"]["p50"] == result.baseline.p50
    assert numbers["added"]["p10"] == result.package.combined.p10
    assert numbers["pct_change"]["p90"] == result.package.pct_change.p90


def test_baseline_only_sentence():
    e = explain(run("TL", [], seed=0))
    assert e["headline"]["sentence"]["text"].startswith("Over 2027\u20132031, Testland would")
    assert "under current law." in e["headline"]["sentence"]["text"]
    assert e["verdicts"] == {} and e["waterfall"] is None


# ---------------------------------------------------------------- the must-cite check


def test_every_number_in_every_text_is_in_the_result(result, explained):
    texts = list(cited_texts(explained))
    assert len(texts) > 50
    assert check_cites(texts, make_resolver(result, explained)) > 100


def test_every_slide_number_is_in_the_result(result, explained):
    get = make_resolver(result, explained)
    check_cites(list(cited_texts(explained["slides"])), get)
    for s in explained["slides"]:
        items = [] if s["chart"] is None else s["chart"]["items"]
        if s["big"]:
            items = [*items, s["big"]]
        for item in items:
            for f in ("p10", "p50", "p90", "value", "total_low", "total_high"):
                if item.get(f) is not None:
                    assert get(item["ref"], f) == item[f], (s["kind"], item["ref"], f)


def test_the_check_fails_on_a_hand_typed_number(result, explained):
    sentence = dict(explained["headline"]["sentence"])
    first = sentence["text"].split("between ", 1)[1].split(" ", 1)[0]
    sentence["text"] = sentence["text"].replace(first, str(int(first.replace(",", "")) + 37), 1)
    with pytest.raises(AssertionError):
        check_cites([sentence], make_resolver(result, explained))
    bad = json.loads(json.dumps(explained["headline"]["sentence"]))
    bad["cites"][1]["value"] += 1.0
    with pytest.raises(AssertionError):
        check_cites([bad], make_resolver(result, explained))


# ---------------------------------------------------------------- verdicts


def test_verdict_word_thresholds():
    assert verdict_word(6.0, 5, 1) == "Adds a lot"
    assert verdict_word(5.0, 5, 1) == "Adds a lot"
    assert verdict_word(4.99, 5, 1) == "Adds some"
    assert verdict_word(1.0, 5, 1) == "Adds some"
    assert verdict_word(0.5, 5, 1) == "Little effect"
    assert verdict_word(8.0, 5, 1, overlap_share=0.6, overlap_limit=0.5) == "Overlaps"
    assert verdict_word(8.0, 5, 1, overlap_share=0.4, overlap_limit=0.5) == "Adds a lot"
    assert set(VERDICT_WORDS) == {"Adds a lot", "Adds some", "Little effect", "Overlaps"}


def test_verdict_thresholds_live_in_the_ledger(result):
    led = result.draws_obj.ledger
    for pid in ("explain.verdict_a_lot_pct", "explain.verdict_some_pct"):
        assert led[pid].kind == "judgement" and led[pid].shape == "fixed"
    moved = explain(
        run("TL", REFORMS, overrides={"explain.verdict_a_lot_pct": 1.2}, seed=0),
        with_drivers=False,
        numbers=False,
    )
    assert moved["verdicts"]["adu"]["word"] == "Adds a lot"


# ---------------------------------------------------------------- funnels, drivers, waterfall


def test_funnels_follow_the_engine_steps(result, explained):
    for k, o in result.reforms.items():
        f = explained["funnels"][k]
        extra = 1 if f["central_only"] else 0
        assert len(f["steps"]) == len(o.steps) + extra
        for step, rec in zip(f["steps"], o.steps, strict=False):
            assert step["formula"] == rec.formula
            assert step["meaning"]["text"] != w.step_meaning("unknown step")
        if f["central_only"]:
            assert f["steps"][-1]["ref"] == f"reform_results.{k}.added"
            assert f["steps"][-1]["p50"] == o.added.p50


def test_every_known_step_has_a_meaning_without_figures():
    for prefix, meaning in w.STEP_MEANINGS:
        assert not any(ch.isdigit() for ch in prefix + meaning), prefix
    r = run("TL", ["missing_middle", "pa_hb2186"], seed=0)
    for o in r.reforms.values():
        for s in o.steps:
            assert w.step_meaning(s.name) != w.step_meaning("unknown step"), s.name


def test_drivers_are_the_sensitivity_top_five(result, explained):
    for k in REFORMS:
        top = drivers(result, k).top
        items = explained["drivers"][k]["items"]
        assert [i["parameter"] for i in items] == [d.parameter for d in top]
        assert [i["total_high"] for i in items] == [d.total_high for d in top]


def test_waterfall_steps_are_the_package_records(result, explained):
    wf = explained["waterfall"]
    assert [s["kind"] for s in wf["steps"]] == ["start", "minus", "plus", "total"]
    assert wf["steps"][-1]["p50"] == result.package.combined.p50
    assert [p["ref"] for p in wf["parts"]] == [f"reform_results.{k}.added" for k in REFORMS]


# ---------------------------------------------------------------- explain this number


def test_every_record_has_an_explain_payload(result, explained):
    index = record_index(result)
    assert set(explained["numbers"]) == set(index)
    held = {id(r) for r in index.values()}
    assert all(id(r) in held for r in result.records())
    data = result.to_dict()
    for ref, rec in index.items():
        n = explained["numbers"][ref]
        assert Record.model_validate(resolve(data, ref)) == rec
        assert n["formula"] == rec.formula and n["tier"] == rec.tier
        assert [a["id"] for a in n["assumptions"]] == list(rec.assumption_ids)
        for a in n["assumptions"]:
            assert a["label"]
        if rec.is_range:
            assert (n["p10"], n["p50"], n["p90"]) == (rec.p10, rec.p50, rec.p90)
        assert n["tier_label"]


def test_assumption_labels_come_from_the_ledger(result, explained):
    led = result.reforms["adu"].result.ledger
    n = explained["numbers"]["reform_results.adu.added"]
    for a in n["assumptions"]:
        if a["id"] in led:
            assert a["label"] == led[a["id"]].label


# ---------------------------------------------------------------- slides


def test_slides_spec_shape(result, explained):
    slides = explained["slides"]
    kinds = [s["kind"] for s in slides]
    assert kinds[0] == "summary" and kinds[-1] == "limits"
    assert kinds.count("reform") == len(REFORMS) and "package" in kinds and "compare" in kinds
    assert [s["n"] for s in slides] == list(range(1, len(slides) + 1))
    for s in slides:
        assert s["title"]["text"] and s["big"] is not None
        assert s["chart"] is None or s["chart"]["type"] in CHARTS
        assert s["stamp"]["code"] == result.hashes.code
        assert s["stamp"]["data"] == result.hashes.data
        assert s["stamp"]["assumptions"] == result.hashes.assumptions
        assert isinstance(s["sources"], list)
    assert all(s["chart"] is not None for s in slides[:-1])
    assert any(src["id"] == "bps_county_annual" for src in slides[0]["sources"])


# ---------------------------------------------------------------- limits


def test_limits_file_loads_and_extends():
    lim = load_limits()
    for key in ("general", "baseline", "package", "adu", "fees", "parking", "missing_middle"):
        assert lim[key].items, key
    assert lim["pa_hb2186"].items[: len(lim["adu"].items)] == lim["adu"].items


def test_limits_file_refuses_figures(tmp_path: Path):
    bad = tmp_path / "limits.yaml"
    bad.write_text("limits:\n  adu:\n    title: ADUs\n    items: ['Take-up of 1% a year']\n")
    with pytest.raises(LimitsError, match="no figures"):
        load_limits(bad)
    loop = tmp_path / "loop.yaml"
    loop.write_text(
        "limits:\n"
        "  a: {title: A, items: [x], extends: b}\n"
        "  b: {title: B, items: [y], extends: a}\n"
    )
    with pytest.raises(LimitsError, match="circle"):
        load_limits(loop)


# ---------------------------------------------------------------- determinism and words


def test_explanation_is_deterministic(result):
    again = run("TL", REFORMS, seed=0, use_cache=False)
    a = json.dumps(explain(result), allow_nan=False)
    b = json.dumps(explain(again), allow_nan=False)
    assert a == b


def test_wording_helpers():
    assert w.state_name("pa") == "Pennsylvania"
    assert w.join_words(["a", "b", "c"]) == "a, b and c"
    assert w.reform_phrase("pa_hb2186", "Pennsylvania HB 2186: one ADU") == (
        "Pennsylvania HB 2186 passed"
    )
    assert w.step_label("eligible lots (adu: sf_detached)") == "eligible lots"
    assert w.step_scope("eligible lots (adu: sf_detached)") == "adu: sf_detached"


def test_baseline_range_label_names_its_back_test():
    """The baseline count says which back-test it is (state windows, not hold-out or county)."""
    from visionhousing.explain.payload import BACKTEST_WHAT

    for text in ("range (caught 8 of 8 overlapping past windows, about 2 independent)",):
        out = f"range ({BACKTEST_WHAT}, {text[len('range (') :]}"
        assert out.startswith("range (state baseline back-test, caught 8 of 8")
