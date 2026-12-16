"""v3.1 evidence 블록 테스트 — tag·period·filed·formula·raw_inputs·verification_status.

모든 입력은 `tests/v3_factories.py` 의 가상 데이터다(실제 기업 데이터 아님).
"""
from __future__ import annotations

import pytest

import v3_factories as F
from screener_v3 import data, math_engine as M

REQUIRED_KEYS = {"tag", "period", "filed", "formula", "raw_inputs", "verification_status"}
STATUS_ENUM = {"verified", "value_present", "mismatch", "NOT_EVALUABLE"}
EXPECTED_METRICS = {"revenue", "operating_income", "net_income", "ocf", "capex",
                    "owner_earnings", "equity", "long_term_debt", "cash"}


def _bundle_from_payload(payload, *, price=100.0, shares_used=1e9, risk_free=0.045,
                         latest_bs=None):
    """data.extract_financials 결과를 math_engine.analyze 입력 모양으로 감싼다."""
    fin = data.extract_financials(payload)
    last = fin["years"][-1]
    market_cap = price * shares_used if (price and shares_used) else None
    return {
        "ticker": "TEST", "cik": 999999, "company_name": "Test Fixture Inc.",
        "status": {
            "sec_companyfacts": {"api_status": "ok", "source": "TEST_FIXTURE",
                                 "source_url": "test://fixture",
                                 "observed_at": "2026-12-15T00:00:00+00:00",
                                 "is_delayed": False, "error": None},
            "market_price": {"api_status": "ok", "source": "TEST_FIXTURE",
                             "source_url": "test://price",
                             "observed_at": "2026-12-15T00:00:00+00:00",
                             "as_of": "2026-12-12T21:00:00+00:00", "is_delayed": True,
                             "note": "test", "error": None},
            "risk_free_10y": {"api_status": "ok", "source": "TEST_FIXTURE",
                              "source_url": "test://rf",
                              "observed_at": "2026-12-15T00:00:00+00:00",
                              "as_of": "2026-12-14", "is_delayed": True,
                              "cross_check": None, "warnings": [], "error": None},
        },
        "financials": {**fin, "latest_bs": latest_bs or fin["latest_bs"]},
        "market": {
            "price": price, "price_currency": "USD",
            "price_as_of": "2026-12-12T21:00:00+00:00", "price_is_delayed": True,
            "price_source": "TEST_FIXTURE", "market_cap": market_cap,
            "market_cap_basis": "latest_reported_diluted_shares" if market_cap else None,
            "market_cap_basis_note": "test", "shares_used": shares_used,
            "shares_period_end": last["period_end"],
            "shares_basis": {"tag": "TEST_diluted", "source": "TEST_FIXTURE",
                             "as_of": last["period_end"], "value": shares_used,
                             "basis": "latest_reported_diluted_shares", "form": "10-K",
                             "used_for": "market_cap", "alternative": None},
            "risk_free_10y": risk_free, "risk_free_basis": "TEST_FIXTURE",
            "risk_free_as_of": "2026-12-14", "risk_free_cross_check": None,
        },
        "null_fields": [], "error": None,
    }


def test_evidence_has_all_nine_metrics_with_required_fields():
    analysis = M.analyze(_bundle_from_payload(F.companyfacts_payload()))
    evidence = analysis["evidence"]
    assert set(evidence["metrics"]) == EXPECTED_METRICS
    assert evidence["verification_status_enum"] == ["verified", "value_present", "mismatch", "NOT_EVALUABLE"]
    for name, item in evidence["metrics"].items():
        assert REQUIRED_KEYS <= set(item), name
        assert item["verification_status"] in STATUS_ENUM
        assert item["formula"], name
        assert isinstance(item["raw_inputs"], dict)
        assert isinstance(item["checks"], list)


