"""v3.1 as_of 시간축 테스트 — filed(제출일) 필터와 미래 공시 누수(look-ahead) 차단.

가상 데이터(`tests/v3_factories.py`)로 로직을 검증하고, 마지막 두 테스트는 **실제 SEC
companyfacts 캐시**(HD·LOW)로 `as_of=2024-04-30` 재현을 확인한다(캐시가 없으면 skip).
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import v3_factories as F
from api_v3.app import app
from screener_v3 import cache as cache_module
from screener_v3 import config, data, edgar, service


def _fact_rows(payload, tag="RevenueFromContractWithCustomerExcludingAssessedTax"):
    return payload["facts"]["us-gaap"][tag]["units"]["USD"]


# ---------------------------------------------------------------------------
# filed 필터
# ---------------------------------------------------------------------------
def test_filter_removes_filings_not_yet_filed_on_as_of():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=True)
    original_rows = len(_fact_rows(payload))
    filtered, stats = edgar.filter_companyfacts_by_filed(payload, "2024-06-30")

    rows = _fact_rows(filtered)
    assert rows and all(row["filed"] <= "2024-06-30" for row in rows)
    assert stats["as_of"] == "2024-06-30"
    assert stats["facts_dropped_after_as_of"] > 0
    assert stats["facts_kept"] == len(rows) + sum(
        len(block["units"][unit]) for tag, block in filtered["facts"]["us-gaap"].items()
        for unit in block["units"]) - len(rows)
    # 원본 payload 는 변하지 않는다
    assert len(_fact_rows(payload)) == original_rows
    # 2026년 3월 10-Q 같은 미래 공시는 사라진다
    assert not any(row["end"].startswith("2026") for row in rows)


def test_filter_drops_facts_without_filed_date():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=False)
    rows = _fact_rows(payload)
    rows.append({"start": "2025-01-01", "end": "2025-12-31", "val": 1.0})  # filed 없음
    filtered, stats = edgar.filter_companyfacts_by_filed(payload, "2026-12-31")
    assert stats["facts_dropped_without_filed"] == 1
    assert all(row.get("filed") for row in _fact_rows(filtered))


def test_amended_filing_wins_only_when_it_was_already_filed():
    """정정공시(10-K/A)는 제출일 이후 시점에서만 최신값으로 쓰인다."""
    payload = F.companyfacts_payload(fiscal_years=3, start_year=2021, with_10q=False)
    rows = _fact_rows(payload)
    original = next(r for r in rows if r["end"] == "2023-12-31" and r["form"] == "10-K")
    # 같은 기간의 정정공시: 2024-04-10 제출, 값 102 (원본은 2024-02-01 제출, 100)
    rows.append({**original, "val": original["val"] * 1.02, "form": "10-K/A",
                 "filed": "2024-04-10", "accn": "0000000000-24-000009"})

    before, _ = edgar.filter_companyfacts_by_filed(payload, "2024-03-31")
    after, _ = edgar.filter_companyfacts_by_filed(payload, "2024-04-30")
    series_before = edgar._annual_flow(_fact_rows(before))  # noqa: SLF001
    series_after = edgar._annual_flow(_fact_rows(after))    # noqa: SLF001
    value_before = next(r for r in series_before if r["period_end"] == "2023-12-31")
    value_after = next(r for r in series_after if r["period_end"] == "2023-12-31")
    assert value_before["value"] == pytest.approx(original["val"])
    assert value_before["form"] == "10-K"
    assert value_after["value"] == pytest.approx(original["val"] * 1.02)
    assert value_after["form"] == "10-K/A"
    assert value_after["accn"] == "0000000000-24-000009"


def test_extract_financials_on_filtered_payload_has_no_future_period():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=True)
    filtered, _ = edgar.filter_companyfacts_by_filed(payload, "2024-06-30")
    fin = data.extract_financials(filtered)
    assert max(y["period_end"] for y in fin["years"]) <= "2024-06-30"
    assert all(y["period_end"] <= "2024-06-30" for y in fin["years"])
    # 2026-03-31 10-Q 는 아직 없으므로 TTM 은 확정 연차(10K_ONLY)
    ttm = fin["ttm"]["net_income"]
    assert ttm["basis_type"] == "10K_ONLY"
    assert ttm["period_end"] <= "2024-06-30"
    assert fin["latest_bs"]["as_of"] <= "2024-06-30"


# ---------------------------------------------------------------------------
# 데이터 계층 · 서비스 계층
# ---------------------------------------------------------------------------
def _facts(symbol="HD"):
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=False)
    return edgar.CompanyFacts(ticker=symbol, cik=999999, entity_name="Test Fixture Inc.",
                              gaap=payload["facts"]["us-gaap"], companyfacts=payload,
                              status={"api_status": "ok"}, fetched_at="2026-12-15T00:00:00+00:00")


def test_build_company_data_pins_price_risk_free_and_splits_to_as_of(monkeypatch):
    calls = {}

    def fake_price(symbol, refresh=False, as_of=None):
        calls["price"] = as_of
        return {"price": 300.0, "currency": "USD", "as_of": "2024-04-30T20:00:00+00:00",
                "quote_date": "2024-04-30", "is_delayed": True,
                "basis": "historical_close_on_or_before_as_of", "api_status": "ok",
                "requested_as_of": as_of, "source": "TEST", "source_url": "test://p",
                "observed_at": "2026-12-15T00:00:00+00:00", "delay_note": "as_of 종가",
                "error": None}

    def fake_risk_free(refresh=False, as_of=None):
        calls["rf"] = as_of
        return {"value": 0.0469, "api_status": "ok", "source": "TEST",
                "source_url": "test://rf", "as_of": "2024-04-30", "quote_date": "2024-04-30",
                "requested_as_of": as_of, "is_historical": True, "is_delayed": True,
                "cross_check": None, "warnings": [], "error": None}

    monkeypatch.setattr(edgar, "load_company_facts",
                        lambda ticker, refresh=False, force_cache_only=False, as_of=None:
                        (_facts(ticker), {"api_status": "ok", "filed_cutoff": as_of}))
    monkeypatch.setattr(data.market, "fetch_price", fake_price)
    monkeypatch.setattr(data.market, "fetch_risk_free", fake_risk_free)
    monkeypatch.setattr(data.market, "fetch_splits",
                        lambda symbol, refresh=False: {
                            "splits": [{"date": "2022-06-01", "ratio": 2.0},
                                       {"date": "2025-03-01", "ratio": 4.0}],
                            "api_status": "ok", "source": "TEST", "source_url": "test://s",
                            "observed_at": "2026-12-15T00:00:00+00:00", "error": None})

    company = data.build_company_data("HD", as_of="2024-04-30")
    assert calls == {"price": "2024-04-30", "rf": "2024-04-30"}
    # as_of 이후 분할(2025-03-01)은 그 시점에 알려지지 않았으므로 주식수 보정에 쓰지 않는다
    assert [s["date"] for s in company["financials"]["shares"]["split_events"]] == ["2022-06-01"]
    assert company["market"]["price_basis"] == "historical_close_on_or_before_as_of"
    assert company["market"]["price_is_historical"] is True
    assert company["as_of_requested"] == "2024-04-30"
    assert company["status"]["market_price"]["quote_date"] == "2024-04-30"


def test_as_of_market_failure_leaves_price_null_instead_of_todays_price(monkeypatch):
    monkeypatch.setattr(edgar, "load_company_facts",
                        lambda ticker, refresh=False, force_cache_only=False, as_of=None:
                        (_facts(ticker), {"api_status": "ok"}))
    monkeypatch.setattr(data.market, "fetch_price",
                        lambda symbol, refresh=False, as_of=None: {
                            "price": None, "api_status": "error", "basis": "historical_close_unavailable",
                            "requested_as_of": as_of, "source": "TEST", "source_url": "test://p",
                            "observed_at": "2026-12-15T00:00:00+00:00", "error": "no close",
                            "as_of": None, "currency": None, "is_delayed": False, "delay_note": None})
    monkeypatch.setattr(data.market, "fetch_risk_free",
                        lambda refresh=False, as_of=None: {
                            "value": None, "api_status": "error", "source": "TEST",
                            "source_url": "test://rf", "as_of": None, "is_delayed": True,
                            "cross_check": None, "warnings": [], "error": "no rf"})
    monkeypatch.setattr(data.market, "fetch_splits",
                        lambda symbol, refresh=False: {"splits": [], "api_status": "ok"})
    company = data.build_company_data("HD", as_of="2024-04-30")
    assert company["market"]["price"] is None
    assert "market.price" in company["null_fields"]


def _client(monkeypatch, bundle):
    analyze_cache, screen_cache = _memory_cache(), _memory_cache()
    monkeypatch.setattr(cache_module, "analyze_cache", analyze_cache)
    monkeypatch.setattr(cache_module, "screen_cache", screen_cache)
    monkeypatch.setattr(service, "cache", cache_module)
    monkeypatch.setattr(service.edgar, "resolve_ticker",
                        lambda ticker, refresh=False: ({"cik": 999999, "title": "Test Fixture Inc."},
                                                       {"api_status": "cached"}))
    monkeypatch.setattr(service.data, "build_company_data",
                        lambda ticker, refresh=False, **kwargs: bundle)
    return TestClient(app)


class _memory_cache:
    def __init__(self):
        self.store = {}

    def get(self, key, ttl):
        payload = self.store.get(key)
        return {**payload, "cached": True} if payload else None

    def set(self, key, payload):
        self.store[key] = payload

    def age_seconds(self, key):
        return 1.0 if key in self.store else None

    def clear(self):
        self.store.clear()


def test_api_analyze_accepts_as_of_and_reports_cutoff(monkeypatch):
    bundle = F.company_bundle()
    bundle["as_of_requested"] = "2024-04-30"
    bundle["status"]["sec_companyfacts"]["filed_cutoff"] = "2024-04-30"
    bundle["status"]["market_price"].update({"basis": "historical_close_on_or_before_as_of",
                                             "quote_date": "2024-04-30",
                                             "requested_as_of": "2024-04-30"})
    client = _client(monkeypatch, bundle)
    body = client.get("/api/analyze/TEST?as_of=2024-04-30").json()
    assert body["meta"]["as_of_mode"]["requested"] == "2024-04-30"
    assert body["meta"]["as_of_mode"]["filed_cutoff"] == "2024-04-30"
    assert body["meta"]["filed_cutoff"] == "2024-04-30"
    assert body["meta"]["as_of_mode"]["price_basis"] == "historical_close_on_or_before_as_of"
    assert body["evidence"]["filed_cutoff"] == "2024-04-30"


@pytest.mark.parametrize("value,reason", [
    ("2024-13-01", "형식"),
    ("20240430", "형식"),
    ("2099-01-01", "오늘 이후"),
    ("1990-01-01", "2009-01-01"),
])
def test_invalid_as_of_returns_400(monkeypatch, value, reason):
    client = _client(monkeypatch, F.company_bundle())
    response = client.get(f"/api/analyze/TEST?as_of={value}")
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "INVALID_PARAMETER"
    assert reason in body["error"]["message"]


def test_as_of_cache_key_is_separate_from_current(monkeypatch):
    bundle = F.company_bundle()
    calls = []

    def fake_build(ticker, refresh=False, **kwargs):
        calls.append(kwargs.get("as_of"))
        return bundle

    client = _client(monkeypatch, bundle)
    monkeypatch.setattr(service.data, "build_company_data", fake_build)
    client.get("/api/analyze/TEST")
    client.get("/api/analyze/TEST?as_of=2024-04-30")
    client.get("/api/analyze/TEST")
    client.get("/api/analyze/TEST?as_of=2024-04-30")
    assert calls == [None, "2024-04-30"]


# ---------------------------------------------------------------------------
# 실데이터 검증 — HD·LOW as_of=2024-04-30 에 FY2025/FY2026 공시가 새지 않는지
# ---------------------------------------------------------------------------
def _cached_companyfacts(ticker: str) -> Path:
    info, _ = edgar.resolve_ticker(ticker)
    assert info is not None
    return config.FACTS_CACHE_DIR / f"CIK{info['cik']:010d}.json"


@pytest.mark.parametrize("ticker", ["HD", "LOW"])
def test_real_data_as_of_2024_04_30_excludes_later_filings(ticker):
    path = _cached_companyfacts(ticker)
    if not path.exists():
        pytest.skip(f"SEC companyfacts 캐시 없음: {path}")

    cutoff = "2024-04-30"
    company = data.build_company_data(ticker, as_of=cutoff, include_market=False,
                                      force_cache_only=True)
    analysis = service.math_engine.analyze(company)
    years = analysis["financials"]["years"]
    assert years, "as_of 시점 재무 시계열이 비었다"

    # ① 모든 연차의 제출일이 as_of 이전이다(계산에 쓴 값 전부)
    filed_dates = [y.get(f"{name}__filed") for y in years
                   for name in ("revenue", "net_income", "ocf", "capex", "diluted_shares")]
    filed_dates = [d for d in filed_dates if d]
    assert filed_dates and max(filed_dates) <= cutoff

    # ② as_of 이후에 끝난 기간이 섞이지 않는다
    assert max(y["period_end"] for y in years) <= cutoff
    assert all(not y["period_end"].startswith(("2025", "2026")) for y in years)

    # ③ TTM·재무상태표 기준일도 as_of 이전
    ttm = analysis["financials"]["ttm"]
    assert ttm["period_end"] <= cutoff
    assert analysis["meta"]["as_of"] <= cutoff
    assert (analysis["meta"]["balance_sheet_as_of"] or "") <= cutoff
    # 그 시점 최신 10-Q(2024년 5월 제출)는 아직 없으므로 확정 연차 TTM 이다
    assert ttm["basis_type"] == "10K_ONLY"

    # ④ evidence 의 모든 filed 도 as_of 이전이고, 미래 값을 쓰지 않는다
    evidence = analysis["evidence"]["metrics"]
    assert analysis["evidence"]["filed_cutoff"] == cutoff
    for name, item in evidence.items():
        if item["filed"]:
            assert item["filed"] <= cutoff, name
        if item["period"]:
            assert item["period"] <= cutoff, name
    assert analysis["evidence"]["summary"]["mismatch"] == 0

    # ⑤ 대조군: as_of 없이 계산하면 FY2025/FY2026 공시가 실제로 들어온다(필터가 일하고 있다)
    current = data.build_company_data(ticker, include_market=False, force_cache_only=True)
    current_years = service.math_engine.analyze(current)["financials"]["years"]
    assert max(y["period_end"] for y in current_years) > cutoff
    assert any(y["period_end"].startswith(("2025", "2026")) for y in current_years)
