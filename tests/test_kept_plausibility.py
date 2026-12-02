"""The plausibility card of a default scenario is kept, and the server preloads kept cards.

The card used to run the engine before it looked in its cache, so every ask whose run
had left the memory cache ran the engine again. A default card is now kept as the exact
bytes sent, in memory and in the comparisons disk cache, and read back without a run.
At start the server loads each state and the cards already on disk in the background;
it never computes a card there.
"""

from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest

from tests.asgi_client import AsgiClient
from visionhousing.api import app as app_mod
from visionhousing.api import create_app
from visionhousing.api import intake as intake_mod

API = "/api/v1"


@pytest.fixture
def runs(monkeypatch):
    """Count engine runs the app asks for."""
    made: list = []
    real = app_mod.run

    def counted(*args, **kwargs):
        made.append(args[1] if len(args) > 1 else kwargs.get("reforms"))
        return real(*args, **kwargs)

    monkeypatch.setattr(app_mod, "run", counted)
    return made


def _kept(tmp_path, pattern="plausibility_*.json.gz"):
    return sorted(p.name for p in (tmp_path / "cmp").rglob(pattern))


def test_default_card_is_kept_and_read_back_without_a_run(tmp_path, monkeypatch, runs):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(tmp_path / "cmp"))
    app = create_app(packs_dir=tmp_path / "packs")
    first = AsgiClient(app).get(f"{API}/plausibility/TL?r=fees")
    assert first.status == 200, first.text
    assert len(runs) == 1
    assert _kept(tmp_path) == ["plausibility_fees.json.gz"]
    app.fastapi.state.runner.shutdown()
    fresh = create_app(packs_dir=tmp_path / "packs")  # a restart: memory is empty
    again = AsgiClient(fresh).get(f"{API}/plausibility/TL?r=fees")
    assert again.status == 200 and again.body == first.body
    assert len(runs) == 1  # read from disk, no engine run
    fresh.fastapi.state.runner.shutdown()


def test_kept_bytes_equal_a_fresh_card(tmp_path, monkeypatch):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", "none")
    plain = AsgiClient(create_app(packs_dir=tmp_path / "packs"))
    want = plain.get(f"{API}/plausibility/TL?r=parking").body
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(tmp_path / "cmp"))
    AsgiClient(create_app(packs_dir=tmp_path / "packs")).get(f"{API}/plausibility/TL?r=parking")
    got = AsgiClient(create_app(packs_dir=tmp_path / "packs")).get(
        f"{API}/plausibility/TL?r=parking"
    )
    assert got.body == want


def test_card_without_r_is_kept_under_its_reform_set(tmp_path, monkeypatch, runs):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(tmp_path / "cmp"))
    c = AsgiClient(create_app(packs_dir=tmp_path / "packs"))
    first = c.get(f"{API}/plausibility/TL")
    assert first.status == 200
    names = _kept(tmp_path)
    assert len(names) == 1 and names[0].startswith("plausibility_set_")
    fresh = AsgiClient(create_app(packs_dir=tmp_path / "packs"))
    assert fresh.get(f"{API}/plausibility/TL").body == first.body
    assert len(runs) == 1


def test_other_scenarios_are_computed_and_never_kept(tmp_path, monkeypatch, runs):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(tmp_path / "cmp"))
    for url in (
        f"{API}/plausibility/TL?r=fees&a=fees.fee_cut_share~h",
        f"{API}/plausibility/TL?r=fees&seed=3&draws=200",
        f"{API}/plausibility/TL?r=fees&preset=high",
    ):
        reply = AsgiClient(create_app(packs_dir=tmp_path / "packs")).get(url)
        assert reply.status == 200, reply.text
    assert len(runs) == 3
    assert _kept(tmp_path) == []


def test_changed_files_stamp_is_a_miss(tmp_path, monkeypatch, runs):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(tmp_path / "cmp"))
    AsgiClient(create_app(packs_dir=tmp_path / "packs")).get(f"{API}/plausibility/TL?r=fees")
    monkeypatch.setattr(intake_mod, "stamp", lambda folder: "edited-settings")
    reply = AsgiClient(create_app(packs_dir=tmp_path / "packs")).get(
        f"{API}/plausibility/TL?r=fees"
    )
    assert reply.status == 200
    assert len(runs) == 2
    assert len(_kept(tmp_path)) == 2


