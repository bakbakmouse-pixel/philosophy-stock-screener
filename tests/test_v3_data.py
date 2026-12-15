"""v3 데이터 계층 테스트 — XBRL 시계열 추출, TTM 구성, 분할 보정, 단위 정규화.

네트워크를 쓰지 않는다. companyfacts 원본은 `tests/v3_factories.py` 의 가상 payload.
"""
from __future__ import annotations

import pytest

import v3_factories as F
from screener_v3 import data, edgar


def test_extracts_five_fiscal_years_and_flow_series():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021)
    fin = data.extract_financials(payload)
    assert len(fin["years"]) == 5
    assert [y["period_end"] for y in fin["years"]][-1] == "2025-12-31"
    last = fin["years"][-1]
    assert last["revenue"] == pytest.approx(100e9 * 1.05 ** 4)
    assert last["net_income"] == pytest.approx(15e9 * 1.05 ** 4)
    assert last["total_assets"] == pytest.approx(120e9 * 1.05 ** 4)
    assert last["long_term_debt"] == pytest.approx(21e9 * 1.05 ** 4)
    assert fin["flows"]["revenue"]["tag"] == "RevenueFromContractWithCustomerExcludingAssessedTax"


def test_ttm_uses_10q_ytd_when_10q_is_newer():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=True)
    fin = data.extract_financials(payload)
    ttm = fin["ttm"]["net_income"]
    assert ttm["status"] == "ok"
    assert ttm["basis_type"] == "TTM_PLUS_10K"
    # FY2025 15×1.05^4 + 2026 Q1 4.5 − 2025 Q1 4.0
    expected = 15e9 * 1.05 ** 4 + 4.5e9 - 4.0e9
    assert ttm["value"] == pytest.approx(expected)
    assert ttm["method"] == "fy_plus_ytd_minus_prior_ytd"
    assert ttm["ttm_quarters"][-1] == "2026-03-31"


def test_ttm_falls_back_to_annual_when_10k_is_latest():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=False)
    fin = data.extract_financials(payload)
    ttm = fin["ttm"]["net_income"]
    assert ttm["basis_type"] == "10K_ONLY"
    assert ttm["method"] == "latest_fiscal_year"
    assert ttm["value"] == pytest.approx(15e9 * 1.05 ** 4)


def test_prefers_the_tag_that_still_covers_recent_years():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021)
    gaap = payload["facts"]["us-gaap"]
    # 옛 태그는 2023년에서 끊기고, 새 태그(Revenues)는 2025년까지 5개년을 덮는다.
    old_rows = gaap["RevenueFromContractWithCustomerExcludingAssessedTax"]["units"]["USD"]
    gaap["Revenues"] = {
        "units": {"USD": [
            {"start": f"{y}-01-01", "end": f"{y}-12-31", "val": (y - 2020) * 1e9,
             "form": "10-K", "filed": f"{y + 1}-02-01"}
            for y in range(2021, 2026)
        ]}
    }
    gaap["RevenueFromContractWithCustomerExcludingAssessedTax"]["units"]["USD"] = [
        row for row in old_rows if row["end"] < "2023-01-01"
    ]
    fin = data.extract_financials(payload)
    # 최신 연도를 덮는 태그(Revenues)가 선택돼야 한다.
    assert fin["flows"]["revenue"]["tag"] == "Revenues"


def test_split_adjustment_uses_filing_date_anchor():
    fin = {
        "years": [
            {"period_end": "2019-12-31", "diluted_shares": 100.0, "diluted_shares__filed": "2020-02-01"},
            {"period_end": "2020-12-31", "diluted_shares": 105.0, "diluted_shares__filed": "2021-02-01"},
        ],
        "shares": {"diluted_latest": {"value": 105.0, "period_end": "2020-12-31",
                                      "filed": "2021-02-01"},
                   "cover_outstanding": {"value": 105.0, "period_end": "2021-01-31",
                                         "filed": "2021-02-01"}},
    }
    splits = [{"date": "2020-08-31", "numerator": 4.0, "denominator": 1.0, "ratio": 4.0}]
    adjusted = data.apply_split_adjustment(fin, splits)
    # 2020-02-01 제출 값(분할 전 기준)만 4배 보정되고, 분할 후 제출 값은 그대로 둔다.
    assert fin["years"][0]["diluted_shares"] == pytest.approx(400.0)
    assert fin["years"][1]["diluted_shares"] == pytest.approx(105.0)
    assert adjusted == 1
    assert fin["shares"]["diluted_latest"]["value"] == pytest.approx(105.0)


