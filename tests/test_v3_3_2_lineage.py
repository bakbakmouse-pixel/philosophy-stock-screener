"""v3.3.2 — 결함 2건(ROIC 표준편차 페널티 스케일·커버리지 하한) + 수치별 source_lineage.

모든 입력은 `tests/v3_factories.py` 의 가상 데이터(또는 가상 companyfacts)다.
"""
from __future__ import annotations

import math

import pytest

import v3_factories as F
from screener_v3 import config, data, edgar, math_engine as M


# ---------------------------------------------------------------------------
# 결함① — ROIC 표준편차 페널티 스케일(0.08) 경계 4케이스
# ---------------------------------------------------------------------------
def test_roic_stdev_penalty_scale_is_decimal():
    assert config.ROIC_STDEV_PENALTY_PP == 0.08


def _derived_with_roic_stdev(stdev: float) -> list[dict]:
    years = F.years(10)
    derived = M.derive_years(years, F.company_bundle(years)["financials"]["flows"])
    if stdev == 0:
        values = [0.30] * 10
    else:
        # 5개 +d, 5개 -d → 표본표준편차 = d * sqrt(10/9)
        d = stdev * math.sqrt(9.0 / 10.0)
        values = [0.30 + d] * 5 + [0.30 - d] * 5
    for row, value in zip(derived, values):
        row["roic"] = value
    assert M._stdev([row["roic"] for row in derived]) == pytest.approx(stdev)
    return derived


@pytest.mark.parametrize("stdev, expected_penalty", [
    (0.00, 0.0),    # 변동 없음 → 감점 0
    (0.04, 2.5),    # 0.04 / 0.08 × 5 = 2.5
    (0.08, 5.0),    # 0.08 / 0.08 × 5 = 5 (최대 감점)
    (0.16, 5.0),    # 상한(최대 5점)에서 캡
])
def test_roic_stdev_penalty_boundary_cases(stdev, expected_penalty):
    derived = _derived_with_roic_stdev(stdev)
    moat = M.moat_score(derived, {"net_income": 15e9, "owner_earnings": 15e9},
                        {"share_cagr": -0.01})
    component = moat["components"]["roic"]
    assert component["raw_value"]["stdev"] == pytest.approx(stdev)
    # 평균 0.30 → ROIC 수준 점수 25 만점, 최저 ROIC ≥ 0.05(최저 감점 없음)
    assert component["score"] == pytest.approx(25.0 - expected_penalty)


# ---------------------------------------------------------------------------
# 결함② — 커버리지 하한(잠정 0.60) 미만이면 PASS 차단(WATCH 이하) + LOW_COVERAGE
# ---------------------------------------------------------------------------
def _verdict_for_coverage(coverage):
    gate = {"status": "PASS", "fail_codes": [], "warnings": [], "share_cagr": 0.0}
    moat = {"total_score": 90.0, "coverage": coverage, "min_coverage": config.MIN_MOAT_COVERAGE,
            "coverage_ok": coverage >= config.MIN_MOAT_COVERAGE, "notes": [], "components": {}}
    # 2단계 판정 규약: PASS 는 base ≥ 20% + 스트레스 5종 ≥ 0% + A·B 교차검증 충족이 모두 필요하다.
    val = {"owner_earnings_spread": 0.10,
           "dcf": {"status": "ok",
                   "safety_margin": {"base": 0.50, "conservative": 0.10},
                   "stress_checks": {name: {"margin": 0.10, "floor": 0.0, "status": "pass"}
                                     for name in ("bear", "terminal_growth_0", "discount_plus_1pp",
                                                  "proxy_ab_low", "oe_3y_average")},
                   "cross_check": {"both_present": True, "straddles_safety_margin": False,
                                   "status": "ok"},
                   "period_checks": {"split_3y_5y": False, "pass_only_at_10y": False}}}
    return M.verdict(gate, moat, val)


def test_coverage_at_floor_allows_pass_and_exposes_thresholds():
    verdict = _verdict_for_coverage(config.MIN_MOAT_COVERAGE)
    assert verdict["label"] == "PASS"
    assert "UNDERVALUED_QUALITY" in verdict["reason_codes"]
    assert "LOW_COVERAGE" not in verdict["reason_codes"]
    assert verdict["thresholds"]["coverage"] == pytest.approx(config.MIN_MOAT_COVERAGE)
    assert verdict["thresholds"]["min_coverage"] == pytest.approx(config.MIN_MOAT_COVERAGE)


def test_coverage_below_floor_holds_and_adds_low_coverage():
    below = config.MIN_MOAT_COVERAGE - 0.001
    verdict = _verdict_for_coverage(below)
    assert verdict["label"] == "HOLD"
    assert verdict["label"] in {"PASS", "WATCH", "HOLD", "FAIL"}
    assert verdict["label"] != "NOT_EVALUABLE"
    assert verdict["total_score"] is None
    assert verdict["quality_score"] == pytest.approx(90.0)
    assert "LOW_COVERAGE" in verdict["reason_codes"]
    assert "UNDERVALUED_QUALITY" not in verdict["reason_codes"]
    assert "INSUFFICIENT_DATA" in verdict["reason_codes"]
    assert verdict["thresholds"]["coverage"] == pytest.approx(below)
    assert verdict["thresholds"]["min_coverage"] == pytest.approx(config.MIN_MOAT_COVERAGE)
    assert config.REASON_CODES["LOW_COVERAGE"]["severity"] in {"fail", "warning", "info", "error"}


