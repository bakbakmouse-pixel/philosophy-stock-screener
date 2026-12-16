"""v3.3.3 P0 2건 — 시총·PASS 입력 검증(주식수 age·다중 클래스) + verified/value_present 분리.

모든 입력은 `tests/v3_factories.py` 의 가상 데이터다(실제 기업 데이터 아님).
실제 Visa SEC 원문 대조는 audit/v3_3_3_p0_diff.* 에 남긴다.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

import v3_factories as F
from screener_v3 import config, data, edgar, math_engine as M


# ---------------------------------------------------------------------------
# 공통: 시총 산출 불가 상태를 analyze() 입력 번들에 반영하는 헬퍼
# ---------------------------------------------------------------------------
def _bundle_with_market_cap_unavailable(*, reason: str, rejections: list[dict],
                                        shares_period_end: str) -> dict:
    """F.company_bundle()(기준 PASS)에 시총 N/A 시장 블록을 덮어쓴다."""
    bundle = F.company_bundle()
    bundle["market"].update({
        "market_cap": None,
        "market_cap_basis": None,
        "market_cap_basis_note": None,
        "shares_used": None,
        "shares_period_end": shares_period_end,
        "market_cap_status": "unavailable",
        "market_cap_reason": reason,
        "market_cap_price_date": "2026-12-15",
        "market_cap_shares_age_days": None,
        "market_cap_max_shares_age_days": config.MAX_SHARES_AGE_DAYS,
        "market_cap_rejections": rejections,
        "shares_basis": {
            "tag": "dei:EntityCommonStockSharesOutstanding", "source": "TEST_FIXTURE",
            "as_of": shares_period_end, "value": None, "basis": None, "form": "10-K",
            "used_for": None, "status": "unavailable", "rejected_reason": reason,
            "rejections": rejections, "alternative": None,
        },
    })
    return bundle


def _payload_without_aggregate_shares() -> dict:
    """집계 희석주식수 태그가 없는 companyfacts(다중 클래스 기업 양식)."""
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=False)
    gaap = payload["facts"]["us-gaap"]
    for tag in ("WeightedAverageNumberOfDilutedSharesOutstanding",
                "WeightedAverageNumberOfSharesOutstandingBasic"):
        gaap.pop(tag, None)
    return payload


def test_max_shares_age_days_is_exposed_as_provisional_config_constant():
    assert config.MAX_SHARES_AGE_DAYS == 540
    assert "STALE_SHARES" in config.REASON_CODES
    assert "MARKET_CAP_NA" in config.REASON_CODES
    assert "MISSING_CORE_INPUT" in config.REASON_CODES
    assert "gpa" in config.CORE_INPUT_FIELDS
    assert set(config.CORE_INPUT_LABELS) == set(config.CORE_INPUT_FIELDS)


def test_shares_age_boundary_540_days_allowed_541_stale():
    shares = {"period_end": "2025-06-01"}
    allowed_date = (dt.date.fromisoformat("2025-06-01")
                    + dt.timedelta(days=config.MAX_SHARES_AGE_DAYS)).isoformat()
    stale_date = (dt.date.fromisoformat("2025-06-01")
                  + dt.timedelta(days=config.MAX_SHARES_AGE_DAYS + 1)).isoformat()
    allowed = edgar.evaluate_shares_age(shares, allowed_date)
    stale = edgar.evaluate_shares_age(shares, stale_date)
    assert allowed["age_days"] == 540 and allowed["stale"] is False
    assert stale["age_days"] == 541 and stale["stale"] is True
    assert stale["stale_reason"] == "stale_shares"


# ---------------------------------------------------------------------------
# ① 2010년 주식수(오래된 end) → 시총 None, STALE_SHARES/MARKET_CAP_NA, PASS 차단
# ---------------------------------------------------------------------------
def test_visa_like_2010_cover_shares_is_stale_and_market_cap_is_none():
    payload = _payload_without_aggregate_shares()
    payload["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"]["shares"] = [
        {"end": "2009-11-13", "val": 470210301, "accn": "0001193125-09-239249",
         "form": "10-K", "filed": "2009-11-20"},
        {"end": "2010-01-27", "val": 469280842, "accn": "0001193125-10-020834",
         "form": "10-Q", "filed": "2010-02-03"},
    ]
    fin = data.extract_financials(payload)
    assert fin["shares"]["diluted_latest"]["status"] == "unavailable"
    cover = fin["shares"]["cover_outstanding"]
    assert cover["period_end"] == "2010-01-27"

    # edgar 경로도 age 를 판정한다
    aged = edgar.cover_shares_outstanding(payload, price_date="2026-12-15")
    expected_age = (dt.date(2026, 12, 15) - dt.date(2010, 1, 27)).days
    assert aged["age_days"] == expected_age and expected_age > config.MAX_SHARES_AGE_DAYS
    assert aged["stale"] is True

    choice = data._market_cap_choice(fin["shares"], 428.69, price_date="2026-12-15")
    assert choice["value"] is None
    assert choice["status"] == "unavailable"
    assert choice["reason"] == "stale_shares"
    assert choice["rejections"][0]["basis"] == "cover_shares_outstanding"
    assert choice["rejections"][0]["age_days"] == expected_age
    assert choice["rejections"][0]["max_shares_age_days"] == config.MAX_SHARES_AGE_DAYS


def test_stale_shares_blocks_pass_and_sets_safety_margin_none():
    baseline = M.analyze(F.company_bundle())
    assert baseline["verdict"]["label"] == "PASS"   # 통제군: 시총이 있으면 PASS

    rejections = [{"basis": "cover_shares_outstanding", "reason": "stale_shares",
                   "tag": "dei:EntityCommonStockSharesOutstanding", "period_end": "2010-01-27",
                   "price_date": "2026-12-15", "age_days": 6167, "max_shares_age_days": 540}]
    bundle = _bundle_with_market_cap_unavailable(reason="stale_shares", rejections=rejections,
                                                 shares_period_end="2010-01-27")
    analysis = M.analyze(bundle)
    verdict = analysis["verdict"]
    assert analysis["valuation"]["market_cap"] is None
    assert verdict["safety_margin"] is None
    assert verdict["label"] == "HOLD"
    assert "STALE_SHARES" in verdict["reason_codes"]
    assert "MARKET_CAP_NA" in verdict["reason_codes"]
    assert "UNDERVALUED_QUALITY" not in verdict["reason_codes"]
    assert "PASS" != verdict["label"]
    # 질 점수만 남기고 종합점수를 보류한다.
    assert verdict["total_score"] is None
    assert verdict["quality_score"] is not None
    assert verdict["valuation_score"] is None
    assert verdict["market_cap_reason"] == "stale_shares"


# ---------------------------------------------------------------------------
# ② checks 빈 경우 / 전부 skipped → verified 아님 (value_present)
# ---------------------------------------------------------------------------
def test_status_from_checks_requires_at_least_one_pass_for_verified():
    assert M._status_from_checks(100.0, []) == "value_present"
    skipped = [M._check_row("some_check", None, expected=1.0, actual=1.0)]
    assert skipped[0]["status"] == "skipped"
    assert M._status_from_checks(100.0, skipped) == "value_present"
    passing = [M._check_row("some_check", True, expected=1.0, actual=1.0)]
    assert passing[0]["status"] == "pass"
    assert M._status_from_checks(100.0, passing) == "verified"
    assert M._status_from_checks(100.0, passing + skipped) == "verified"
    failing = [M._check_row("some_check", False, expected=1.0, actual=2.0)]
    assert M._status_from_checks(100.0, failing) == "mismatch"
    assert M._status_from_checks(100.0, passing + failing) == "mismatch"
    assert M._status_from_checks(None, passing) == "NOT_EVALUABLE"


def test_evidence_uses_value_present_when_no_check_passed():
    analysis = M.analyze(F.company_bundle())
    evidence = analysis["evidence"]
    metrics = evidence["metrics"]
    # 재무상태표 잔액(equity)은 checks 가 비어 있으므로 verified 가 아니다.
    assert metrics["equity"]["checks"] == []
    assert metrics["equity"]["verification_status"] == "value_present"
    assert metrics["equity"]["verification_status"] != "verified"
    # 매출은 통과한 검산이 있으므로 verified 다.
    assert any(c["status"] == "pass" for c in metrics["revenue"]["checks"])
    assert metrics["revenue"]["verification_status"] == "verified"
    assert evidence["verification_status_enum"] == [
        "verified", "value_present", "mismatch", "NOT_EVALUABLE"]
    assert evidence["summary"]["value_present"] >= 1
    # 모든 지표의 상태가 4단계 enum 안이다
    assert all(m["verification_status"] in evidence["verification_status_enum"]
               for m in metrics.values())


def test_ui_and_api_distinguish_verified_from_value_present():
    html = (Path(config.ROOT) / "src" / "api_v3" / "static" / "index.html").read_text(encoding="utf-8")
    assert ".badge.value_present" in html
    assert "VERIFICATION_STATUS_LABELS" in html
    assert "값 있음·미검증" in html
    assert "verificationBadge" in html
    assert "value_present" in html


# ---------------------------------------------------------------------------
# ③ 핵심 입력(gpa 등) 결측 → MISSING_CORE_INPUT, PASS 불가
# ---------------------------------------------------------------------------
def test_missing_gpa_core_input_blocks_pass_with_reason_and_list():
    years = F.years(10)
    for row in years:
        row["gross_profit"] = None     # GP/A·GPM 산출 불가, 나머지 입력은 있음
    analysis = M.analyze(F.company_bundle(years))
    verdict = analysis["verdict"]
    assert analysis["metrics"]["gpa_mean"] is None
    assert "gpa" in verdict["missing_core_inputs"]
    assert "MISSING_CORE_INPUT" in verdict["reason_codes"]
    assert "UNDERVALUED_QUALITY" not in verdict["reason_codes"]
    assert verdict["label"] == "HOLD"
    assert verdict["label"] != "PASS"
    core = verdict["core_inputs"]
    assert core["missing"] == ["gpa"]
    assert core["required"] == list(config.CORE_INPUT_FIELDS)
    assert core["coverage"] == pytest.approx((len(config.CORE_INPUT_FIELDS) - 1)
                                             / len(config.CORE_INPUT_FIELDS), abs=1e-3)
    # 핵심 입력이 없으면 종합점수를 보류한다.
    assert verdict["total_score"] is None
    assert verdict["quality_score"] is not None


# ---------------------------------------------------------------------------
# ④ 다중 클래스 환산 불가 케이스 → 시총 None, PASS 차단
# ---------------------------------------------------------------------------
def test_multi_class_conflicting_cover_shares_is_unresolved():
    payload = _payload_without_aggregate_shares()
    payload["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"]["shares"] = [
        # 집계 희석주식수 태그 없음 + 같은 기준일 표지 값이 클래스별로 갈림 → 합계를 추정하지 않는다
        {"end": "2026-02-01", "val": 1724473215, "accn": "0001403161-26-000134",
         "form": "10-K", "filed": "2026-02-05", "frame": "CY2026Q1I"},
        {"end": "2026-02-01", "val": 143000000, "accn": "0001403161-26-000134",
         "form": "10-K", "filed": "2026-02-05", "frame": "CY2026Q1I"},
    ]
    cover = edgar.cover_shares_outstanding(payload, price_date="2026-12-15")
    assert cover["status"] == "ok"
    assert cover["stale"] is False              # age 가 아니라 다중 클래스 사유로 거부돼야 한다
    assert cover["multi_class_ambiguous"] is True
    assert cover["multi_class_evidence"]["conflicting_values_same_period"]

    fin = data.extract_financials(payload)
    choice = data._market_cap_choice(fin["shares"], 10.0, price_date="2026-12-15")
    assert choice["value"] is None
    assert choice["reason"] == "multi_class_unresolved"
    rejection = choice["rejections"][0]
    assert rejection["reason"] == "multi_class_unresolved"
    assert rejection["multi_class_ambiguous"] is True
    assert rejection["evidence"]["conflicting_values_same_period"]


def test_class_labeled_cover_shares_is_unresolved_not_used_as_total():
    payload = _payload_without_aggregate_shares()
    payload["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"]["shares"] = [
        # 한 클래스(Class A) 표지 값만 비차원으로 남은 경우 — 집계 총계로 쓰지 않는다
        {"end": "2026-02-01", "val": 1724473215, "accn": "0001403161-26-000134",
         "form": "10-K", "filed": "2026-02-05", "class": "Common Class A"},
    ]
    cover = edgar.cover_shares_outstanding(payload, price_date="2026-12-15")
    assert cover["multi_class_ambiguous"] is True
    assert cover["multi_class_evidence"]["class_markers"] == ["class=Common Class A"]
    choice = data._market_cap_choice(data.extract_financials(payload)["shares"], 10.0,
                                     price_date="2026-12-15")
    assert choice["value"] is None
    assert choice["reason"] == "multi_class_unresolved"


def test_multi_class_unresolved_blocks_pass_without_stale_code():
    rejections = [{"basis": "cover_shares_outstanding",
                   "reason": "multi_class_unresolved",
                   "tag": "dei:EntityCommonStockSharesOutstanding", "period_end": "2026-02-01",
                   "evidence": {"multi_class_ambiguous": True}}]
    bundle = _bundle_with_market_cap_unavailable(reason="multi_class_unresolved",
                                                 rejections=rejections,
                                                 shares_period_end="2026-02-01")
    analysis = M.analyze(bundle)
    verdict = analysis["verdict"]
    assert analysis["valuation"]["market_cap"] is None
    assert verdict["safety_margin"] is None
    assert verdict["label"] == "HOLD"
    assert "MARKET_CAP_NA" in verdict["reason_codes"]
    assert "STALE_SHARES" not in verdict["reason_codes"]
    assert "UNDERVALUED_QUALITY" not in verdict["reason_codes"]
    assert verdict["market_cap_reason"] == "multi_class_unresolved"
