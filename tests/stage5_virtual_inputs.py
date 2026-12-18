"""5단계 현금 출처·기준 DCF 입력 회귀용 **가상 입력** 생성기.

모든 응답은 **실제 엔진**(`screener_v3.math_engine.analyze`)을 그대로 호출해 만든다.
엔진 코드는 한 줄도 바꾸지 않는다(`src/screener_v3/*` 수정 금지).

1) `annual_fallback_300_bundle()` — 10-K 연간 현금 300 · 10-Q(제외) 현금 300 이 같은 값인 입력.
   실제 채택은 연간(`annual_fiscal_year_end_fallback`)이다.
2) `virtual_mismatched_cash_analysis()` — (1)의 **실제 엔진 응답**에서 `evidence.metrics.cash` 의
   대표 링크·출처 배열만 제외된 분기(10-Q) 접수번호/서식으로 바뀐 가상 입력.
   금액은 300 으로 같고 채택 방식(연간)도 그대로라, 금액만 보면 출처를 구분할 수 없다.
3) `quarterly_snapshot_bundle()` / `quarterly_cash_analysis()` — 최신 분기(10-Q) 현금이 실제로
   채택되고 값-출처가 일치하는 대조군.
4) `fixture_analysis()` — `v3_factories.company_bundle()` 로 만든 실제 엔진 응답.
   `valuation.dcf.cash_flow_inputs.oe_1986_5y_average` 와
   `assumptions.owner_earnings_ttm_proxy_a`(OCF−CapEx TTM)가 **서로 다른 값**이다.

수치는 모두 가상이며 실제 공시가 아니다.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (str(ROOT / "src"), str(ROOT / "tests")):
    if path not in sys.path:
        sys.path.insert(0, path)

import v3_factories as F  # noqa: E402
from screener_v3 import data, math_engine as M  # noqa: E402

ANN_ACCN = "0000000000-26-000002"   # F._instant 가 만드는 10-K 접수번호
Q_ACCN = "0000000000-25-000002"     # 나중 10-Q 비교 열 접수번호
FY_END = "2027-12-31"
Q_PERIOD_END = "2028-03-31"


def _bundle(ticker: str, financials: dict) -> dict:
    return {
        "ticker": ticker, "cik": 999999, "company_name": "TEST_FIXTURE " + ticker,
        "status": {
            "sec_companyfacts": {"api_status": "ok", "source": "TEST_FIXTURE", "source_url": "test://fixture",
                                 "observed_at": "2028-05-02T00:00:00+00:00",
                                 "fetched_at": "2028-05-02T00:00:00+00:00", "is_delayed": False, "error": None},
            "market_price": {"api_status": "ok", "source": "TEST_FIXTURE", "source_url": "test://fixture",
                             "observed_at": "2028-05-02T00:00:00+00:00", "as_of": "2028-05-01T20:00:00+00:00",
                             "is_delayed": True, "error": None},
            "risk_free_10y": {"api_status": "ok", "source": "TEST_FIXTURE", "source_url": "test://fixture",
                              "observed_at": "2028-05-02T00:00:00+00:00", "as_of": "2028-05-01",
                              "quote_date": "2028-05-01", "is_delayed": True, "error": None},
        },
        "financials": financials,
        "market": {"price": 100.0, "price_currency": "USD", "price_as_of": "2028-05-01T20:00:00+00:00",
                   "price_is_delayed": True, "price_source": "TEST_FIXTURE",
                   "risk_free_10y": 0.045, "risk_free_basis": "TEST_FIXTURE", "risk_free_as_of": "2028-05-01"},
        "null_fields": [], "error": None,
    }


def annual_fallback_300_bundle() -> dict:
    """10-K 연간 현금 300 · 10-Q(제외) 비교 열 현금 300 — 실제 채택은 연간(10-K)."""
    bundle = F.company_bundle()
    fin = copy.deepcopy(bundle["financials"])
    years = fin["years"]
    last = years[-1]
    last["period_end"] = FY_END
    last["cash"] = 300e6
    last["cash__period_end"] = FY_END
    last["cash__accn"] = ANN_ACCN
    last["cash__form"] = "10-K"
    last["cash__filed"] = "2028-02-01"
    # 제외되는 분기(10-Q) 현금 — 같은 금액 300 이지만 연간 채택에는 쓰이지 않는다.
    fin["excluded_quarterly_cash"] = {
        "period_end": FY_END, "value": 300e6, "accn": Q_ACCN, "form": "10-Q", "filed": "2028-05-01",
        "note": "TEST_FIXTURE — 10-Q 비교 열(제외)",
    }
    # 최신 분기 스냅샷에 현금이 없어 엔진이 연간(10-K) 현금으로 대체하는 경로를 만든다.
    fin["latest_bs"] = {
        "status": "ok", "as_of": Q_PERIOD_END, "form": "10-Q", "filed": "2028-05-01",
        "as_of_basis": "최신 공시 잔액 (10-Q, equity)",
        "equity": 70e9, "total_assets": 130e9, "cash": None, "total_debt": 20e9,
        "long_term_debt": 20e9, "period_mix": [Q_PERIOD_END],
        "fields": {
            "equity": {"status": "ok", "value": 70e9, "tag": "StockholdersEquity", "period_end": Q_PERIOD_END,
                       "form": "10-Q", "filed": "2028-05-01", "accn": "0000000000-28-000001"},
            "cash": {"status": "unavailable", "value": None, "tag": None, "period_end": None,
                     "form": None, "filed": None, "accn": None},
        },
    }
    return _bundle("CASHVIRT", fin)


def quarterly_snapshot_bundle() -> dict:
    """최신 분기(10-Q) 현금이 실제로 채택되고 값-출처가 일치하는 대조군."""
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2023, with_10q=True)
    gaap = payload["facts"]["us-gaap"]
    gaap["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"].append(
        {"end": Q_PERIOD_END, "val": 7e9, "form": "10-Q", "filed": "2028-05-01",
         "fp": "Q1", "fy": 2028, "accn": Q_ACCN})
    fin = data.extract_financials(payload)
    return _bundle("CASHSNAP", fin)


def _engine_analysis(bundle: dict) -> dict:
    analysis = M.analyze(copy.deepcopy(bundle))
    analysis["ticker"] = bundle["ticker"]
    analysis["company_name"] = bundle["company_name"]
    # 가상 입력이라 SEC submissions 를 조회하지 않는다(없는 값을 지어내지 않는다).
    analysis["sources_summary"] = {
        "sources_endpoint": f"/api/sources/{bundle['ticker']}", "as_of": None,
        "latest_10k": None, "latest_10q": None, "citation_count": None,
        "verified_count": None, "not_evaluable_count": None,
        "citations_status": "not_generated", "submissions_api_status": "skipped",
        "note": "TEST_FIXTURE — 가상 입력이라 SEC submissions 를 조회하지 않는다",
    }
    return analysis


def annual_fallback_analysis() -> dict:
    """(실제 엔진 응답) 연간 대체 채택 — 이 자체는 올바른 응답이다."""
    return _engine_analysis(annual_fallback_300_bundle())


def virtual_mismatched_cash_analysis() -> dict:
    """실제 엔진 응답의 cash 근거만 제외된 분기(10-Q) 링크·출처로 바뀐 **가상 입력**."""
    analysis = annual_fallback_analysis()
    cash = analysis["evidence"]["metrics"]["cash"]
    assert cash["value"] == 300e6, cash.get("value")
    assert cash["source_basis"] == "annual_fiscal_year_end_fallback", cash.get("source_basis")
    assert cash["form"] == "10-K", cash.get("form")
    # 가상 오염: 금액(300)과 채택 방식(연간)은 그대로 두고 대표 링크·출처 배열만 10-Q 로 바꾼다.
    cash["accn"] = Q_ACCN
    cash["form"] = "10-Q"
    cash["filed"] = "2028-05-01"
    cash["period"] = FY_END
    cash["source_lineage"] = [{
        "tag": cash.get("tag"), "accn": Q_ACCN, "form": "10-Q", "filed": "2028-05-01", "period_end": FY_END,
    }]
    return analysis


def quarterly_cash_analysis() -> dict:
    return _engine_analysis(quarterly_snapshot_bundle())


def fixture_analysis() -> dict:
    bundle = F.company_bundle()
    bundle["ticker"] = "DCFSPLIT"
    bundle["company_name"] = "TEST_FIXTURE DCFSPLIT"
    return _engine_analysis(bundle)


def js_fmt_money(value: float | None) -> str:
    """화면 `fmtMoney` 와 같은 표기(회귀 검증 대조용)."""
    if value is None:
        return "N/A"
    abs_value = abs(value)
    if abs_value >= 1e12:
        return f"{value / 1e12:.2f}T"
    if abs_value >= 1e9:
        return f"{value / 1e9:.2f}B"
    if abs_value >= 1e6:
        return f"{value / 1e6:.1f}M"
    return f"{value:,.0f}"
