"""HMDA loan counts for the state context layer: counting, pooling, withholding and fetching.

Two kinds of input:

- ``tests/fixtures/context_hmda/``: real public HMDA rows (public domain) for two
  small Vermont counties in 2025, cut down to the columns the count reads, with the
  publisher's own per-county totals for the same filters, recorded by
  ``python -m visionhousing.context.indicators.hmda record-fixture``.
- small made-up count tables and extracts below, so every pooled, withheld and
  unlocated case can be worked out by hand.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import urllib.error
import urllib.parse
from collections import Counter
from pathlib import Path

import pytest
import yaml

from visionhousing.context import build as ctx_build
from visionhousing.context.build import BuildInputs
from visionhousing.context.indicators import hmda
from visionhousing.context.schema import REGISTRY_PATH, check_row, load_registry, load_settings
from visionhousing.context.store import read_table
from visionhousing.context.wording import banned_hits
from visionhousing.data.http import DiskSpaceError, FetchError, HttpClient

FIXTURE = Path(__file__).parent / "fixtures" / "context_hmda"
HEAD = (
    "activity_year,state_code,county_code,census_tract,action_taken,loan_purpose,"
    "lien_status,occupancy_type,total_units,applicant_sex,applicant_age"
)


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines(keepends=True)


def _csv(rows: list[str]) -> list[str]:
    return [HEAD + "\n", *(r + "\n" for r in rows)]


# --------------------------------------------------------------------------- recorded rows


DECIDED = FIXTURE / "VT_2025_decided.csv"


def test_recorded_rows_match_the_publisher_totals_by_county():
    totals = json.loads((FIXTURE / "VT_2025_publisher_counts.json").read_text())
    counts = hmda.count_rows(_lines(DECIDED))
    by_county: Counter[str] = Counter()
    for (county, _tract), c in counts.items():
        by_county[county] += c["rows"]
    assert dict(by_county) == {k: sum(v.values()) for k, v in totals.items()}


def test_recorded_rows_counted_as_a_plain_reading_of_the_filters():
    rows = list(csv.DictReader(_lines(DECIDED)))
    total = sum(hmda.count_rows(_lines(DECIDED)).values(), Counter())
    units = [r for r in rows if r["total_units"] in ("1", "2", "3", "4")]
    bought = [
        r for r in units
        if (r["loan_purpose"], r["action_taken"], r["lien_status"]) == ("1", "1", "1")
    ]  # fmt: skip
    assert total["purchase_loans"] == len(bought)
    assert total["purchase_investment"] == sum(r["occupancy_type"] == "3" for r in bought)
    assert total["purchase_second_home"] == sum(r["occupancy_type"] == "2" for r in bought)
    entity = [r for r in bought if (r["applicant_sex"], r["applicant_age"]) == ("4", "8888")]
    assert total["purchase_entity"] == len(entity)
    assert total["purchase_investment"] > 0 and total["purchase_second_home"] > 0
    own = [r for r in units if r["loan_purpose"] == "2" and r["occupancy_type"] == "1"]
    assert total["improvement_denied"] == sum(r["action_taken"] == "3" for r in own)
    assert total["improvement_originated"] == sum(r["action_taken"] == "1" for r in own)
    assert total["improvement_denied"] > 0


# --------------------------------------------------------------------------- counting rules


def test_count_rules_on_made_up_rows():
    rows = _csv(
        [
            "2025,VT,50001,50001960100,1,1,1,3,1,1,35-44",  # investment
            "2025,VT,50001,50001960100,1,1,1,2,2,4,8888",  # second home, entity
            "2025,VT,50001,50001960100,1,1,2,3,1,1,35-44",  # subordinate lien: out
            "2025,VT,50001,50001960100,1,1,1,3,5-24,1,35-44",  # five or more units: out
            "2025,VT,50001,50001960100,3,1,1,3,1,1,35-44",  # denied purchase: out
            "2025,VT,50001,50001960100,1,31,1,3,1,1,35-44",  # refinance: out
            "2025,VT,NA,NA,1,1,1,1,1,2,45-54",  # no county: state only
            "2025,VT,50001,NA,1,1,1,1,1,2,45-54",  # county, no tract
            "2025,VT,50001,50003960100,1,1,1,1,1,2,45-54",  # tract outside its county
        ]
    )
    counts = hmda.count_rows(rows)
    tract = counts[("50001", "50001960100")]
    assert tract["rows"] == 6
    assert tract["purchase_loans"] == 2
    assert (tract["purchase_investment"], tract["purchase_second_home"]) == (1, 1)
    assert tract["purchase_entity"] == 1
    assert counts[("", "")]["purchase_loans"] == 1
    assert counts[("50001", "")]["purchase_loans"] == 2
    s = hmda.summary(counts)
    assert s["purchase_loans"] == 5
    assert s["purchase_loans_county_located_share"] == pytest.approx(4 / 5)
    assert s["purchase_loans_tract_located_share"] == pytest.approx(2 / 5)


def test_home_improvement_counts_only_main_homes_and_decisions():
    rows = _csv(
        [
            "2025,VT,50001,50001960100,1,2,2,1,1,1,35-44",
            "2025,VT,50001,50001960100,2,2,1,1,1,1,35-44",
            "2025,VT,50001,50001960100,3,2,2,1,1,1,35-44",
            "2025,VT,50001,50001960100,3,2,2,3,1,1,35-44",  # investment property: out
            "2025,VT,50001,50001960100,4,2,2,1,1,1,35-44",  # withdrawn: not a decision
        ]
    )
    c = hmda.count_rows(rows)[("50001", "50001960100")]
    assert c["rows"] == 5
    decided = (c["improvement_originated"], c["improvement_approved"], c["improvement_denied"])
    assert decided == (1, 1, 1)
    assert c["purchase_loans"] == 0


def test_missing_column_is_refused():
    with pytest.raises(ValueError, match="missing columns"):
        hmda.count_rows(["county_code,census_tract\n"])


def test_counts_round_trip(tmp_path):
    counts = hmda.count_rows(_lines(DECIDED))
    path = tmp_path / "VT_counts.csv"
    hmda.write_counts(path, counts)
    back = hmda.read_counts(path)
    assert {k: +v for k, v in back.items()} == {k: +v for k, v in counts.items()}


# --------------------------------------------------------------------------- building


def _counts(**fields: int) -> Counter[str]:
    return Counter(fields)


def _save(raw: Path, state: str, year: int, table: dict) -> None:
    hmda.write_counts(raw / "hmda" / str(year) / f"{state}_counts.csv", table)


def _acs(raw: Path, fips: str, level: str, owners: dict[str, int]) -> None:
    rows = [["GEO_ID", "B25003_002E", "B25003_002M"]]
    prefix = {"state": "0400000US", "county": "0500000US", "tract": "1400000US"}[level]
    rows += [[prefix + g, str(v), "10"] for g, v in owners.items()]
    path = raw / "context_acs" / "2024" / f"{fips}_{level}_1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows), encoding="utf-8")


def _registry(tmp_path: Path) -> Path:
    data = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))
    data["indicators"] = [e for e in data["indicators"] if e["id"].startswith("hmda_")]
    path = tmp_path / "indicators.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


BIG = "50001"  # many loans each year: one-year window
SMALL = "50003"  # few loans: pooled
BIG_TRACT = "50001960100"


def _made_up_state(raw: Path) -> None:
    for year in range(2018, 2026):
        big = _counts(
            rows=90,
            purchase_loans=50,
            purchase_investment=5 + (year - 2018),
            purchase_second_home=2,
            purchase_entity=1,
            improvement_originated=20,
            improvement_approved=2,
            improvement_denied=8,
        )
        small = _counts(
            rows=8,
            purchase_loans=6,
            purchase_investment=3,
            improvement_originated=1,
            improvement_denied=1,
        )
        _save(
            raw,
            "VT",
            year,
            {
                (BIG, BIG_TRACT): big,
                (SMALL, "50003960100"): small,
                ("", ""): _counts(rows=4, purchase_loans=4),
                ("50999", "50999000100"): _counts(rows=1),  # not a 2020 county
            },
        )
    _acs(raw, "50", "county", {BIG: 4000, SMALL: 100})
    _acs(raw, "50", "tract", {BIG_TRACT: 4000, "50003960100": 100})
    _acs(raw, "us", "state", {"50": 4100})


def _inputs(tmp_path: Path, state: str = "VT") -> BuildInputs:
    reg = load_registry(_registry(tmp_path))
    return BuildInputs(state, tmp_path / "raw", None, load_settings(), reg)


def _by(rows, ident, geoid):
    return [r for r in rows if r["indicator"] == ident and r["geoid"] == geoid]


def test_build_shares_pooling_and_tract_vintages(tmp_path):
    _made_up_state(tmp_path / "raw")
    inputs = _inputs(tmp_path)
    out = hmda.build(inputs, hmda.INDICATORS)
    (big,) = _by(out.county, "hmda_investment_purchase_share", BIG)
    assert (big["period"], big["window"], big["n"]) == ("2025", 1, 50)
    assert big["value"] == pytest.approx(12 / 50)
    assert big["thin"] == 0
    (small,) = _by(out.county, "hmda_investment_purchase_share", SMALL)
    # 6 loans a year: 1, 2, 3 years stay under 30; 5 years reach 30.
    assert (small["period"], small["window"], small["n"]) == ("2021-2025", 5, 30)
    assert small["value"] == pytest.approx(0.5)
    # Tracts pool 2022 onward only, even for the 5-year window.
    (tract,) = _by(out.tract, "hmda_investment_purchase_share", "50003960100")
    assert tract["period"] == "2022-2025" and tract["window"] == 4 and tract["n"] == 24
    assert tract["thin"] == 1
    # The unlocated rows, and a code that is not a 2020 county, never reach a county.
    assert {r["geoid"] for r in out.county} == {BIG, SMALL}
    assert {r["geoid"] for r in out.tract} == {BIG_TRACT, "50003960100"}
    (rate,) = _by(out.county, "hmda_home_improvement_loans_per_1000_owner_homes", BIG)
    assert rate["value"] == pytest.approx(1000 * 20 / 4000)
    assert rate["source_ids"] == "cfpb_hmda_lar;acs5_context_2024"
    (denial,) = _by(out.county, "hmda_home_improvement_denial_rate", BIG)
    assert denial["value"] == pytest.approx(8 / 30)
    for level in ("county", "tract"):
        for r in getattr(out, level):
            check_row({**r, "level": level}, inputs.indicator(r["indicator"]))


def test_state_rows_include_unlocated_loans(tmp_path):
    _made_up_state(tmp_path / "raw")
    out = hmda.build(_inputs(tmp_path, "US"), hmda.INDICATORS)
    (loans,) = _by(out.state, "hmda_purchase_loans", "50")
    assert loans["value"] == 50 + 6 + 4
    (share,) = _by(out.state, "hmda_investment_purchase_share", "50")
    assert share["value"] == pytest.approx((12 + 3) / 60)


def test_full_build_withholds_small_counts_and_fits_the_budget(tmp_path):
    _made_up_state(tmp_path / "raw")
    manifest = ctx_build.build(
        "VT", raw=tmp_path / "raw", root=tmp_path / "out", registry_path=_registry(tmp_path)
    )
    assert manifest["missing"] == []
    rows = read_table(tmp_path / "out" / "VT" / "context_county.csv.gz")
    small_loans = [
        r for r in rows if r["indicator"] == "hmda_purchase_loans" and r["geoid"] == SMALL
    ]
    assert small_loans[0]["value_state"] == "suppressed"
    assert small_loans[0]["value"] in (None, "")
    # The small county's home-improvement rate is built from 5 loans at most: withheld.
    rate = [
        r
        for r in rows
        if r["indicator"] == "hmda_home_improvement_loans_per_1000_owner_homes"
        and r["geoid"] == SMALL
    ]
    assert rate[0]["value_state"] == "suppressed"
    assert manifest["bytes"] < load_settings()["state_budget_bytes"]


def test_not_fetched_is_listed_not_zero(tmp_path):
    with pytest.raises(FileNotFoundError, match="not fetched"):
        hmda.load_counts(tmp_path, "ZZ")


# --------------------------------------------------------------------------- fetching


class _Resp:
    def __init__(self, body: bytes, url: str) -> None:
        self._buf = io.BytesIO(body)
        self.status = 200
        self.headers = {"Content-Length": str(len(body))}
        self._url = url

    def read(self, n=-1):
        return self._buf.read(n)

    def geturl(self):
        return self._url

    def close(self):
        pass


class _Opener:
    """Serves the recorded extract and the publisher's totals; records requests.

    The extract is sent gzip-compressed, as the host sometimes does.
    """

    def __init__(self, wrong_total: bool = False) -> None:
        self.requests = []
        self.wrong_total = wrong_total

    def open(self, req, data=None, timeout=None):
        self.requests.append(req)
        url = urllib.parse.urlsplit(req.full_url)
        assert dict(urllib.parse.parse_qsl(url.query))["actions_taken"] == "1,2,3"
        if url.path.endswith("/csv"):
            return _Resp(gzip.compress(DECIDED.read_bytes()), req.full_url)
        totals = json.loads((FIXTURE / "VT_2025_publisher_counts.json").read_text())
        aggs: Counter[str] = Counter()
        for by_action in totals.values():
            aggs.update(by_action)
        if self.wrong_total:
            aggs["1"] += 1
        reply = {"aggregations": [{"count": v, "actions_taken": k} for k, v in aggs.items()]}
        return _Resp(json.dumps(reply).encode(), req.full_url)


def _client(opener, free=10**12) -> HttpClient:
    return HttpClient(opener=opener, sleep=lambda _s: None, free_bytes=lambda _p: free)


def test_fetch_counts_checks_and_logs(tmp_path):
    opener = _Opener()
    files = hmda.fetch("VT", [2025], tmp_path, client=_client(opener), pause=0)
    assert files == [tmp_path / "hmda" / "2025" / "VT_counts.csv"]
    counts = hmda.read_counts(files[0])
    assert sum(c["rows"] for c in counts.values()) == 184 + 287
    log = json.loads((tmp_path / "hmda" / "fetch_log.json").read_text())
    assert [(e["state"], e["year"]) for e in log] == [("VT", 2025)]
    assert all(e["rows"] == sum(e["publisher_rows"].values()) for e in log)
    assert all(e["transport"] == "urllib" for e in log)
    assert all(r.get_header("Accept") for r in opener.requests)
    # No Accept-Encoding of our own: the host refused curl when it carried "identity".
    assert not any(r.has_header("Accept-encoding") for r in opener.requests)
    # Saved years are not fetched again.
    again = _Opener()
    hmda.fetch("VT", [2025], tmp_path, client=_client(again), pause=0)
    assert again.requests == []


def test_fetch_stops_when_the_rows_differ_from_the_publisher(tmp_path):
    with pytest.raises(ValueError, match="the publisher reports"):
        hmda.fetch("VT", [2025], tmp_path, client=_client(_Opener(wrong_total=True)), pause=0)
    assert not (tmp_path / "hmda" / "2025" / "VT_counts.csv").exists()


def test_fetch_refuses_below_the_disk_floor(tmp_path):
    with pytest.raises(DiskSpaceError):
        hmda.fetch("VT", [2025], tmp_path, client=_client(_Opener(), free=10**9), pause=0)


class _Refusing:
    """The publisher's network edge refusing the Python client (HTTP 403), as on 2026-12-07."""

    def __init__(self, status: int = 403) -> None:
        self.requests = []
        self.status = status

    def open(self, req, data=None, timeout=None):
        self.requests.append(req)
        body = io.BytesIO(b"Access Denied")
        raise urllib.error.HTTPError(req.full_url, self.status, "refused", None, body)


