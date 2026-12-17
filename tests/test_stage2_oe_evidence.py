"""2단계 PASS 신뢰성 — 1986 Owner Earnings 근거·HOLD/FAIL 우선순위 회귀 테스트.

여기서 고정하는 규칙
1. 1986 OE = 보고이익 + D&A(SBC 제외) − 유지 CapEx − 유지 운전자본.
   유지 CapEx·유지 운전자본은 **출처·기간이 있는 공시 근거**가 있을 때만 쓴다.
   근거가 없으면 0·추정치로 채우지 않고 OE = N/A → PASS 보류(HOLD).
2. 확인된 FAIL(하드 게이트 탈락)은 근거가 비어 있어도 FAIL 로 유지한다(HOLD 로 덮지 않음).
3. PASS 는 base 안전마진 ≥ 20% 이고 스트레스 5종(bear·영구성장 0%·할인율 r0+1%p·
   A/B 낮은 쪽·OE 3년 평균) 각각 ≥ 0% 이며 A·B 교차검증이 모두 있을 때만 준다.
4. HOLD 는 '근거 부족(evidence)'과 '가정 민감도(assumption)'로 나눠 사유를 남긴다.

값은 가상이며 실제 공시가 아니다(단, §V·INTU·ADBE 는 2-2 문서에 기록된 실제 공시 값을
그대로 넣은 경계 회귀다).
"""
import copy
import pytest

import v3_factories as F
from screener_v3 import config, data, maintenance, math_engine as M


# ---------------------------------------------------------------------------
# 도우미
# ---------------------------------------------------------------------------
def _bundle_without_evidence(**kwargs):
    years = F.years(10)
    for row in years:
        row.pop("maintenance_evidence", None)
        row.pop("maintenance_capex", None)
        row.pop("maintenance_working_capital", None)
    return F.company_bundle(years, **kwargs), years


def _dcf_ok(**overrides):
    """verdict() 에 직접 넣는 최소 dcf 블록 — 기본은 PASS 조건을 모두 충족한다."""
    block = {
        "status": "ok",
        "safety_margin": {"base": 0.30, "conservative": 0.05},
        "stress_checks": {name: {"margin": 0.05, "floor": 0.0, "status": "pass"}
                          for name in ("bear", "terminal_growth_0", "discount_plus_1pp",
                                       "proxy_ab_low", "oe_3y_average")},
        "cross_check": {"both_present": True, "straddles_safety_margin": False, "status": "ok"},
        "period_checks": {"split_3y_5y": False, "pass_only_at_10y": False},
        "assumption_sensitive": False,
    }
    block.update(overrides)
    return block


def _verdict(dcf, *, total=90.0, gate_status="PASS", coverage=1.0, missing_core=None):
    gate = {"status": gate_status, "fail_codes": ["NET_DEBT_OVER_5X_NI"] if gate_status == "FAIL" else [],
            "warnings": [], "checks": []}
    moat = {"total_score": total, "coverage": coverage, "notes": [], "components": {}}
    val = {"market_cap": 1e9, "owner_earnings_spread": 0.05, "dcf": dcf}
    return M.verdict(gate, moat, val, missing_core_inputs=missing_core)


# ---------------------------------------------------------------------------
# 1) OE = N/A 규칙
# ---------------------------------------------------------------------------
def test_oe_unverified_without_disclosure_evidence():
    bundle, _ = _bundle_without_evidence()
    analysis = M.analyze(bundle)
    dcf = analysis["valuation"]["dcf"]
    assert dcf["status"] == "unavailable"
    assert dcf["reason"] == "OE_UNVERIFIED"
    assert dcf["oe"]["status"] == "missing"
    assert dcf["oe"]["average_5y"] is None
    # 근거가 없다고 0 이나 A·B 로 대체하지 않는다.
    assert dcf["safety_margin"]["base"] is None
    verdict = analysis["verdict"]
    assert verdict["label"] == "HOLD"
    assert verdict["total_score"] is None
    assert "OE_UNVERIFIED" in verdict["reason_codes"]
    assert verdict["hold_category"] == "evidence"
    assert "OE_UNVERIFIED" in [r["code"] for r in verdict["hold_reasons"]["evidence"]]


def test_numeric_maintenance_values_without_source_are_not_evidence():
    """출처·기간이 없으면 숫자만으로 OE 를 채우지 않는다."""
    years = F.years(10)
    for row in years:
        row["maintenance_capex"] = row["capex"]
        row["maintenance_working_capital"] = 0.0
        row.pop("maintenance_evidence", None)
    analysis = M.analyze(F.company_bundle(years))
    assert analysis["valuation"]["dcf"]["reason"] == "OE_UNVERIFIED"
    assert analysis["verdict"]["label"] == "HOLD"