def test_analyze_low_coverage_holds_but_keeps_quality_score():
    years = F.years(10)
    for row in years:
        row["operating_income"] = None
        row["gross_profit"] = None       # roic·gp_over_assets·margins 점수 없음 → coverage 0.50
    analysis = M.analyze(F.company_bundle(years, price=50.0))
    moat = analysis["moat"]
    verdict = analysis["verdict"]
    assert moat["coverage"] == pytest.approx(0.50)
    assert moat["coverage_ok"] is False
    assert analysis["verdict"]["label"] == "HOLD"
    assert "LOW_COVERAGE" in verdict["reason_codes"]
    assert verdict["total_score"] is None
    assert verdict["quality_score"] is not None
    assert verdict["thresholds"]["coverage"] == pytest.approx(0.50)
    assert verdict["thresholds"]["min_coverage"] == pytest.approx(config.MIN_MOAT_COVERAGE)


def test_analyze_at_floor_coverage_is_not_capped():
    years = F.years(10)
    for row in years:
        row["operating_income"] = None   # roic·margins 점수 없음 → coverage 0.60 (하한과 같음)
    analysis = M.analyze(F.company_bundle(years, price=50.0))
    assert analysis["moat"]["coverage"] == pytest.approx(0.60)
    assert "LOW_COVERAGE" not in analysis["verdict"]["reason_codes"]


# ---------------------------------------------------------------------------
# 출처 계보 — edgar accn·analyze source_lineage·evidence accn
# ---------------------------------------------------------------------------
def _bundle_from_payload(payload, *, price=100.0, shares_used=1e9, risk_free=0.045):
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
        "financials": fin,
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


def test_latest_instant_series_and_unavailable_include_accn():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=True)
    gaap = payload["facts"]["us-gaap"]
    series = edgar.latest_instant_series(gaap, config.INSTANT_TAGS["equity"], "USD")
    assert series["status"] == "ok"
    assert series["accn"] == "0000000000-26-000002"
    missing = edgar.latest_instant_series(gaap, ["NoSuchTag"], "USD")
    assert missing["status"] == "unavailable"
    assert "accn" in missing and missing["accn"] is None


def test_analyze_source_lineage_is_per_year_array_with_tag_accn_form_filed_period():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=True)
    analysis = M.analyze(_bundle_from_payload(payload))

    roic = analysis["moat"]["components"]["roic"]["source_lineage"]
    assert isinstance(roic, list) and len(roic) >= 5
    required = {"tag", "accn", "form", "filed", "period_end"}
    for entry in roic:
        assert required <= set(entry)
    periods = {e["period_end"] for e in roic}
    accns = {e["accn"] for e in roic if e["accn"]}
    assert len(periods) >= 5            # 단일 accn 대표가 아니라 연도별 배열
    assert len(accns) >= 2              # 유동·비유동 잔액은 다른 접수번호
    assert "OperatingIncomeLoss" in {e["tag"] for e in roic}
    assert "StockholdersEquity" in {e["tag"] for e in roic}
    assert roic[0]["accn"] == "0000000000-26-000001"
    assert roic[0]["period_end"] == "2025-12-31"

    # 모든 moat 컴포넌트·gate 검사에 source_lineage 배열이 붙는다
    for key, comp in analysis["moat"]["components"].items():
        assert isinstance(comp["source_lineage"], list), key
    for check in analysis["gate"]["checks"]:
        assert isinstance(check["source_lineage"], list), check["code"]

    # valuation·최상위 지표 계보
    assert analysis["valuation"]["source_lineage"]["price"][0]["period_end"] == "2026-12-12"
    assert len(analysis["valuation"]["source_lineage"]["owner_earnings_ttm"]) == 2
    assert analysis["source_lineage"]["roic_mean"] == roic
    assert isinstance(analysis["source_lineage"]["total_score"], list)


def test_evidence_metrics_carry_accn_and_source_lineage():
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=True)
    metrics = M.analyze(_bundle_from_payload(payload))["evidence"]["metrics"]
    revenue = metrics["revenue"]
    assert revenue["accn"] == "0000000000-26-000001"
    assert revenue["source_lineage"][0] == {
        "tag": "RevenueFromContractWithCustomerExcludingAssessedTax",
        "accn": "0000000000-26-000001", "form": "10-Q", "filed": "2026-05-01",
        "period_end": "2026-03-31",
    }
    equity = metrics["equity"]
    assert equity["accn"] == "0000000000-26-000002"
    assert equity["source_lineage"][0]["tag"] == "StockholdersEquity"
    debt = metrics["long_term_debt"]
    assert len(debt["source_lineage"]) >= 2      # 비유동 + 유동 + 단기차입 각각의 태그
    for item in metrics.values():
        assert "accn" in item
        assert isinstance(item["source_lineage"], list)