def _counts_log(tmp_path):
    return json.loads((tmp_path / "hmda" / "fetch_log.json").read_text())


def test_fetch_sends_the_same_request_with_curl_after_a_403(tmp_path, capsys):
    refusing, curl = _Refusing(), _Opener()
    made = []

    def fallback():
        made.append(1)
        return _client(curl)

    files = hmda.fetch("VT", [2025], tmp_path, client=_client(refusing), pause=0, fallback=fallback)
    assert files == [tmp_path / "hmda" / "2025" / "VT_counts.csv"]
    assert sum(c["rows"] for c in hmda.read_counts(files[0]).values()) == 184 + 287
    assert len(refusing.requests) == 1 and made == [1]  # one refusal, then curl for the rest
    assert len(curl.requests) == 2  # the extract and the publisher's count
    (first,) = refusing.requests
    assert curl.requests[0].full_url == first.full_url
    for req in curl.requests:
        assert req.get_header("User-agent") == first.get_header("User-agent")
        assert req.get_header("Accept") == hmda.HEADERS["Accept"]
    assert [e["transport"] for e in _counts_log(tmp_path)] == ["curl"]
    assert "HTTP 403" in capsys.readouterr().err


def test_fetch_keeps_the_403_without_the_fallback_or_when_curl_is_refused_too(tmp_path):
    def never():
        raise AssertionError("no fallback under transport urllib")

    with pytest.raises(FetchError) as off:
        hmda.fetch(
            "VT", [2025], tmp_path, client=_client(_Refusing()), pause=0, transport="urllib",
            fallback=never,
        )  # fmt: skip
    assert off.value.status == 403
    with pytest.raises(FetchError) as both:
        hmda.fetch(
            "VT", [2025], tmp_path, client=_client(_Refusing()), pause=0,
            fallback=lambda: _client(_Refusing()),
        )  # fmt: skip
    assert both.value.status == 403
    assert not (tmp_path / "hmda" / "2025" / "VT_counts.csv").exists()


