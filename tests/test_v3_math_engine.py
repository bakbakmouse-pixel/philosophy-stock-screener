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
        # CapEx > OCF → 1986 OE 도 음수(유지 CapEx 도 같은 크기로 근거에 적혀 있다고 둔다)
        row["capex"] = row["ocf"] * 2
        row["maintenance_capex"] = row["ocf"] * 2
        row["maintenance_evidence"]["components"]["maintenance_capex"]["value"] = row["ocf"] * 2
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
    # 최신 분기 스냅샷이 없는 번들은 회계연도 말 잔액으로 물러나고 그 사실을 남긴다
    assert analysis["valuation"]["balance_sheet_basis"]["basis"] == "latest_fiscal_year_end"
    assert analysis["financials"]["balance_sheet"]["as_of"] == last["period_end"]


# ---------------------------------------------------------------------------
# 재무상태표 최신 분기(10-Q) 반영 — EV·부채상환연수·자기자본
# ---------------------------------------------------------------------------
def test_gate_and_valuation_use_latest_balance_sheet_snapshot():
    years = F.years(10)
    last = years[-1]
    snapshot = F.instant_snapshot_fixture(as_of="2026-09-30", form="10-Q",
                                          equity=-5e9, cash=40e9, total_debt=10e9,
                                          total_assets=500e9)
    bundle = F.company_bundle(years, price=100.0, shares_used=1e9, latest_bs=snapshot)
    analysis = M.analyze(bundle)

    # 자기자본은 회계연도 말이 아니라 최신 10-Q 잔액으로 판정한다.
    assert "NEGATIVE_EQUITY" in analysis["gate"]["fail_codes"]
    equity_check = next(c for c in analysis["gate"]["checks"] if c["code"] == "NEGATIVE_EQUITY")
    assert equity_check["value"] == pytest.approx(-5e9)
    assert "2026-09-30" in equity_check["detail"] and "10-Q" in equity_check["detail"]

    # EV 도 최신 10-Q 부채·현금을 쓴다(회계연도 말 21B/10B 가 아니라 10B/40B).
    assert analysis["valuation"]["enterprise_value"] == pytest.approx(100e9 + 10e9 - 40e9)
    basis = analysis["valuation"]["balance_sheet_basis"]
    assert basis["basis"] == "latest_balance_sheet_snapshot"
    assert basis["as_of"] == "2026-09-30"
    assert basis["total_debt"] == pytest.approx(10e9)

    # 부채상환연수 분자도 최신 잔액
    debt_check = next(c for c in analysis["gate"]["checks"] if c["code"] == "NET_DEBT_OVER_5X_NI")
    assert debt_check["value"] == pytest.approx(10e9 / (15e9 * (1.05 ** 7 + 1.05 ** 8 + 1.05 ** 9) / 3), rel=1e-3)

    # 재무건전성 점수도 최신 잔액(부채 10B/이익 15B → 만점 6, 현금 40B ≥ 부채 → 4)
    bs_component = analysis["moat"]["components"]["balance_sheet"]
    assert bs_component["raw_value"]["total_debt"] == pytest.approx(10e9)
    assert bs_component["raw_value"]["cash"] == pytest.approx(40e9)
    assert bs_component["raw_value"]["form"] == "10-Q"
    assert bs_component["score"] == pytest.approx(10.0)

    # meta: 손익 기준일과 재무상태표 기준일을 구분해 남긴다.
    assert analysis["meta"]["as_of"] == last["period_end"]
    assert analysis["meta"]["balance_sheet_as_of"] == "2026-09-30"
    assert analysis["meta"]["balance_sheet_form"] == "10-Q"


def test_negative_fiscal_year_equity_passes_when_latest_quarter_is_positive():
    years = F.years(10)
    years[-1]["equity"] = -5e9
    snapshot = F.instant_snapshot_fixture(as_of="2026-09-30", equity=70e9)
    analysis = M.analyze(F.company_bundle(years, latest_bs=snapshot))
    equity_check = next(c for c in analysis["gate"]["checks"] if c["code"] == "NEGATIVE_EQUITY")
    assert equity_check["status"] == "PASS"
    assert equity_check["value"] == pytest.approx(70e9)
    assert "NEGATIVE_EQUITY" not in analysis["gate"]["fail_codes"]


def test_snapshot_falls_back_per_field_when_partial():
    """10-Q 스냅샷에 자기자본만 있고 현금이 없으면 현금은 회계연도 말 값으로 매운다."""
    years = F.years(10)
    snapshot = F.instant_snapshot_fixture(as_of="2026-09-30", equity=70e9,
                                          cash=None, total_debt=None)
    analysis = M.analyze(F.company_bundle(years, latest_bs=snapshot))
    bs = analysis["financials"]["balance_sheet"]
    assert bs["equity"] == pytest.approx(70e9)
    assert bs["cash"] == pytest.approx(years[-1]["cash"])
    assert bs["total_debt"] == pytest.approx(years[-1]["long_term_debt"])


# ---------------------------------------------------------------------------
# 종합 판정 · 계약 필드
# ---------------------------------------------------------------------------
def test_verdict_labels_and_reason_codes_are_enum():
    for bundle in (F.company_bundle(), F.company_bundle(price=None), F.company_bundle(risk_free=None)):
        analysis = M.analyze(bundle)
        assert analysis["verdict"]["label"] in {"PASS", "WATCH", "HOLD", "FAIL"}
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


def test_insufficient_data_returns_hold_with_code():
    bundle = F.company_bundle([])
    analysis = M.analyze(bundle)
    assert analysis["verdict"]["label"] == "HOLD"
    assert analysis["verdict"]["reason_codes"] == ["INSUFFICIENT_DATA"]
    assert analysis["moat"] is None
