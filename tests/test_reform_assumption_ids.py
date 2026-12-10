"""Every ledger parameter a reform reads is listed in its records' ``assumption_ids``.

Each reform is run with a ledger that notes every parameter whose value (central, low,
high or shape) is read. Every such id must appear in some record of the result (the
headline, a funnel step or another record), so the screen's "where this number comes
from" and the documents can trace it. Runs on Testland (no real pack needed), on
Testland with the Maine and Washington fixture rights blocks (the state-law parking
reach), on the real Maine, Oregon, Washington and North Carolina packs when present,
and on the two state-cap variants (``state_caps: in_reach`` and ``vt_4414``).

An id read only at its central value is still listed when it shapes a number (Vermont's
two service shares set every lot's served share); an id read but then dropped, so that
it shapes no number, is not (the fixed delivered share under ``in_reach``).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from tests.test_place_rights import AS_OF, RECORDS, RIGHTS, RIGHTS_ME
from tests.test_place_rights import tl as tl
from visionhousing.engine import (
    adapters,  # noqa: F401  (registers the reforms)
    extra_adapters,  # noqa: F401
)
from visionhousing.engine import place_rights as ep
from visionhousing.engine.context import load_context
from visionhousing.engine.core import prepare
from visionhousing.engine.registry import REGISTRY
from visionhousing.law import place_rights as lp
from visionhousing.law import state_rights as lr
from visionhousing.ledger import loader
from visionhousing.ledger.loader import ROOT

DRAWS = 40

# Read on every run but used only on a branch that lists them when taken, or read only
# to check that an option is off. Each is listed with why; any other undeclared read fails.
CONDITIONAL = {
    # ADU levers: read only to see that the lever is off (all zero); a lever that is on
    # lists its ids (scenarios.adu_levers).
    "adu.budget_appropriation": "lever on/off check",
    "adu.budget_award_amount": "lever on/off check",
    "adu.financing_program_amount": "lever on/off check",
    "adu.financing_rent_income_share": "lever on/off check",
    "adu.lever_hazard_method": "lever on/off check",
    "adu.timing_tail_pull_share": "lever on/off check",
    # Drawn with the rest; listed only where the fit table has no share (scenarios.adu).
    "adu.fit_share_sf_attached": "fallback fit, listed when used",
    "adu.fit_share_sf_detached": "fallback fit, listed when used",
    "adu.fit_share_two_to_four": "fallback fit, listed when used",
    # Drawn with the rest; listed with the lot-proxy fit or the ADU overlap when used.
    "missing_middle.adu_lot_overlap_share": "listed when the ADU overlap applies",
    "missing_middle.lot_proxy_net_share": "listed with the lot-proxy fit",
    "missing_middle.min_lot_sqft": "listed with the lot-proxy fit",
    "starter.current_min_lot_sqft": "listed with the lot-proxy fit",
    "starter.min_lot_sqft": "listed with the lot-proxy fit",
    # Listed when the pack has no HUD income limits (scenarios.fee_affordability).
    "fee_aff.ami_fallback_ratio": "listed with the fallback income limit",
    # Listed when the capacity is financed, not granted (scenarios.tod_infrastructure).
    "infra.financed_builder_share": "listed with funding=financed",
    # Decides whether the cost-per-home record is shown; listed on it when shown.
    "fees.cost_per_added_min_share": "listed on the ratio record when shown",
}


@contextmanager
def reads() -> Iterator[set[str]]:
    """Ids whose value is read from any ledger inside the block."""
    seen: set[str] = set()
    orig = loader.Ledger.__getitem__
    value = {"central", "low", "high", "shape"}

    class Noted:
        __slots__ = ("_id", "_p")

        def __init__(self, p: Any, pid: str) -> None:
            object.__setattr__(self, "_p", p)
            object.__setattr__(self, "_id", pid)

        def __getattr__(self, name: str) -> Any:
            if name in value:
                seen.add(self._id)
            return getattr(self._p, name)

    loader.Ledger.__getitem__ = lambda self, pid: Noted(orig(self, pid), pid)
    try:
        yield seen
    finally:
        loader.Ledger.__getitem__ = orig


def declared(res: Any) -> set[str]:
    out = set(res.assumption_ids)
    for r in (res.headline, *res.steps, *res.records.values()):
        out |= set(getattr(r, "assumption_ids", ()) or ())
    status = getattr(res, "status", None)
    if isinstance(status, dict):
        out |= set(status.get("ledger_ids") or ())
    return out


def undeclared(context: Any, key: str, options: dict | None = None) -> tuple[list[str], Any]:
    run, draws = prepare(context, draws=DRAWS)
    with reads() as seen:
        res = REGISTRY[key].adapter(run, draws, dict(options or {}))
    return sorted(seen - declared(res) - set(CONDITIONAL)), res


@pytest.mark.parametrize("key", sorted(REGISTRY))
def test_testland_reform_lists_every_parameter_it_reads(key):
    missing, _ = undeclared(load_context("TL"), key)
    assert not missing, f"{key} reads {missing} but no record lists them"


@pytest.mark.parametrize(
    ("rights", "q_id", "more"),
    [
        (
            RIGHTS_ME,
            "parking.me_state_law_delivered_share",
            ("missing_middle.me_growth_share_census_urban", "missing_middle.me_growth_share_rural"),
        ),
        (RIGHTS, "parking.wa_state_law_delivered_share", ()),
    ],
)
def test_state_law_parking_reach_lists_its_inputs(tl, monkeypatch, rights, q_id, more):
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: rights)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: list(RECORDS))
    monkeypatch.setattr(ep, "_as_of", lambda a: AS_OF if a == "run" else a)
    missing, res = undeclared(tl, "parking")
    assert not missing, f"parking reads {missing} but no record lists them"
    assert res.notes[0].startswith("State parking law in force")
    for rid in (q_id, *more, "baseline.first_year"):
        assert rid in res.headline.assumption_ids, rid
        assert rid in res.records["crosscheck_state"].assumption_ids, rid


@pytest.mark.parametrize("state", ["ME", "OR", "WA", "NC"])
def test_real_pack_parking_lists_every_parameter_it_reads(state):
    if not (ROOT / "data" / "packs" / state).is_dir():
        pytest.skip(f"no {state} pack")
    missing, _ = undeclared(load_context(state), "parking")
    assert not missing, f"{state} parking reads {missing} but no record lists them"


DRAFT_NOTE = "Draft inputs (team judgement, wide ranges): "


@pytest.mark.parametrize("key", sorted(REGISTRY))
def test_testland_draft_note_names_every_draft_headline_input(key):
    """Every draft-status id on the headline is named (by label) in the run's draft note.

    Testland has no station-area land columns, so the TOD-type reforms build the land
    from blocks and list the transit rule's draft ids; the note must name them too.
    """
    run, draws = prepare(load_context("TL"), draws=DRAWS)
    res = REGISTRY[key].adapter(run, draws, {})
    ledger = res.ledger
    if res.headline is None or ledger is None:
        pytest.skip(f"{key}: no headline or ledger")
    draft = [i for i in res.headline.assumption_ids if i in ledger and ledger[i].status == "draft"]
    if not draft:
        return
    notes = [n for n in res.notes if n.startswith(DRAFT_NOTE)]
    if not notes:
        pytest.skip(f"{key} writes no draft-inputs note")
    named = set(notes[-1][len(DRAFT_NOTE) :].rstrip(".").split("; "))
    missing = sorted(i for i in draft if ledger[i].label not in named)
    assert not missing, f"{key}: headline lists draft {missing} but the draft note omits them"


RIGHTS_ME_CAP = {
    **RIGHTS_ME,
    "me_application": {
        **RIGHTS_ME["me_application"],
        "parking": {
            **RIGHTS_ME["me_application"]["parking"],
            "cap": {
                "apartment": "parking.max_spaces_per_unit",
                "small": "parking.max_spaces_per_unit",
            },
        },
    },
}


def test_in_reach_cap_variant_lists_the_coverage_inputs(tl, monkeypatch):
    """``state_caps: in_reach`` drops the reach factor; the caps' coverage inputs stay listed."""
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: RIGHTS_ME_CAP)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: list(RECORDS))
    monkeypatch.setattr(ep, "_as_of", lambda a: AS_OF if a == "run" else a)
    monkeypatch.setattr("visionhousing.law.rights.load_rights", lambda *a, **k: RIGHTS_ME_CAP)
    missing, res = undeclared(tl, "parking", {"state_caps": "in_reach"})
    assert "parking_capped_share" in res.records, "the cap variant did not apply"
    # The benchmark reach (with its fixed delivered share) is worked out first and then
    # dropped for the cap: that share shapes no number of this run, so it is not listed.
    missing = [i for i in missing if i != "parking.me_state_law_delivered_share"]
    assert not missing, f"parking (in_reach caps) reads {missing} but no record lists them"
    for rid in (
        "missing_middle.me_growth_share_census_urban",
        "missing_middle.me_growth_share_rural",
        "baseline.first_year",
    ):
        assert rid in res.headline.assumption_ids, rid
        assert rid in res.records["crosscheck_state"].assumption_ids, rid
        assert rid in res.records["parking_capped_share"].assumption_ids, rid
        assert rid in res.records["parking_legal_minimum"].assumption_ids, rid
    # The fixed delivered share is replaced by the cap: it is not read, not listed.
    assert "parking.me_state_law_delivered_share" not in res.headline.assumption_ids