def test_fetch_falls_back_only_on_a_403(tmp_path):
    def never():
        raise AssertionError("a 404 is not a refused client")

    with pytest.raises(FetchError) as info:
        hmda.fetch("VT", [2025], tmp_path, client=_client(_Refusing(404)), pause=0, fallback=never)
    assert info.value.status == 404


def test_fetch_with_curl_from_the_start_and_unknown_transports(tmp_path):
    curl = _Opener()
    hmda.fetch(
        "VT", [2025], tmp_path, client=_client(_Refusing()), pause=0, transport="curl",
        fallback=lambda: _client(curl),
    )  # fmt: skip
    assert len(curl.requests) == 2
    assert [e["transport"] for e in _counts_log(tmp_path)] == ["curl"]
    with pytest.raises(ValueError, match="transport"):
        hmda.fetch("VT", [2024], tmp_path, client=_client(curl), pause=0, transport="wget")


def test_without_curl_the_403_stays_and_says_why(tmp_path):
    def missing():
        raise FileNotFoundError("the curl program is not installed")

    with pytest.raises(FetchError, match="curl program is not installed") as info:
        hmda.fetch("VT", [2025], tmp_path, client=_client(_Refusing()), pause=0, fallback=missing)
    assert info.value.status == 403


def test_curl_client_keeps_the_client_name_waits_and_pause(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _name: "/usr/bin/curl")
    base = HttpClient(opener=_Opener(), sleep=lambda _s: None, user_agent="x (y)", retries=2)
    curl = hmda.curl_client(base)
    assert (curl.user_agent, curl.retries, curl.sleep) == ("x (y)", 2, base.sleep)
    assert curl._network  # the pause between requests to a host stays on