def test_oe_uses_only_sourced_components_with_period_and_source():
    analysis = M.analyze(F.company_bundle())
    dcf = analysis["valuation"]["dcf"]
    assert dcf["status"] == "ok"
    oe = dcf["oe"]
    assert oe["status"] == "complete"
    assert len(oe["sources"]) == config.OE_BASE_YEARS
    for item in oe["sources"]:
        assert item["period_end"]
        for name in ("maintenance_capex", "maintenance_working_capital"):
            component = item["components"][name]
            assert component["status"] == "ok"
            assert component["source"].strip()
            assert component["period_end"]
    # 가상 기업은 유지 CapEx 를 CapEx 전액, 유지 운전자본을 0 으로 적어 두었으므로
    # 1986 OE = 순이익 + D&A − CapEx 가 되어 A(OCF − CapEx)와 같은 값이 나온다.
    assert dcf["cash_flow_inputs"]["oe_1986_5y_average"] == pytest.approx(
        dcf["cash_flow_inputs"]["proxy_a_fcf_5y_average"])
    assert dcf["cash_flow_inputs"]["oe_1986_5y_average"] > 0


def test_oe_requires_five_years_of_evidence():
    years = F.years(10)
    for row in years[:-4]:                       # 최근 4개 연도만 근거가 있다
        row.pop("maintenance_evidence", None)
        row.pop("maintenance_capex", None)
        row.pop("maintenance_working_capital", None)
    analysis = M.analyze(F.company_bundle(years))
    dcf = analysis["valuation"]["dcf"]
    assert dcf["reason"] == "OE_UNVERIFIED"
    assert dcf["oe"]["status"] == "partial"
    assert dcf["cash_flow_inputs"]["oe_1986_3y_average"] is not None   # 3년 비교는 계산된다
    assert dcf["cash_flow_inputs"]["oe_1986_5y_average"] is None
    assert len(dcf["oe"]["periods_missing"]) == 1   # 5년 창 안에서 2022년만 근거 없음
    assert analysis["verdict"]["label"] == "HOLD"


def test_oe_needs_both_maintenance_components():
    years = F.years(10)
    for row in years:
        row["maintenance_evidence"]["components"]["maintenance_working_capital"] = {
            "status": "missing", "reason": "not_reported"}
        row["maintenance_working_capital"] = None
    analysis = M.analyze(F.company_bundle(years))
    dcf = analysis["valuation"]["dcf"]
    assert dcf["reason"] == "OE_UNVERIFIED"
    assert dcf["oe"]["status"] == "missing"
    assert "maintenance_working_capital" in dcf["oe"]["periods_missing"][0]["missing"]


def test_evidence_filed_after_as_of_is_ignored():
    years = [{"period_end": "2025-12-31"}]
    records = [{
        "period_end": "2025-12-31",
        "filed": "2026-02-01",
        "maintenance_capex": {"value": 1e9, "source": "10-K MD&A", "form": "10-K",
                              "accn": "0000000000-26-000001", "filed": "2026-02-01", "unit": "USD"},
        "maintenance_working_capital": {"value": 0, "source": "10-K 주석", "form": "10-K",
                                        "accn": "0000000000-26-000001", "filed": "2026-02-01",
                                        "unit": "USD"},
    }]
    cutoff_before = maintenance.attach_evidence(years, records=records, as_of="2026-01-31")
    assert cutoff_before["status"] == "missing"
    assert years[0].get("maintenance_capex") is None
    years2 = [{"period_end": "2025-12-31"}]
    cutoff_after = maintenance.attach_evidence(years2, records=records, as_of="2026-03-01")
    assert cutoff_after["status"] == "complete"
    assert years2[0]["maintenance_capex"] == pytest.approx(1e9)
    assert years2[0]["maintenance_evidence"]["components"]["maintenance_capex"]["accn"] == \
        "0000000000-26-000001"


# ---------------------------------------------------------------------------
# 2) Company Facts custom 개념 경로
# ---------------------------------------------------------------------------
def _payload_with_maintenance_concept(period_end="2025-12-31", value=2e9):
    return {"facts": {"hd": {"MaintenanceCapitalExpenditures": {"units": {"USD": [{
        "start": "2025-01-01", "end": period_end, "val": value, "form": "10-K",
        "filed": "2026-02-01", "accn": "0000000000-26-000009", "fy": 2025, "fp": "FY"}]}}}}}


