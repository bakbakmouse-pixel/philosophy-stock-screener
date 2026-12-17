"""2단계 Dot 검수 지적 2 — 현금 출처 일치(분기 현금 부재 시 연간 현금 대체) 회귀 테스트.

고정하는 규칙
1. 분기 현금이 없어 **연간(10-K) 현금으로 대체**할 때, 값과 함께 기간(`period_end`)·제출일
   (`filed`)·접수번호(`accn`)·서식(`form`)도 **그 연간 공시 한 건**에서 가져온다.
2. 같은 회계연도 말 잔액이 나중 10-Q 의 비교 열에 다시 실려 있어도, 연간 값의 출처는
   10-K(정정 포함) 행이다. 10-Q 의 접수번호를 연간 값에 덮어쓰지 않는다.
3. 값이 어느 공시에서 왔는지 특정할 수 없으면 `accn`·`period`·`form` 을 다른 공시에서
   빌려오지 않고 비워 두며 `lineage_status` 를 `incomplete` 로 남긴다.

값은 가상이며 실제 공시가 아니다.
"""
import copy

import pytest

import v3_factories as F
from screener_v3 import data, edgar, math_engine as M

ANN_ACCN = "0000000000-26-000002"      # F._instant 가 만드는 10-K 접수번호
Q_ACCN = "0000000000-25-000002"        # 나중 10-Q 비교 열 접수번호
FY_END = "2024-12-31"


def _payload_with_annual_only_cash():
    """10-K 연차 현금만 있고, 최신 10-Q 에는 그 분기 현금이 없는 payload.

    10-Q 는 비교 열에 직전 회계연도 말 현금(FY_END)을 같은 값으로 다시 싣는다.
    """
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2020, with_10q=True)
    gaap = payload["facts"]["us-gaap"]
    annual_cash = 10e9 * 1.05 ** 4                      # 2024-12-31 10-K 값
    gaap["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"].append(
        {"end": FY_END, "val": annual_cash, "form": "10-Q", "filed": "2025-05-01",
         "fp": "Q1", "fy": 2025, "accn": Q_ACCN})
    return payload, annual_cash


def _bundle_from_payload(payload):
    fin = data.extract_financials(payload)
    shares = fin["shares"]
    return {
        "ticker": "TEST", "cik": 999999, "company_name": "Test Fixture Inc.",
        "status": {"sec_companyfacts": {"api_status": "ok", "source": "TEST_FIXTURE",
                                        "observed_at": "2026-12-15T00:00:00+00:00",
                                        "is_delayed": False, "error": None},
                   "market_price": {"api_status": "ok", "source": "TEST_FIXTURE",
                                    "observed_at": "2026-12-15T00:00:00+00:00",
                                    "is_delayed": True, "error": None},
                   "risk_free_10y": {"api_status": "ok", "source": "TEST_FIXTURE",
                                     "observed_at": "2026-12-15T00:00:00+00:00",
                                     "is_delayed": True, "error": None}},
        "financials": fin,
        "market": {"price": 100.0, "price_currency": "USD",
                   "price_as_of": "2026-12-12T21:00:00+00:00", "price_is_delayed": True,
                   "price_source": "TEST_FIXTURE", "market_cap": 1e11,
                   "market_cap_basis": "latest_reported_diluted_shares",
                   "shares_used": shares["diluted_latest"].get("value"),
                   "shares_period_end": shares["diluted_latest"].get("period_end"),
                   "risk_free_10y": 0.045, "risk_free_basis": "TEST_FIXTURE",
                   "risk_free_as_of": "2026-12-14"},
        "null_fields": [],
        "error": None,
    }


def _cash_rows(payload, *, end=FY_END):
    rows = (payload["facts"]["us-gaap"]["CashAndCashEquivalentsAtCarryingValue"]
            ["units"]["USD"])
    return [row for row in rows if row.get("end") == end]


# ---------------------------------------------------------------------------
# 1) 분기 현금 부재 → 연간 현금 대체: 값·기간·접수번호·서식이 같은 10-K 에서 온다
# ---------------------------------------------------------------------------
def test_annual_cash_substitute_keeps_annual_filing_lineage():
    payload, annual_cash = _payload_with_annual_only_cash()
    analysis = M.analyze(_bundle_from_payload(payload))
    cash = analysis["evidence"]["metrics"]["cash"]

    assert cash["value"] == pytest.approx(annual_cash)
    assert cash["period"] == FY_END
    assert cash["form"] == "10-K"
    assert cash["accn"] == ANN_ACCN
    assert cash["filed"] == "2025-02-14"
    assert cash["lineage_status"] == "same_filing"
    # 10-Q 비교 열(같은 기간, 같은 값)의 접수번호를 값에 붙이지 않는다.
    assert cash["accn"] != Q_ACCN
    assert all(entry.get("accn") != Q_ACCN for entry in cash["source_lineage"])
    # 붙인 접수번호가 실제로 그 값·그 기간을 담고 있는지 원사실에서 확인한다.
    used = [row for row in _cash_rows(payload) if row.get("accn") == cash["accn"]]
    assert used, "접수번호가 원공시 사실과 연결되지 않음"
    assert used[0]["val"] == pytest.approx(cash["value"])
    assert used[0]["end"] == cash["period"]
    assert used[0]["form"] == cash["form"]
    assert used[0]["filed"] == cash["filed"]


