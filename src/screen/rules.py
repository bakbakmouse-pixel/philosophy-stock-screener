"""The screening rule (team research hypothesis, version-pinned)."""
from __future__ import annotations

from typing import Any

from . import config


def _series(records: list[dict[str, Any]], metric_id: str) -> list[dict[str, Any]]:
    return [r for r in records if r["metric_id"] == metric_id]


def judge(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply the frozen rule to one company at one as_of.

    Candidate when BOTH of these hold, on the latest fiscal year vs the year
    before it (judged before any display rounding, ties excluded):
      - operating margin improved
      - diluted FCF per share improved
    AND cumulative FCF over the latest three fiscal years is positive.
    """
    margins = _series(records, "operating_margin")
    dcfs = _series(records, "diluted_fcf_per_share")
    conversion = _series(records, "cash_conversion_3y")[0]

    latest_margin, prev_margin = margins[-1], margins[-2] if len(margins) > 1 else None
    latest_dcf, prev_dcf = dcfs[-1], dcfs[-2] if len(dcfs) > 1 else None

    reasons: list[str] = []
    missing: list[str] = []

    if prev_margin is None or prev_dcf is None:
        missing.append("직전 회계연도 비교 대상 없음(3개년 미만)")

    m_change = latest_margin.get("change_vs_prior")
    d_change = latest_dcf.get("change_vs_prior")
    if latest_margin.get("value") is None or m_change is None:
        missing.append("영업이익률(최근 연도 또는 직전 연도)")
    if latest_dcf.get("value") is None or d_change is None:
        missing.append("희석주당 FCF(최근 연도 또는 직전 연도)")
    fcf_sum = conversion.get("_fcf_sum")
    if fcf_sum is None:
        missing.append("3년 누적 FCF")

    checks = [
        {
            "check_id": "C1_operating_margin_improved",
            "passed": m_change == config.CHANGE_IMPROVED,
            "change": m_change,
            "detail": latest_margin.get("change_detail"),
            "boundary_note": latest_margin.get("boundary_note"),
            "fiscal_period": latest_margin["fiscal_period"]["label"],
        },
        {
            "check_id": "C2_diluted_fcf_per_share_improved",
            "passed": d_change == config.CHANGE_IMPROVED,
            "change": d_change,
            "detail": latest_dcf.get("change_detail"),
            "boundary_note": latest_dcf.get("boundary_note"),
            "fiscal_period": latest_dcf["fiscal_period"]["label"],
        },
        {
            "check_id": "C3_three_year_cumulative_fcf_positive",
            "passed": (fcf_sum is not None and fcf_sum > 0),
            "value": None if fcf_sum is None else round(fcf_sum, 2),
            "unit": "USD",
        },
    ]

    if missing:
        status = config.STATUS_HOLD
        reasons.append("필수 입력 결측으로 판정 보류: " + ", ".join(dict.fromkeys(missing)))
    else:
        c1, c2, c3 = (c["passed"] for c in checks)
        if c1 and c2 and c3:
            status = config.STATUS_CANDIDATE
            reasons.append("영업이익률·희석주당 FCF 모두 개선, 3년 누적 FCF 양수")
        elif not c1 and not c2:
            status = config.STATUS_WATCH
            reasons.append("영업이익률·희석주당 FCF 모두 개선되지 않음")
        else:
            status = config.STATUS_MIXED
            if c1 and c2 and not c3:
                reasons.append("두 지표는 개선됐으나 3년 누적 FCF가 양수가 아님")
            elif c1 and not c2:
                reasons.append("영업이익률은 개선, 희석주당 FCF는 개선되지 않음")
            elif c2 and not c1:
                reasons.append("희석주당 FCF는 개선, 영업이익률은 개선되지 않음")
            else:
                reasons.append("한 지표는 개선, 다른 지표는 동률(개선 아님)")

    for check in checks:
        if check.get("boundary_note"):
            reasons.append(check["boundary_note"])

    return {
        "rule_version": config.RULE_VERSION,
        "rule_statement": (
            "최근 회계연도 영업이익률과 희석주당 FCF가 직전 연도보다 모두 개선되고 "
            "최근 3년 누적 FCF가 양수이면 '정량 검토 후보'. 한 지표만 개선되면 '혼재', "
            "둘 다 개선되지 않으면 '관찰', 필수 입력이 없으면 '보류'. "
            "경계·동률은 개선으로 세지 않는다(표시 반올림 전 판정)."
        ),
        "screen_status": status,
        "checks": checks,
        "reasons": reasons,
        "missing_inputs": list(dict.fromkeys(missing)),
        "latest_fiscal_year": latest_margin["fiscal_period"],
    }


def transition(status_a: str | None, status_b: str | None) -> dict[str, Any]:
    """A -> B state transition label."""
    if status_a is None or status_b is None:
        return {
            "transition": None,
            "transition_detail": "A·B 중 한 시점에서 판정할 수 없음",
            "caveat": "비교한 두 관측일 중 처음",
        }
    candidate, hold = config.STATUS_CANDIDATE, config.STATUS_HOLD
    if status_a == candidate and status_b == candidate:
        label = config.TRANSITION_MAINTAIN
    elif status_a != candidate and status_b == candidate:
        label = config.TRANSITION_NEW_CANDIDATE
    elif status_a == candidate and status_b != candidate:
        label = config.TRANSITION_DROPPED
    elif hold in (status_a, status_b):
        label = config.TRANSITION_HOLD
    else:
        label = config.TRANSITION_MAINTAIN
    return {
        "transition": label,
        "transition_detail": f"{status_a} → {status_b}",
        "caveat": "비교한 두 관측일 중 처음",
        "discovery_date_note": (
            "최초 발견일을 하루 단위로 말하려면 두 관측일 사이의 모든 관련 공시 이벤트를 "
            "재생해야 한다. 이 결과는 A·B 두 관측일만 비교한 것이다."
        ),
    }