# --------------------------------------------------------------------------- words


def test_registry_words():
    reg = load_registry()
    settings = load_settings()
    entries = [i for i in reg if i.id.startswith("hmda_")]
    assert {i.id for i in entries} == set(hmda.INDICATORS)
    for ind in entries:
        assert ind.feeds_model is False
        for name, text in ind.text_fields.items():
            assert not banned_hits(text, caveat=name == "caveat", settings=settings)
            assert "institutional" not in text.lower()
        assert "loans" in ind.title.lower() or "loan" in ind.title.lower()
    inv = reg.indicators["hmda_investment_purchase_share"]
    assert inv.label == "floor"
    assert "investor-financed purchases (a floor" in inv.what.lower()
    assert "cash" in inv.caveat


def test_module_never_imports_the_model():
    import ast

    tree = ast.parse(Path(hmda.__file__).read_text(encoding="utf-8"))
    names = {
        n.module if isinstance(n, ast.ImportFrom) else a.name
        for n in ast.walk(tree)
        if isinstance(n, ast.Import | ast.ImportFrom)
        for a in (n.names if isinstance(n, ast.Import) else [n])
    }
    model = ("engine", "scenarios", "baseline", "ledger", "proforma", "sensitivity")
    assert not [m for m in names if m and any(f"visionhousing.{p}" in m for p in model)]