def test_annual_instant_series_prefers_10k_row_over_later_10q_comparative():
    payload, annual_cash = _payload_with_annual_only_cash()
    gaap = payload["facts"]["us-gaap"]
    rows = gaap["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"]
    series = edgar._annual_instant(rows)          # noqa: SLF001 - 규칙 자체를 고정한다
    picked = next(row for row in series if row["period_end"] == FY_END)
    assert picked["form"] == "10-K"
    assert picked["accn"] == ANN_ACCN
    assert picked["value"] == pytest.approx(annual_cash)
    assert [row["accn"] for row in _cash_rows(payload)] == [ANN_ACCN, Q_ACCN]


def test_restated_value_keeps_latest_value_with_its_own_filing():
    """10-Q 비교 열이 회계연도 말 잔액을 다른 값으로 고쳐 실으면 그 값·그 공시를 함께 쓴다.

    값(재작성·재분류 반영)과 출처는 언제나 같은 행에서만 온다. 어느 쪽도 다른 공시의
    접수번호·기간을 빌려오지 않는다.
    """
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2020, with_10q=True)
    gaap = payload["facts"]["us-gaap"]
    annual = 10e9 * 1.05 ** 4
    gaap["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"].append(
        {"end": FY_END, "val": annual - 0.25e9, "form": "10-Q", "filed": "2025-05-01",
         "fp": "Q1", "fy": 2025, "accn": Q_ACCN})
    series = edgar._annual_instant(gaap["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"])
    picked = next(row for row in series if row["period_end"] == FY_END)
    assert picked["value"] == pytest.approx(annual - 0.25e9)   # 최근 제출본의 값을 쓴다
    assert picked["form"] == "10-Q"
    assert picked["accn"] == Q_ACCN
    assert picked["filed"] == "2025-05-01"

    analysis = M.analyze(_bundle_from_payload(payload))
    cash = analysis["evidence"]["metrics"]["cash"]
    assert cash["value"] == pytest.approx(annual - 0.25e9)
    assert cash["accn"] == Q_ACCN
    assert cash["accn"] != ANN_ACCN
    used = [row for row in _cash_rows(payload) if row.get("accn") == cash["accn"]]
    assert used[0]["val"] == pytest.approx(cash["value"])
    assert used[0]["end"] == cash["period"]


def test_latest_balance_sheet_reports_cash_filing():
    payload, annual_cash = _payload_with_annual_only_cash()
    fin = data.extract_financials(payload)
    bs = fin["latest_bs"]
    assert bs["cash"] == pytest.approx(annual_cash)
    assert bs["cash_source"] == {
        "period_end": FY_END, "form": "10-K", "accn": ANN_ACCN, "filed": "2025-02-14",
        "value": pytest.approx(annual_cash), "basis": "annual", "snapshot_status": None,
    }
    # 연차 레코드도 값과 같은 행의 기간·접수번호·서식을 남긴다.
    year = next(row for row in fin["years"] if row["period_end"] == FY_END)
    assert year["cash__period_end"] == FY_END
    assert year["cash__accn"] == ANN_ACCN
    assert year["cash__form"] == "10-K"
    assert year["cash__filed"] == "2025-02-14"


# ---------------------------------------------------------------------------
# 4) Dot 예시 그대로 — 연간 300(10-K) · 분기 180(10-Q) 공존
# ---------------------------------------------------------------------------
def _payload_300_vs_180():
    """10-K 연간 현금 300, 다른 분기 10-Q 현금 180 이 함께 있는 payload."""
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2020, with_10q=True)
    gaap = payload["facts"]["us-gaap"]
    rows = gaap["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"]
    # 연간 값은 FY_END 10-K 행만 300 으로 둔다.
    for row in rows:
        if row.get("end") == FY_END:
            row["val"] = 300e6
    gaap["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"].append(
        {"end": "2023-09-30", "val": 180e6, "form": "10-Q", "filed": "2023-11-01",
         "fp": "Q3", "fy": 2023, "accn": Q_ACCN})
    return payload


