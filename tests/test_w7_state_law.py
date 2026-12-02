"""State law of Oregon, Washington and Maine: the files, the records, the rights blocks, the wiring.

What is checked (no network; the shipped files only):

- Each state file loads, lists provisions filed under its own state, cites registered
  sources only, and keeps its dated records in ONE place (the timeline; ``records: []``).
- The timeline holds the drafts' records (one per provision version), all verified on
  2026-12-01, and each statutory_rights version is keyed by a record of the same provision.
- The application blocks name real provisions, ledger entries and place-group keys; every
  missing-middle level and Maine service class resolves to a number in the statute's terms;
  Washington's county groups name each of its 39 counties once.
- Registry completeness: every source id the three states' law files, records, rights
  blocks and evidence name is in the registry.
- The evidence corrections: Washington's 30,000 parking exemption is for cities only, and
  Maine's LD 1829 applies to every municipality from 2027-07-01 (the 2026 tier was struck).
- Wiring: the baseline card, the static budgets, the context budget and the Ask box know the
  three states; the shipped benchmarks of the other states read no new row.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml

from visionhousing.data.registry import load_registry
from visionhousing.law import place_rights as lp
from visionhousing.law import rights as law_rights
from visionhousing.law import states
from visionhousing.law import timeline as tl

ROOT = Path(__file__).resolve().parents[1]
NEW = {"OR": "41", "WA": "53", "ME": "23"}
REFORMS = {"adu", "missing_middle", "tod", "parking", "fees", "multifamily"}
REGISTRY_IDS = {"or_statutes", "or_admin_rules", "wa_rcw", "wa_session_laws", "me_statutes"}
RECORDS = {
    "OR": 6,
    "WA": 13,
    "ME": 8,
}
VERIFIED = date(2026, 12, 1)


def _file(state: str) -> dict:
    data = states.load_state_file(state)
    assert data is not None, state
    return data


@pytest.fixture(scope="module")
def rights():
    return law_rights.load_rights()


@pytest.fixture(scope="module")
def registry():
    return load_registry()


# ---------------------------------------------------------------- state files and records


@pytest.mark.parametrize("state", sorted(NEW))
def test_each_state_file_loads_and_cites_registered_sources(state, registry):
    data = _file(state)
    assert data["state"] == state and data["version"] == 1
    assert data["records"] == []  # the records live in the timeline only
    ids = [p["provision_id"] for p in data["provisions"]]
    assert len(ids) == len(set(ids)) and all(i.startswith(f"{state.lower()}_") for i in ids)
    for p in data["provisions"]:
        assert p["reform"] in REFORMS, p["provision_id"]
        assert p["source_id"] in registry, p["provision_id"]
        assert str(p["checked_on"]) == "2026-12-01", p["provision_id"]
        assert p["summary_own_words"].strip() and p["benchmark_gap"].strip()
        assert p["url"].startswith("https://")
    for d in data["documents"]:
        assert d["source_id"] in registry, d["doc_id"]
    for item in data.get("non_benchmark_enacted") or ():
        assert item["source_id"] in registry and item["summary_own_words"].strip()
    for bill in data.get("bills_not_enacted") or ():
        assert bill["status"] in {"pending", "lapsed", "died", "failed", "vetoed"}, bill


@pytest.mark.parametrize("state", sorted(NEW))
def test_records_are_in_the_timeline_once_verified_and_dated(state):
    recs = [r for r in tl.load_timeline() if r.jurisdiction == state]
    assert len(recs) == RECORDS[state]
    assert len({r.record_id for r in recs}) == len(recs)
    for r in recs:
        assert r.record_id.startswith(f"{state.lower()}_")
        assert r.review == "verified" and r.verified_on == VERIFIED, r.record_id
        assert r.start is not None and r.sources and r.citation, r.record_id
    assert sorted(r.record_id for r in states.state_records(state, NEW[state])) == sorted(
        r.record_id for r in recs
    )


@pytest.mark.parametrize("state", sorted(NEW))
def test_every_rights_version_is_a_record_of_the_same_provision(state, rights):
    by_id = {r.record_id: r for r in tl.load_timeline()}
    provs = {pid: s for pid, s in rights["provisions"].items() if s["state"] == state}
    assert provs
    for pid, spec in provs.items():
        for vid in spec.get("versions") or {}:
            rec = by_id[vid]
            assert rec.provision_id == pid and rec.housing_type == spec["housing_type"], vid
            assert rec.status == "legally_effective", vid


def test_records_switch_on_and_off_on_the_statutes_dates():
    recs = tl.load_timeline()

    def status(state, htype, on):
        return tl.eligibility_status(
            [r for r in recs if r.jurisdiction == state], state=state, housing_type=htype, on=on,
            as_of=VERIFIED,
        )  # fmt: skip

    assert status("OR", "missing_middle", date(2026, 12, 31)).record_id == (
        "or_hb2001_2019_middle_effective"
    )
    assert status("OR", "missing_middle", date(2027, 1, 1)).record_id == (
        "or_hb2138_2025_middle_effective"
    )
    assert status("ME", "adu", date(2027, 6, 30)).record_id == "me_4364b_adu_effective"
    assert status("ME", "adu", date(2027, 7, 1)).record_id == "me_4364b_adu_2027_effective"
    assert not status("ME", "parking", date(2027, 6, 30)).in_force
    assert status("ME", "parking", date(2027, 7, 1)).in_force
    # not known on the shipped as-of date: verified a day later
    early = tl.eligibility_status(
        [r for r in recs if r.jurisdiction == "WA"], state="WA", housing_type="adu",
        on=date(2027, 7, 1), as_of=date(2026, 11, 30),
    )  # fmt: skip
    assert not early.in_force


# ---------------------------------------------------------------- application blocks


@pytest.mark.parametrize("state", sorted(NEW))
def test_application_blocks_name_real_provisions_entries_and_groups(state, rights):
    from visionhousing.ledger.loader import load_ledger

    ledger = load_ledger()
    app = lp.application(state, rights)
    assert app is not None and app["key"] == f"{state.lower()}_application"
    groups = app.get("place_groups") or {}
    for name, spec in groups.items():
        assert set(spec) <= lp.GROUP_KEYS, name
    for key in ("adu", "missing_middle", "parking", "tod"):
        part = app.get(key)
        if not part:
            continue
        spec = rights["provisions"][part["provision"]]
        assert spec["state"] == state
        for area in [*(part.get("areas") or ()), *(part.get("levels") or ())]:
            for g in area["groups"]:
                assert g in groups or g in lp.TRACT_GROUPS, (key, g)
        for k in ("reach", "delivered"):
            if k in part:
                assert part[k]["param"] in ledger, part[k]["param"]
        for lv in part.get("levels") or ():
            for vid in spec["versions"]:
                assert int(lp.term(rights, part["provision"], vid, lv["units"]["term"])) >= 2
        for vid, classes in (part.get("service_units") or {}).items():
            for path in classes.values():
                assert int(lp.term(rights, part["provision"], vid, path)) >= 2
    if "growth_area_stand_in" in app:
        for k in ("in_urban", "in_rural"):
            assert app["growth_area_stand_in"][k] in ledger


def test_washington_county_groups_name_each_county_once(rights):
    app = lp.application("WA", rights)
    names = [n for g in app["county_groups"].values() for n in g["counties"]]
    assert len(names) == len(set(names)) == 39
    dues = {g: str(v["due"]) for g, v in app["county_groups"].items()}
    assert dues == {"a": "2024-12-31", "b": "2025-12-31", "c": "2026-12-31", "d": "2027-06-30"}


def test_only_north_carolina_and_the_new_states_have_rights_applied_per_tract(rights):
    from visionhousing.law.state_rights import application, application_states

    assert application_states(rights) == ("ME", "NC", "OR", "WA")
    for st in ("PA", "VT", "MA", "WY", "OH", "MI", "TL"):
        assert lp.application(st, rights) is None and application(st, rights) is None
    assert rights["nc_application"]["states"] == ["NC"]


# ---------------------------------------------------------------- registry completeness


def _evidence(state: str) -> dict:
    path = ROOT / "assumptions" / "evidence" / "states" / f"{state.lower()}.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_every_source_the_new_law_names_is_registered(registry, rights):
    assert set(registry) >= REGISTRY_IDS
    named = set()
    for st in NEW:
        data = _file(st)
        named |= {d["source_id"] for d in data["documents"]}
        named |= {p["source_id"] for p in data["provisions"]}
        named |= {r.source_id for r in tl.load_timeline() if r.jurisdiction == st}
    from visionhousing.engine.place_rights import PLACE_SOURCES

    named |= set(PLACE_SOURCES)
    missing = sorted(s for s in named if s and s not in registry)
    assert not missing, missing
    for sid in REGISTRY_IDS:
        entry = registry[sid]
        assert entry.terms_url.startswith("https://") and entry.checked_on


@pytest.mark.parametrize("state", sorted(NEW))
def test_evidence_files_load_and_stay_context_only(state):
    from visionhousing.evidence.schema import ComparisonRecord

    data = _evidence(state)
    recs = [ComparisonRecord(**r) for r in data["records"]]
    assert recs and all(r.state == state for r in recs)
    assert len({r.id for r in recs}) == len(recs)


def test_evidence_corrections_wa_parking_exemption_and_me_ld1829():
    wa = {r["id"]: r for r in _evidence("WA")["records"]}
    text = yaml.safe_dump(wa, sort_keys=False)
    assert "Cities and code cities of 30,000 people or fewer" in text
    assert "Cities and counties of 30,000 people or fewer" not in text
    me = {r["id"]: r for r in _evidence("ME")["records"]}
    dates = [str(d["date"]) for d in me["me.pl2025_c385_ld1829"]["effective_dates"]]
    assert dates == ["2025-09-24", "2027-07-01"]  # the 2026 tier was struck by c. 733 s. 25


# ---------------------------------------------------------------- wiring


def test_the_new_states_are_wired_like_ohio_north_carolina_and_michigan():
    from visionhousing import export_static as es
    from visionhousing.baseline.card import STATE_FIPS

    assert {k: STATE_FIPS[k] for k in NEW} == NEW
    for st in NEW:
        assert es.state_budget_for(st) == 24
    assert es.SIZE_LIMIT_BYTES == 192 * 2**20 and es.GZIP_LIMIT_BYTES == 30 * 2**20
    card = yaml.safe_load((ROOT / "assumptions/baseline_card.yaml").read_text(encoding="utf-8"))
    assert set(NEW) <= set(card["baseline_card"]["states"])
    assert set(NEW) <= set(card["baseline_card"]["reconcile"])
    ctx = yaml.safe_load((ROOT / "assumptions/context/settings.yaml").read_text(encoding="utf-8"))
    assert ctx["static_budget_gzip_bytes"] == 1_150_000
    words = yaml.safe_load((ROOT / "assumptions/answers.yaml").read_text(encoding="utf-8"))
    assert set(NEW) <= set(words["states"])


def test_old_states_read_no_new_row(rights):
    """The readers of the rights and the timeline give the old states what they gave before."""
    for st in ("PA", "VT", "MA", "WY", "OH", "NC", "MI"):
        assert not [r for r in tl.load_timeline() if r.jurisdiction == st and r.record_id[:3] in (
            "or_", "wa_", "me_")]  # fmt: skip
    for pid, spec in rights["provisions"].items():
        if pid.startswith(("or_", "wa_", "me_")):
            assert spec["state"] in NEW, pid