def test_evidence_carries_real_tag_period_and_filed_from_companyfacts():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=True)
    analysis = M.analyze(_bundle_from_payload(payload))
    metrics = analysis["evidence"]["metrics"]

    revenue = metrics["revenue"]
    assert revenue["tag"] == "RevenueFromContractWithCustomerExcludingAssessedTax"
    assert revenue["period"] == "2026-03-31"          # 최신 10-Q YTD 기준 TTM
    assert revenue["filed"] == "2026-05-01"           # 그 값을 제출한 10-Q
    assert revenue["raw_inputs"]["method"] == "fy_plus_ytd_minus_prior_ytd"
    assert revenue["raw_inputs"]["components"]["ytd_period_end"] == "2026-03-31"
    assert revenue["verification_status"] == "verified"

    # 장부 잔액은 최신 공시(10-K FY2025) 시점·제출일이 그대로 붙는다.
    equity = metrics["equity"]
    assert equity["tag"] == "StockholdersEquity"
    assert equity["period"] == "2025-12-31"
    assert equity["filed"] == "2026-02-14"   # FY2025(2025-12-31) + 45일 제출
    assert equity["value"] == pytest.approx(60e9 * 1.05 ** 4)


def test_ttm_component_check_passes_on_internally_consistent_data():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=True)
    metrics = M.analyze(_bundle_from_payload(payload))["evidence"]["metrics"]
    check = next(c for c in metrics["net_income"]["checks"] if c["check"] == "ttm_components_sum")
    assert check["status"] == "pass"
    assert check["expected"] == pytest.approx(check["actual"])


def test_owner_earnings_mismatch_is_flagged_and_warned():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=False)
    fin = data.extract_financials(payload)
    years = F.years(5, start_year=2021, end_month_day="12-31")
    derived = M.derive_years(years, fin["flows"])
    per_metric = {name: {"value": block.get("value"), "period_end": block.get("period_end"),
                         "method": block.get("method"), "basis_type": block.get("basis_type"),
                         "ttm_quarters": block.get("ttm_quarters") or [], "tag": block.get("tag")}
                  for name, block in fin["ttm"].items()}
    ocf = per_metric["ocf"]["value"]
    capex = per_metric["capex"]["value"]
    # OCF − CapEx 와 owner_earnings 가 어긋난 입력을 일부러 만든다.
    ttm = {"owner_earnings": ocf - capex + 5e9, "per_metric": per_metric}
    evidence = M.build_evidence(fin, ttm, fin["latest_bs"], derived)
    item = evidence["metrics"]["owner_earnings"]
    assert item["verification_status"] == "mismatch"
    assert next(c for c in item["checks"] if c["check"] == "ocf_minus_capex")["status"] == "fail"
    warning = evidence["summary"]["warnings"]
    assert warning and warning[0]["code"] == "EVIDENCE_MISMATCH"
    assert warning[0]["metric"] == "owner_earnings"
    assert evidence["summary"]["mismatch"] == 1


def test_gross_profit_above_revenue_is_flagged_as_mismatch():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=False)
    gaap = payload["facts"]["us-gaap"]
    for row in gaap["GrossProfit"]["units"]["USD"]:
        row["val"] = row["val"] * 10          # 매출보다 큰 매출총이익 → 단위/태그 오류
    analysis = M.analyze(_bundle_from_payload(payload))
    revenue = analysis["evidence"]["metrics"]["revenue"]
    assert revenue["verification_status"] == "mismatch"
    assert next(c for c in revenue["checks"] if c["check"] == "gross_profit_le_revenue")["status"] == "fail"


def test_missing_balance_sheet_falls_back_to_fiscal_year_end():
    bundle = _bundle_from_payload(F.companyfacts_payload())
    bundle["financials"]["latest_bs"] = {"status": "unavailable", "as_of": None}
    analysis = M.analyze(bundle)
    metrics = analysis["evidence"]["metrics"]
    for name in ("equity", "long_term_debt", "cash"):
        # v3.3.3 P0-2: checks 가 비어 있는(전부 skipped) 잔액은 verified 가 아니라 value_present 이다.
        assert metrics[name]["verification_status"] == "value_present"
        assert metrics[name]["checks"] == [] or all(c["status"] != "pass" for c in metrics[name]["checks"])
        assert metrics[name]["raw_inputs"]["basis"] == "latest_fiscal_year_end"
        assert metrics[name]["period"] == "2025-12-31"