def test_company_facts_custom_concept_is_used_with_lineage():
    payload = _payload_with_maintenance_concept()
    candidates = maintenance.concept_candidates(payload, "2025-12-31", "maintenance_capex")
    assert len(candidates) == 1
    assert candidates[0]["concept"] == "hd:MaintenanceCapitalExpenditures"
    assert candidates[0]["accn"] == "0000000000-26-000009"
    years = [{"period_end": "2025-12-31"}]
    summary = maintenance.attach_evidence(years, payload=payload, as_of="2026-12-15",
                                          records=[])
    # 유지 CapEx 만 있고 유지 운전자본 근거가 없으므로 OE 입력 완료가 아니다.
    assert summary["status"] == "missing"
    component = years[0]["maintenance_evidence"]["components"]["maintenance_capex"]
    assert component["status"] == "ok"
    assert component["value"] == pytest.approx(2e9)
    assert component["period_end"] == "2025-12-31"
    assert component["source"] == maintenance.SOURCE_COMPANY_FACTS
    assert years[0].get("maintenance_working_capital") is None


def test_unrelated_maintenance_concepts_are_not_evidence():
    """수리·유지비(CostMaintenance) 같은 개념은 유지 CapEx 근거가 아니다."""
    payload = {"facts": {"us-gaap": {"CostMaintenance": {"units": {"USD": [{
        "start": "2025-01-01", "end": "2025-12-31", "val": 5e8, "form": "10-K",
        "filed": "2026-02-01"}]}}}}}
    assert maintenance.concept_candidates(payload, "2025-12-31", "maintenance_capex") == []


# ---------------------------------------------------------------------------
# 3) FAIL 우선순위 / HOLD 분류
# ---------------------------------------------------------------------------
def test_confirmed_gate_fail_stays_fail_even_when_oe_unverified():
    bundle, _ = _bundle_without_evidence()
    # 자기자본 음수 → 하드 게이트 FAIL
    for row in bundle["financials"]["years"]:
        row["equity"] = -5e9
    analysis = M.analyze(bundle)
    assert analysis["gate"]["status"] == "FAIL"
    assert analysis["verdict"]["label"] == "FAIL"
    assert analysis["valuation"]["dcf"]["reason"] == "OE_UNVERIFIED"
    assert "NEGATIVE_EQUITY" in analysis["verdict"]["reason_codes"]
    assert analysis["verdict"]["hold_category"] is None


def test_ab_missing_is_evidence_hold_even_with_base_margin():
    # A=OCF−CapEx 또는 B=OCF−D&A 한쪽이 N/A 면 PASS·WATCH 근거가 부족하다 → 근거 부족 HOLD.
    dcf = _dcf_ok(cross_check={"both_present": False, "straddles_safety_margin": False,
                               "status": "missing"})
    verdict = _verdict(dcf)
    assert verdict["label"] == "HOLD"
    assert "AB_INPUT_MISSING" in verdict["reason_codes"]
    assert verdict["hold_category"] == "evidence"
    assert verdict["total_score"] is not None


def test_ab_straddling_20pct_is_assumption_hold():
    dcf = _dcf_ok(cross_check={"both_present": True, "straddles_safety_margin": True,
                               "status": "straddle"})
    verdict = _verdict(dcf)
    assert verdict["label"] == "HOLD"
    assert "PROXY_AB_STRADDLE" in verdict["reason_codes"]
    assert verdict["hold_category"] == "assumption"


def test_thin_base_margin_is_assumption_hold():
    dcf = _dcf_ok(safety_margin={"base": 0.10, "conservative": 0.02})
    verdict = _verdict(dcf)
    assert verdict["label"] == "HOLD"
    assert "THIN_SAFETY_MARGIN" in verdict["reason_codes"]
    assert verdict["hold_category"] == "assumption"
    assert verdict["total_score"] is not None


def test_stress_floor_below_zero_is_assumption_hold():
    stress = {name: {"margin": 0.05, "floor": 0.0, "status": "pass"}
              for name in ("bear", "terminal_growth_0", "discount_plus_1pp", "oe_3y_average")}
    stress["proxy_ab_low"] = {"margin": -0.0123, "floor": 0.0, "status": "fail"}
    verdict = _verdict(_dcf_ok(stress_checks=stress))
    assert verdict["label"] == "HOLD"
    assert "STRESS_FLOOR_NEGATIVE" in verdict["reason_codes"]
    assert "ASSUMPTION_SENSITIVE" in verdict["reason_codes"]
    assert verdict["hold_category"] == "assumption"


def test_period_split_3y_5y_is_assumption_hold():
    verdict = _verdict(_dcf_ok(period_checks={"split_3y_5y": True, "pass_only_at_10y": False}))
    assert verdict["label"] == "HOLD"
    assert "OE_PERIOD_SPLIT" in verdict["reason_codes"]


