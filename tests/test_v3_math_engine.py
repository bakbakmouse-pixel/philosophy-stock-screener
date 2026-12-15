"""v3 수학 엔진 단위 테스트 — 공식·하드 필터·N/A 폴백·판정.

모든 입력은 `tests/v3_factories.py` 의 가상 데이터다(실제 기업 데이터 아님).
"""
from __future__ import annotations

import math

import pytest

import v3_factories as F
from screener_v3 import config, math_engine as M


# ---------------------------------------------------------------------------
# 파생 지표 공식
# ---------------------------------------------------------------------------
def test_roic_roe_gpa_formulas():
    years = [F.year("2025-12-31", operating_income=100e9, pretax=100e9, tax=21e9,
                    equity=400e9, cash=50e9, debt_noncurrent=100e9, debt_current=0.0,
                    gross_profit=200e9, revenue=500e9, total_assets=800e9,
                    net_income=79e9, shares=1e9)]
    derived = M.derive_years(years, F.company_bundle(years)["financials"]["flows"])
    row = derived[-1]

    # NOPAT = 100 × (1 − 21/100) = 79 ; IC = 100 + 400 − 50 = 450
    assert row["tax_rate"] == pytest.approx(0.21)
    assert row["tax_rate_source"] == "effective"
    assert row["nopat"] == pytest.approx(79e9)
    assert row["invested_capital"] == pytest.approx(450e9)
    assert row["roic"] == pytest.approx(79e9 / 450e9)
    # 단일 연도이므로 평균자기자본 = 기말자기자본
    assert row["roe"] == pytest.approx(79e9 / 400e9)
    assert row["gpa"] == pytest.approx(200e9 / 800e9)
    assert row["gpm"] == pytest.approx(0.4)
    assert row["opm"] == pytest.approx(0.2)
    assert row["owner_earnings"] == pytest.approx(18e9 - 3e9)


def test_tax_rate_falls_back_to_statutory_and_flags():
    years = [F.year("2025-12-31", pretax=None, tax=None)]
    derived = M.derive_years(years, F.company_bundle(years)["financials"]["flows"])
    assert derived[-1]["tax_rate"] == pytest.approx(config.STATUTORY_TAX_RATE)
    assert derived[-1]["tax_rate_source"] == "statutory_assumption"


def test_margin_trend_slope_detects_improvement():
    years = []
    for i, year_end in enumerate(["2021-12-31", "2022-12-31", "2023-12-31", "2024-12-31"]):
        opm = 0.10 + 0.02 * i           # 연 +2%p 개선
        years.append(F.year(year_end, revenue=100e9, operating_income=opm * 100e9,
                            gross_profit=(opm + 0.2) * 100e9))
    bundle = F.company_bundle(years)
    analysis = M.analyze(bundle)
    raw = analysis["moat"]["components"]["margins"]["raw_value"]
    assert raw["opm_slope_per_year"] == pytest.approx(0.02, abs=1e-6)
    assert "DECLINING_MARGIN" not in analysis["moat"]["notes"]


def test_linear_slope_requires_three_points():
    assert M._slope([1, 2]) is None
    # (0,1), (2,3), (4,5) → 기울기 1.0/년
    assert M._slope([1, None, 3, None, 5]) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# 하드 필터
# ---------------------------------------------------------------------------
def _gate_for(years, ttm_ni=15e9, split_adjusted=True):
    derived = M.derive_years(years, F.company_bundle(years)["financials"]["flows"])
    return M.hard_gate(derived, ttm_ni, shares_split_adjusted=split_adjusted)


def test_gate_passes_clean_company():
    gate = _gate_for(F.years(10))
    assert gate["status"] == "PASS"
    assert gate["fail_codes"] == []


def test_gate_fails_on_frequent_losses():
    years = F.years(10)
    for idx in (2, 4, 6):
        years[idx]["net_income"] = -1e9
    gate = _gate_for(years)
    check = next(c for c in gate["checks"] if c["code"] == "FREQUENT_LOSSES")
    assert check["status"] == "FAIL"
    assert gate["fail_codes"] == ["FREQUENT_LOSSES"]