def test_absent_metric_is_not_evaluable_never_zero():
    years = F.years(10)
    for row in years:
        row["equity"] = None
        row["cash"] = None
    bundle = F.company_bundle(years)
    bundle["financials"]["latest_bs"] = {"status": "unavailable", "as_of": None}
    analysis = M.analyze(bundle)
    metrics = analysis["evidence"]["metrics"]
    for name in ("equity", "cash"):
        assert metrics[name]["value"] is None
        assert metrics[name]["verification_status"] == "NOT_EVALUABLE"
        assert metrics[name]["reason"]
    assert analysis["evidence"]["summary"]["not_evaluable"] >= 2


def test_debt_components_mismatch_is_flagged():
    snapshot = F.instant_snapshot_fixture(as_of="2026-09-30", form="10-Q", total_debt=10e9)
    snapshot["fields"] = {
        "equity": {"status": "ok", "value": 60e9, "tag": "StockholdersEquity",
                   "period_end": "2026-09-30", "form": "10-Q", "filed": "2026-11-01"},
        "long_term_debt_noncurrent": {"status": "ok", "value": 4e9,
                                      "tag": "LongTermDebtNoncurrent",
                                      "period_end": "2026-09-30", "form": "10-Q",
                                      "filed": "2026-11-01"},
        "long_term_debt_current": {"status": "ok", "value": 1e9,
                                   "tag": "LongTermDebtCurrent",
                                   "period_end": "2026-09-30", "form": "10-Q",
                                   "filed": "2026-11-01"},
        "cash": {"status": "ok", "value": 5e9, "tag": "CashAndCashEquivalentsAtCarryingValue",
                 "period_end": "2026-09-30", "form": "10-Q", "filed": "2026-11-01"},
    }
    analysis = M.analyze(F.company_bundle(F.years(10), latest_bs=snapshot))
    item = analysis["evidence"]["metrics"]["long_term_debt"]
    assert item["verification_status"] == "mismatch"
    check = next(c for c in item["checks"] if c["check"] == "debt_components_sum")
    assert check["status"] == "fail"
    assert check["expected"] == pytest.approx(5e9)
    assert check["actual"] == pytest.approx(10e9)


def test_missing_metric_value_is_not_evaluable_not_zero():
    years = F.years(10)
    for row in years:
        row["capex"] = None
    analysis = M.analyze(F.company_bundle(years))
    capex = analysis["evidence"]["metrics"]["capex"]
    assert capex["value"] is None
    assert capex["verification_status"] == "NOT_EVALUABLE"
    assert analysis["evidence"]["metrics"]["owner_earnings"]["verification_status"] == "NOT_EVALUABLE"


def test_evidence_values_match_the_analysis_numbers():
    analysis = M.analyze(_bundle_from_payload(F.companyfacts_payload()))
    metrics = analysis["evidence"]["metrics"]
    assert "value_present" in analysis["evidence"]["summary"]
    ttm = analysis["financials"]["ttm"]
    assert metrics["revenue"]["value"] == pytest.approx(ttm["revenue"])
    assert metrics["operating_income"]["value"] == pytest.approx(ttm["operating_income"])
    assert metrics["net_income"]["value"] == pytest.approx(ttm["net_income"])
    assert metrics["ocf"]["value"] == pytest.approx(ttm["ocf"])
    assert metrics["capex"]["value"] == pytest.approx(ttm["capex"])
    assert metrics["owner_earnings"]["value"] == pytest.approx(
        ttm["ocf"] - ttm["capex"])
    balance = analysis["financials"]["balance_sheet"]
    assert metrics["equity"]["value"] == pytest.approx(balance["equity"])
    assert metrics["long_term_debt"]["value"] == pytest.approx(balance["total_debt"])
    assert metrics["cash"]["value"] == pytest.approx(balance["cash"])


def test_evidence_present_even_without_financials():
    analysis = M.analyze(F.company_bundle([]))
    assert analysis["evidence"]["summary"]["total"] == len(EXPECTED_METRICS)
    assert analysis["evidence"]["summary"]["not_evaluable"] == len(EXPECTED_METRICS)
    assert analysis["evidence"]["summary"]["mismatch"] == 0


def test_analysis_reports_schema_and_data_versions():
    from screener_v3 import config
    analysis = M.analyze(F.company_bundle())
    assert analysis["schema_version"] == config.SCHEMA_VERSION
    assert analysis["data_version"] == config.DATA_VERSION
    assert analysis["evidence"]["filed_cutoff"] is None