VT_CAP_IDS = (
    "missing_middle.floor_water_share_in_sewer_area",
    "missing_middle.floor_served_share_no_sewer_record",
)
"""The two service shares Vermont's cap reads (``vt_parking_cap.service_share`` in
``assumptions/law/statutory_rights.yaml``), at their central values only."""


def _vt_cap_rights(state: str) -> dict[str, Any]:
    """The real rights file with Vermont's § 4414(4) cap block also read for ``state``."""
    from visionhousing.law.rights import load_rights

    rights = load_rights()
    return {**rights, "vt_parking_cap": {**rights["vt_parking_cap"], "states": [state]}}


def _vt_cap_checks(res: Any, missing: list[str]) -> None:
    assert "parking_capped_share" in res.records, "the cap variant did not apply"
    assert not missing, f"parking (vt_4414 caps) reads {missing} but no record lists them"
    # Read at central values only, but they set every lot's served share, so they shape
    # every capped number: listed on the headline, the cross-check and the cap records.
    for rid in VT_CAP_IDS:
        assert rid in res.headline.assumption_ids, rid
        assert rid in res.records["crosscheck_state"].assumption_ids, rid
        for name in ("parking_capped_share", "parking_capped_share_0", "parking_legal_minimum"):
            assert rid in res.records[name].assumption_ids, (name, rid)
    draft = next(n for n in res.notes if n.startswith(DRAFT_NOTE))
    for rid in VT_CAP_IDS:
        assert res.ledger[rid].label in draft, rid


def test_vt_cap_variant_lists_the_service_shares(monkeypatch):
    """``state_caps: vt_4414`` on Testland (the cap block read for TL): both shares listed."""
    rights = _vt_cap_rights("TL")
    monkeypatch.setattr("visionhousing.law.rights.load_rights", lambda *a, **k: rights)
    missing, res = undeclared(load_context("TL"), "parking", {"state_caps": "vt_4414"})
    _vt_cap_checks(res, missing)


def test_real_vt_pack_cap_variant_lists_the_service_shares():
    if not (ROOT / "data" / "packs" / "VT").is_dir():
        pytest.skip("no VT pack")
    missing, res = undeclared(load_context("VT"), "parking", {"state_caps": "vt_4414"})
    _vt_cap_checks(res, missing)
    # The benchmark (no cap) does not read them, so it does not list them.
    _, bench = undeclared(load_context("VT"), "parking")
    assert not set(VT_CAP_IDS) & set(bench.headline.assumption_ids)