def test_dot_example_300_annual_vs_180_quarterly():
    payload = _payload_300_vs_180()
    analysis = M.analyze(_bundle_from_payload(payload))
    cash = analysis["evidence"]["metrics"]["cash"]
    assert cash["value"] == pytest.approx(300e6)      # 180 이 아니라 연간 300 을 보여 준다
    assert cash["period"] == FY_END
    assert cash["form"] == "10-K"
    assert cash["accn"] == ANN_ACCN
    assert cash["accn"] != Q_ACCN                     # 180 이 들어 있는 분기 공시를 붙이지 않는다
    assert all(entry.get("accn") != Q_ACCN for entry in cash["source_lineage"])
    quarterly = [row for row in payload["facts"]["us-gaap"]
                 ["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"]
                 if row.get("accn") == Q_ACCN]
    assert quarterly[0]["val"] == pytest.approx(180e6)
    used = [row for row in _cash_rows(payload) if row.get("accn") == cash["accn"]]
    assert used[0]["val"] == pytest.approx(cash["value"])


# ---------------------------------------------------------------------------
# 5) 대조군 — 분기 현금이 있으면 그 분기 공시를 그대로 쓴다(과잉 수정 방지)
# ---------------------------------------------------------------------------
def test_quarterly_cash_is_used_when_present():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2020, with_10q=True)
    gaap = payload["facts"]["us-gaap"]
    gaap["CashAndCashEquivalentsAtCarryingValue"]["units"]["USD"].append(
        {"end": "2025-03-31", "val": 7e9, "form": "10-Q", "filed": "2025-05-01",
         "fp": "Q1", "fy": 2025, "accn": Q_ACCN})
    analysis = M.analyze(_bundle_from_payload(payload))
    cash = analysis["evidence"]["metrics"]["cash"]
    assert cash["value"] == pytest.approx(7e9)
    assert cash["period"] == "2025-03-31"
    assert cash["form"] == "10-Q"
    assert cash["accn"] == Q_ACCN
    assert cash["lineage_status"] == "same_filing"
    assert cash["source_basis"] == "latest_balance_sheet_snapshot"


# ---------------------------------------------------------------------------
# 3) 엔진 내부의 연간 대체 경로 — 스냅샷에 분기 현금이 없을 때
# ---------------------------------------------------------------------------
def _bundle_with_annual_fallback(accn="0000000000-26-000009"):
    bundle = F.company_bundle()
    last = bundle["financials"]["years"][-1]
    last["cash__period_end"] = last["period_end"]
    last["cash__accn"] = accn
    last["cash__form"] = "10-K"
    last["cash__filed"] = "2027-02-01"
    bundle["financials"]["latest_bs"] = {
        "status": "ok", "as_of": "2027-03-31", "form": "10-Q", "filed": "2027-05-01",
        "as_of_basis": "최신 공시 잔액 (10-Q, equity)",
        "equity": 70e9, "total_assets": 130e9, "cash": None, "total_debt": 20e9,
        "long_term_debt": 20e9, "period_mix": ["2027-03-31"],
        "fields": {
            "equity": {"status": "ok", "value": 70e9, "tag": "StockholdersEquity",
                       "period_end": "2027-03-31", "form": "10-Q", "filed": "2027-05-01",
                       "accn": "0000000000-27-000001"},
            "cash": {"status": "unavailable", "value": None, "tag": None,
                     "period_end": None, "form": None, "filed": None, "accn": None},
        },
    }
    return bundle, last


def test_engine_fallback_labels_annual_cash_source():
    bundle, last = _bundle_with_annual_fallback()
    analysis = M.analyze(bundle)
    cash = analysis["evidence"]["metrics"]["cash"]
    assert cash["value"] == pytest.approx(last["cash"])
    assert cash["period"] == last["period_end"]
    assert cash["form"] == "10-K"
    assert cash["accn"] == "0000000000-26-000009"
    assert cash["filed"] == "2027-02-01"
    assert cash["source_basis"] == "annual_fiscal_year_end_fallback"
    assert cash["lineage_status"] == "same_filing"
    assert cash["raw_inputs"]["snapshot_as_of"] == "2027-03-31"
    assert cash["raw_inputs"]["cash_as_of"] == last["period_end"]


def test_engine_fallback_does_not_borrow_quarterly_identifiers():
    """연간 값의 계보가 없으면 10-Q 의 기간·서식을 빌려오지 않고 비워 둔다."""
    bundle, last = _bundle_with_annual_fallback(accn=None)
    last.pop("cash__accn", None)
    last.pop("cash__form", None)
    last.pop("cash__filed", None)
    analysis = M.analyze(bundle)
    cash = analysis["evidence"]["metrics"]["cash"]
    assert cash["value"] == pytest.approx(last["cash"])
    assert cash["period"] == last["period_end"]      # 스냅샷 기준일(2027-03-31)을 쓰지 않는다
    assert cash["accn"] is None
    assert cash["form"] is None
    assert cash["lineage_status"] == "incomplete"
    assert "accn" in cash["raw_inputs"]["lineage"]["missing"]