def test_gate_fails_on_debt_payback_over_5x():
    years = F.years(10, growth=0.0, debt_noncurrent=60e9, debt_current=5e9)   # 부채 65B / 이익 15B ≈ 4.3
    gate = _gate_for(years, ttm_ni=15e9)
    assert next(c for c in gate["checks"] if c["code"] == "NET_DEBT_OVER_5X_NI")["status"] == "PASS"

    years2 = F.years(10, growth=0.0, debt_noncurrent=90e9, debt_current=5e9)  # 95B / 15B ≈ 6.3
    gate2 = _gate_for(years2, ttm_ni=15e9)
    assert "NET_DEBT_OVER_5X_NI" in gate2["fail_codes"]


def test_gate_fails_a_company_with_negative_equity():
    years = F.years(10)
    years[-1]["equity"] = -5e9
    gate = _gate_for(years)
    assert "NEGATIVE_EQUITY" in gate["fail_codes"]


def test_gate_fails_on_dilution_above_two_percent():
    years = F.years(10)
    for i, row in enumerate(years):
        row["diluted_shares"] = 1e9 * (1.03 ** i)    # 연 3% 희석
    gate = _gate_for(years)
    assert "SHARE_DILUTION" in gate["fail_codes"]
    assert gate["share_cagr"] == pytest.approx(0.03, rel=1e-3)


def test_gate_holds_dilution_when_split_adjustment_missing_and_jump_is_large():
    years = F.years(10)
    for row in years[5:]:
        row["diluted_shares"] = 1e9 * 4              # 4:1 분할처럼 보이는 급변
    gate = _gate_for(years, split_adjusted=False)
    check = next(c for c in gate["checks"] if c["code"] == "SHARE_DILUTION")
    assert check["status"] == "UNAVAILABLE"
    assert gate["fail_codes"] == []


def test_gate_marks_loss_ratio_unavailable_with_too_few_years():
    gate = _gate_for(F.years(3))
    check = next(c for c in gate["checks"] if c["code"] == "FREQUENT_LOSSES")
    assert check["status"] == "UNAVAILABLE"
    assert "INSUFFICIENT_DATA" in gate["warnings"]


# ---------------------------------------------------------------------------
# 해자 점수
# ---------------------------------------------------------------------------
def test_moat_components_carry_raw_score_max_and_weight():
    analysis = M.analyze(F.company_bundle())
    moat = analysis["moat"]
    for key, block in moat["components"].items():
        assert set(("raw_value", "score", "max_score", "weight", "formula")) <= set(block)
        assert block["max_score"] == config.MOAT_WEIGHTS[key]
        assert block["weight"] == pytest.approx(block["max_score"] / 100)
    assert 0 <= moat["total_score"] <= 100
    assert moat["coverage"] == pytest.approx(1.0)


def test_missing_component_is_excluded_from_denominator_not_zeroed():
    years = F.years(10)
    for row in years:
        row["gross_profit"] = None
    analysis = M.analyze(F.company_bundle(years))
    gpa = analysis["moat"]["components"]["gp_over_assets"]
    assert gpa["score"] is None
    assert analysis["moat"]["coverage"] == pytest.approx(
        sum(w for k, w in config.MOAT_WEIGHTS.items() if k != "gp_over_assets") / 100)
    assert "moat.components.gp_over_assets.score" in analysis["null_fields"]


def test_roic_stdev_penalty_lowers_score():
    steady = F.years(10)
    shaky = F.years(10)
    for i, row in enumerate(shaky):
        row["operating_income"] = (5e9 if i % 2 else 40e9)
    steady_score = M.analyze(F.company_bundle(steady))["moat"]["components"]["roic"]["score"]
    shaky_score = M.analyze(F.company_bundle(shaky))["moat"]["components"]["roic"]["score"]
    assert shaky_score < steady_score


# ---------------------------------------------------------------------------
# 밸류에이션 · DCF
# ---------------------------------------------------------------------------
def test_dcf_value_matches_closed_form():
    oe, g, r, tg, n = 100.0, 0.0, 0.10, 0.02, 10
    expected = sum(oe / (1 + r) ** t for t in range(1, n + 1))
    expected += (oe * (1 + tg) / (r - tg)) / (1 + r) ** n
    assert M.dcf_value(oe, g, r, tg, n) == pytest.approx(expected)


def test_dcf_requires_positive_owner_earnings_and_rate_above_terminal():
    assert M.dcf_value(-5, 0.03, 0.09, 0.025, 10) is None
    assert M.dcf_value(100, 0.03, 0.01, 0.025, 10) is None