def test_pass_requires_base_and_all_five_stress_floors():
    assert _verdict(_dcf_ok())["label"] == "PASS"
    stress = {name: {"margin": 0.05, "floor": 0.0, "status": "pass"}
              for name in ("bear", "terminal_growth_0", "discount_plus_1pp", "oe_3y_average")}
    stress["bear"] = {"margin": -0.05, "floor": 0.0, "status": "fail"}
    assert _verdict(_dcf_ok(stress_checks=stress))["label"] == "HOLD"


def test_fail_by_score_stays_fail_when_margin_absent():
    dcf = _dcf_ok(safety_margin={"base": 0.25, "conservative": 0.01})
    verdict = _verdict(dcf, total=40.0)
    assert verdict["label"] == "FAIL"
    assert verdict["reason_codes"][0] == "QUALITY_BELOW_THRESHOLD" or \
        "QUALITY_BELOW_THRESHOLD" in verdict["reason_codes"]


def test_hold_breakdown_lists_both_categories_but_evidence_wins():
    dcf = _dcf_ok(status="unavailable", reason="OE_UNVERIFIED",
                  safety_margin={"base": 0.05, "conservative": -0.10})
    verdict = _verdict(dcf)
    assert verdict["label"] == "HOLD"
    assert verdict["hold_category"] == "evidence"
    evidence_codes = {item["code"] for item in verdict["hold_reasons"]["evidence"]}
    assumption_codes = {item["code"] for item in verdict["hold_reasons"]["assumption"]}
    assert "OE_UNVERIFIED" in evidence_codes
    assert "THIN_SAFETY_MARGIN" in assumption_codes
    assert all(item.get("label") for item in verdict["hold_reasons"]["assumption"])


def test_hold_label_always_carries_a_category():
    for dcf in (_dcf_ok(safety_margin={"base": None, "conservative": None}),
                _dcf_ok(status="unavailable", reason="MISSING_RISK_FREE"),
                _dcf_ok(cross_check={"both_present": False, "straddles_safety_margin": False,
                                     "status": "missing"})):
        verdict = _verdict(dcf)
        assert verdict["label"] == "HOLD"
        assert verdict["hold_category"] in {"evidence", "assumption"}
        assert verdict["hold_category_label"]


# ---------------------------------------------------------------------------
# 4) 그 밖에 정리한 것
# ---------------------------------------------------------------------------
def test_gpa_formula_has_no_buffett_attribution():
    analysis = M.analyze(F.company_bundle())
    formula = analysis["moat"]["components"]["gp_over_assets"]["formula"]
    assert "버핏" not in formula
    assert "GP/A" in formula


def test_working_capital_normalization_is_a_separate_reference():
    years = F.years(10)
    for i, row in enumerate(years):
        scale = (1.05 ** i)
        row["accounts_receivable"] = 12e9 * scale
        row["inventory"] = 8e9 * scale
        row["accounts_payable"] = 10e9 * scale
    analysis = M.analyze(F.company_bundle(years))
    derived = analysis["financials"]["derived"]
    assert any(row["working_capital_reference"] is not None for row in derived)
    assert derived[-1]["working_capital_normalized"] is not None
    # 정규화 운전자본은 별도 참고치이며 1986 OE 계산에 섞이지 않는다(값이 같아야 한다).
    dcf_inputs = analysis["valuation"]["dcf"]["cash_flow_inputs"]
    assert dcf_inputs["oe_1986_5y_average"] == pytest.approx(
        dcf_inputs["proxy_a_fcf_5y_average"])


# ---------------------------------------------------------------------------
# 5) 2-2 문서에 기록된 실제 공시 값 경계 회귀 (값은 원문 그대로)
# ---------------------------------------------------------------------------
def test_visa_2010_cover_shares_rejected_by_540_day_rule():
    shares = {
        "cover_outstanding": {"status": "ok", "value": 469_280_842,
                              "period_end": "2010-01-27", "filed": "2010-02-03"},
        "diluted_latest": {"status": "unavailable", "value": None},
    }
    cap = data._market_cap_choice(shares, 417.06, price_date="2026-12-15")
    assert cap["value"] is None
    assert cap["reason"] == "stale_shares"
    assert cap["shares_age_days"] == 6166


def test_intuit_debt_aggregate_is_not_double_counted():
    # 10-Q 2026-10-31: LongTermDebt 6.922B(총액) / Noncurrent 6.422B / Current 0.500B
    long_term, total = data._debt_totals(6_422_000_000, 500_000_000, None)
    assert long_term == 6_922_000_000
    assert total == 6_922_000_000


def test_adobe_current_debt_uses_same_filing_value():
    # 10-Q 2026-08-28: LongTermDebt 4.766B + DebtCurrent 1.597B(같은 접수번호)
    long_term, total = data._debt_totals(4_766_000_000, 1_597_000_000, None)
    assert long_term == 6_363_000_000
    assert total == 6_363_000_000