def test_warm_keeps_every_card_the_screens_and_export_ask_for(tmp_path, monkeypatch, capsys):
    from visionhousing.validation.plausibility import load_settings

    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(tmp_path / "cmp"))
    assert intake_mod.main(["--state", "TL"]) == 0
    keys = list(load_settings().get("reforms") or {})
    names = _kept(tmp_path)
    assert {f"plausibility_{k}.json.gz" for k in keys} <= set(names)
    assert any(n.startswith("plausibility_set_") for n in names)
    assert len(names) == len(keys) + 1
    assert "plausibility TL" in capsys.readouterr().out
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", "none")
    assert intake_mod.main(["--state", "TL"]) == 1


# ------------------------------------------------------------------ preload


def test_preload_is_off_for_in_memory_apps_and_by_setting(monkeypatch, tmp_path):
    monkeypatch.setenv("VISIONHOUSING_PRELOAD", "0")
    store = SimpleNamespace(packs_dir=tmp_path)
    assert app_mod._preload_order(store) == []
    for code in ("MA", "PA", "OH"):
        (tmp_path / code).mkdir()
    (tmp_path / "PA 2").mkdir()
    monkeypatch.setenv("VISIONHOUSING_PRELOAD", "all")
    assert app_mod._preload_order(store) == ["PA", "MA", "OH"]
    monkeypatch.setenv("VISIONHOUSING_PRELOAD", "tl, vt")
    assert app_mod._preload_order(store) == ["TL", "VT"]


def test_preload_stops_at_the_memory_bound_and_survives_errors(monkeypatch):
    monkeypatch.setenv("VISIONHOUSING_PRELOAD", "AA,BB,CC")
    loaded: list[str] = []

    class Store:
        packs_dir = None

        def get(self, code):
            if code == "AA":
                raise FileNotFoundError("no pack")
            loaded.append(code)
            return SimpleNamespace(state=code)

    seen: list[str] = []
    monkeypatch.setitem(app_mod.LOAD, "rss_limit", 1000)
    sizes = iter([100, 100, 600])
    monkeypatch.setattr(app_mod, "process_rss", lambda: next(sizes))
    app_mod.preload_states(Store(), [lambda ctx: seen.append(ctx.state)], threading.Event())
    assert loaded == ["BB"]  # AA failed and was skipped; CC is past half the limit
    assert seen == ["BB"]
    stop = threading.Event()
    stop.set()
    loaded.clear()
    app_mod.preload_states(Store(), [], stop)
    assert loaded == []


def test_preloaders_read_disk_only_and_never_compute(tmp_path, monkeypatch, runs):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", str(tmp_path / "cmp"))
    monkeypatch.setenv("VISIONHOUSING_PRELOAD", "TL")
    first = create_app(packs_dir=tmp_path / "packs")
    card = AsgiClient(first).get(f"{API}/plausibility/TL?r=fees").body
    assert len(runs) == 1
    before = sorted(p.name for p in (tmp_path / "cmp").rglob("*.json.gz"))
    fresh = create_app(packs_dir=tmp_path / "packs")
    state = fresh.fastapi.state
    app_mod.preload_states(state.contexts, state.preloaders, threading.Event())
    assert len(runs) == 1  # nothing computed: no run, no comparisons part, no table
    assert sorted(p.name for p in (tmp_path / "cmp").rglob("*.json.gz")) == before
    kept = [b for b in _memory_cards(fresh) if b == card]
    assert kept, "the kept card was read into memory"
    assert AsgiClient(fresh).get(f"{API}/plausibility/TL?r=fees").body == card
    assert len(runs) == 1


def _memory_cards(app):
    """The bytes the plausibility route holds in memory (through its preloader's closure)."""
    for fn in app.fastapi.state.preloaders:
        cells = [c.cell_contents for c in (fn.__closure__ or ())]
        for obj in cells:
            if isinstance(obj, intake_mod.KeptPlausibility):
                return list(obj.memory.values())
    return []