def test_valuation_is_null_when_price_missing():
    bundle = F.company_bundle(price=None)
    analysis = M.analyze(bundle)
    val = analysis["valuation"]
    assert val["price"] is None
    assert val["owner_earnings_yield"] is None
    assert val["dcf"]["status"] == "ok"          # OE·금리는 있으므로 내재가치는 계산된다
    assert val["dcf"]["intrinsic_value_per_share"]["base"] is not None
    assert val["dcf"]["safety_margin"]["base"] is None
    assert "MISSING_MARKET_PRICE" in analysis["verdict"]["reason_codes"]


def test_valuation_dcf_unavailable_without_risk_free():
    bundle = F.company_bundle(risk_free=None)
    analysis = M.analyze(bundle)
    dcf = analysis["valuation"]["dcf"]
    assert dcf["status"] == "unavailable"
    assert dcf["reason"] == "MISSING_RISK_FREE"
    assert dcf["intrinsic_value_per_share"]["base"] is None
    assert analysis["verdict"]["safety_margin"] is None


def test_dcf_unavailable_when_owner_earnings_negative():
    years = F.years(10)
    for row in years:
        row["capex"] = row["ocf"] * 2          # CapEx > OCF
    bundle = F.company_bundle(years)
    analysis = M.analyze(bundle)
    assert analysis["valuation"]["dcf"]["reason"] == "NEGATIVE_OWNER_EARNINGS"


def test_owner_earnings_yield_and_spread_math():
    bundle = F.company_bundle(F.years(10, growth=0.0), price=100.0, shares_used=1e9,
                              risk_free=0.05)
    # OE TTM = 18B − 3B = 15B, 시총 100B → 15%
    analysis = M.analyze(bundle)
    assert analysis["valuation"]["owner_earnings_yield"] == pytest.approx(0.15)
    assert analysis["valuation"]["owner_earnings_spread"] == pytest.approx(0.10)


def test_ev_over_ebit_uses_market_cap_plus_debt_minus_cash():
    years = F.years(10)
    bundle = F.company_bundle(years, price=100.0, shares_used=1e9)
    analysis = M.analyze(bundle)
    last = years[-1]
    ev = 100e9 + last["long_term_debt"] - last["cash"]
    assert analysis["valuation"]["enterprise_value"] == pytest.approx(ev)
    assert analysis["valuation"]["ev_over_ebit"] == pytest.approx(ev / last["operating_income"], rel=1e-3)


# ---------------------------------------------------------------------------
# 종합 판정 · 계약 필드
# ---------------------------------------------------------------------------
def test_verdict_labels_and_reason_codes_are_enum():
    for bundle in (F.company_bundle(), F.company_bundle(price=None), F.company_bundle(risk_free=None)):
        analysis = M.analyze(bundle)
        assert analysis["verdict"]["label"] in {"PASS", "WATCH", "FAIL"}
        assert set(analysis["verdict"]["reason_codes"]) <= set(config.REASON_CODES)
        for code in analysis["verdict"]["reason_codes"]:
            assert config.REASON_CODES[code]["severity"] in {"fail", "warning", "info", "error"}


def test_contract_fields_present():
    analysis = M.analyze(F.company_bundle())
    assert analysis["units"] == {"money": "USD", "ratio": "decimal", "shares": "count",
                                 "dates": "ISO-8601"}
    meta = analysis["meta"]
    for key in ("as_of", "source", "observed_at", "is_delayed", "api_status", "sources"):
        assert key in meta
    assert meta["sources"]["financials"]["as_of"] == analysis["financials"]["years"][-1]["period_end"]
    assert analysis["financials"]["ttm"]["basis_type"] in {"TTM_PLUS_10K", "10K_ONLY"}
    assert analysis["financials"]["shares_basis"]["tag"]
    assert analysis["financials"]["shares_basis"]["as_of"]
    assert analysis["scores"]["total_score"] == analysis["verdict"]["total_score"]
    # 숫자 필드에 문자열 "N/A" 가 섞이지 않는다
    def walk(node):
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        else:
            assert node != "N/A"
    walk(analysis)


def test_insufficient_data_returns_fail_with_code():
    bundle = F.company_bundle([])
    analysis = M.analyze(bundle)
    assert analysis["verdict"]["label"] == "FAIL"
    assert analysis["verdict"]["reason_codes"] == ["INSUFFICIENT_DATA"]
    assert analysis["moat"] is None