def test_share_unit_normalization_for_millions():
    fin = {"years": [], "shares": {
        "diluted_latest": {"value": 711.0, "period_end": "2025-12-31", "filed": "2026-02-01"},
        "cover_outstanding": {"value": 700.0, "period_end": "2026-01-31", "filed": "2026-02-01"},
    }}
    scaled = data.normalize_share_units(fin)
    assert fin["shares"]["diluted_latest"]["value"] == pytest.approx(711e6)
    assert fin["shares"]["diluted_latest"]["unit_scale_applied"] == pytest.approx(1e6)
    assert set(scaled) == {"diluted_latest", "cover_outstanding"}
    # 이미 주 단위인 값은 건드리지 않는다
    fin2 = {"years": [], "shares": {"diluted_latest": {"value": 14.7e9}, "cover_outstanding": {}}}
    assert data.normalize_share_units(fin2) == []
    assert fin2["shares"]["diluted_latest"]["value"] == pytest.approx(14.7e9)


def test_market_cap_uses_diluted_then_cover_fallback():
    diluted = {"diluted_latest": {"status": "ok", "value": 100.0, "tag": "us-gaap:Diluted",
                                  "period_end": "2025-12-31"},
               "cover_outstanding": {"status": "ok", "value": 90.0, "tag": "dei:Cover",
                                     "period_end": "2026-01-31"}}
    choice = data._market_cap_choice(diluted, 10.0)
    assert choice["value"] == pytest.approx(1000.0)
    assert choice["basis"] == "latest_reported_diluted_shares"

    cover_only = {"diluted_latest": {"status": "unavailable", "value": None},
                  "cover_outstanding": {"status": "ok", "value": 90.0, "tag": "dei:Cover",
                                        "period_end": "2026-01-31"}}
    fallback = data._market_cap_choice(cover_only, 10.0)
    assert fallback["value"] == pytest.approx(900.0)
    assert fallback["basis"] == "cover_shares_outstanding_fallback"

    no_price = data._market_cap_choice(diluted, None)
    assert no_price["value"] is None
    assert no_price["status"] == "unavailable"


def test_instant_alignment_tolerates_few_days_offset():
    mapping = {"2024-12-31": {"value": 1.0}, "2025-12-28": {"value": 2.0}}
    assert data._instant_at(mapping, "2025-12-31")["value"] == 2.0
    assert data._instant_at(mapping, "2023-12-31") is None


def test_annual_flow_rejects_non_annual_durations():
    entries = [
        {"start": "2025-01-01", "end": "2025-12-31", "val": 10.0, "filed": "2026-02-01", "form": "10-K"},
        {"start": "2025-10-01", "end": "2025-12-31", "val": 3.0, "filed": "2026-02-01", "form": "10-K"},
    ]
    series = edgar._annual_flow(entries)
    assert len(series) == 1
    assert series[0]["value"] == pytest.approx(10.0)


def test_annual_flow_keeps_latest_filed_value_for_same_period():
    entries = [
        {"start": "2025-01-01", "end": "2025-12-31", "val": 10.0, "filed": "2026-02-01", "form": "10-K"},
        {"start": "2025-01-01", "end": "2025-12-31", "val": 12.0, "filed": "2027-02-01", "form": "10-K"},
    ]
    series = edgar._annual_flow(entries)
    assert series[0]["value"] == pytest.approx(12.0)


def test_resolve_unknown_ticker_returns_none(monkeypatch):
    monkeypatch.setattr(edgar, "load_ticker_index",
                        lambda refresh=False: ({"AAPL": {"cik": 320193, "title": "Apple Inc."}},
                                               {"api_status": "cached"}))
    info, _ = edgar.resolve_ticker("AAPL")
    assert info["cik"] == 320193
    info_none, _ = edgar.resolve_ticker("ZZZZ")
    assert info_none is None


def test_sec_identity_uses_env(monkeypatch):
    monkeypatch.setenv("EDGAR_IDENTITY", "Tester tester@example.com")
    from screener_v3 import config
    assert config.sec_identity() == "Tester tester@example.com"
