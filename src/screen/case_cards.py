"""Case cards — 2분 리뷰용 카드 (자비스 '기업 발굴 노트' 화면 구조).

카드의 읽기 순서는 화면 예시와 같다.

    ① 사업이 좋아졌나?     → 왜 이 판정인가 / 다르게 볼 근거
    ② 주가에 이미 반영됐나? → 실적 대비 가격 / 장기 보유 관점 FCF·Owner Earnings 수익률
    근거 세 영역           → [공시 근거] [반대 근거] [다음 분기 확인]

지키는 선:
* 정량 판정(v1)과 정성 검토, 사후 평가(outcome), v2 보조 지표는 각각 별도 키다. 서로 덮어쓰지 않는다.
* v2 필드(GP/A·Owner Earnings 구간·현금 기준 주주환원율·moat_direction·falsification_triggers)는
  `v2_supplementary`에 그대로 실리고, 비어 있으면 `v2_review.status`가 '미확정'이 된다.
* 버핏 책 대조는 사용자가 직접 확인할 예정(`pending_user_verification`)이며, 확인 전에는
  '책으로 확인했다'고 쓰지 않는다. 그동안 `buffett_book_checklist.decision`은 '미정'이다.

v2.0.1 보완(#70·#78·#83 합의)
--------------------------------
① 값이 없는 필드는 모두 `null_fields`에 경로·status(누락/결측/보류)·사유를 남긴다.
② `verdict.quant_status_*`·`quant_label`·`v2_review.status`·`buffett_book_checklist.status`의
   허용값을 `ENUMS`로 고정하고 생성 시 검증한다.
③ `filing_basis[]`는 `source`에 공시 종류·회계기간·접수번호를 병기하고 `value`에 단위를 붙인다.
④ 중복 필드(q1.quant_label ↔ verdict.quant_status_b 등)가 어긋나면 생성 시점에 assert로 멈춘다.
⑤ 책 체크리스트가 `pending_user_verification`인 동안 결정은 확정처럼 읽히지 않는다.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from . import config, moat, qualitative as Q, report

CASE_CARD_SCHEMA = "case-cards-2.0.1"
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BOOK_CHECKLIST_PATH = ROOT / "data" / "v2" / "buffett_book_checklist.json"
DEFAULT_MDA_PATH = ROOT / "data" / "v2" / "mda_observations.json"

# 값이 없는 필드의 status — 누락(정의상 없음) / 결측(원천에 없음) / 보류(확정 조건 미충족)
NULL_STATUS_MISSING = "누락"
NULL_STATUS_ABSENT = "결측"
NULL_STATUS_PENDING = "보류"
NULL_STATUS_VALUES: tuple[str, ...] = (NULL_STATUS_MISSING, NULL_STATUS_ABSENT, NULL_STATUS_PENDING)

NULL_POLICY = (
    "값이 없는 필드는 카드에서 null로 두고, 모두 `null_fields`에 "
    "{path, status, reason}을 남긴다. status는 누락(정의상 값이 없음)·"
    "결측(원천 자료나 추적 정보가 없음)·보류(산출 예정이나 확정 조건 미충족) 중 하나다. "
    "null과 키 없음은 같은 결측으로 취급하며, 사유 없는 null은 만들지 않는다."
)

# §7.2 허용값 고정 — 값이 늘면 이 표와 docs/case_card_schema_v2.0.1.md를 함께 고친다.
ENUMS: dict[str, list[str]] = {
    "verdict.quant_status_a": list(config.QUANT_STATUS_VALUES),
    "verdict.quant_status_b": list(config.QUANT_STATUS_VALUES),
    "two_questions.q1_business.quant_label": list(config.QUANT_STATUS_VALUES),
    "v2_review.status": [moat.STATUS_CONFIRMED, moat.STATUS_UNCONFIRMED],
    # book_verified는 사용자가 책 실물을 확인한 뒤에만 쓸 수 있는 예약값이다.
    # 이 파이프라인은 확인 전이므로 pending_user_verification만 생성한다.
    "buffett_book_checklist.status": ["pending_user_verification", "book_verified"],
    "null_fields[].status": list(NULL_STATUS_VALUES),
}

ENUM_NOTES = {
    "verdict.quant_status_a": "v1 동결 규칙의 A 시점 정량 라벨",
    "verdict.quant_status_b": "v1 동결 규칙의 B 시점 정량 라벨(이 카드의 초점)",
    "two_questions.q1_business.quant_label": "① 질문의 정량 라벨 — verdict.quant_status_b와 같은 값이어야 한다",
    "v2_review.status": "v2 필드(해자 방향·반증 3종)가 모두 채워졌는지의 판정",
    "buffett_book_checklist.status": "책 실물 대조 상태 — 확인 전에는 pending_user_verification만 생성",
    "null_fields[].status": "값이 없는 필드의 사유 구분",
}

_EVIDENCE_METRICS = (
    ("operating_margin", "영업이익률"),
    ("free_cash_flow", "잉여현금흐름(FCF)"),
    ("diluted_fcf_per_share", "희석주당 FCF"),
    ("cash_conversion_3y", "현금전환(3년)"),
    ("roic", "ROIC(보조)"),
)


def _metric(doc: dict[str, Any], metric_id: str) -> dict[str, Any] | None:
    rows = [r for r in doc["metrics"] if r["metric_id"] == metric_id]
    return rows[-1] if rows else None


def _series(doc: dict[str, Any], metric_id: str) -> list[dict[str, Any]]:
    return [r for r in doc["metrics"] if r["metric_id"] == metric_id]


def _evidence(doc: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for metric_id, label in _EVIDENCE_METRICS:
        rec = _metric(doc, metric_id)
        if rec is None:
            continue
        out.append({
            "metric_id": metric_id,
            "label": label,
            "fiscal_period": rec["fiscal_period"].get("label"),
            "value": rec["value"],
            "unit": rec["unit"],
            "change_vs_prior": rec.get("change_vs_prior"),
            "change_detail": rec.get("change_detail"),
            "status": rec["metric_status"],
            "reason": (rec.get("reasons") or [None])[0],
            "formula": rec["formula"],
            "formula_version": rec["formula_version"],
            "trace": {
                "accession": rec["accession"],
                "filing_url": rec["filing_url"],
                "inputs": [
                    {"input_id": i.get("input_id"), "tag": i.get("tag"),
                     "value": i.get("value"), "fact_id": i.get("fact_id"),
                     "context_ref": i.get("context_ref"), "statement": i.get("statement")}
                    for i in rec.get("inputs", []) if i.get("tag")
                ],
            },
        })
    return out


def _next_checks(doc: dict[str, Any]) -> list[dict[str, Any]]:
    thresholds = report.next_check_thresholds(doc)
    checks = [
        {
            "check": "영업이익률이 B 연도보다 높아지는가",
            "threshold": (f"{thresholds['operating_margin_pct_above']:,.2f}% 초과"
                          if thresholds["operating_margin_pct_above"] is not None else "N/A"),
            "kind": "정량 · 동결 규칙",
            "source": f"{config.RULE_VERSION} C1",
        },
        {
            "check": "희석주당 FCF가 B 연도보다 높아지는가",
            "threshold": (f"${thresholds['diluted_fcf_per_share_above']:,.2f} 초과"
                          if thresholds["diluted_fcf_per_share_above"] is not None else "N/A"),
            "kind": "정량 · 동결 규칙",
            "source": f"{config.RULE_VERSION} C2",
        },
        {
            "check": "3년 누적 FCF가 양수를 유지하는가",
            "threshold": "> 0",
            "kind": "정량 · 동결 규칙",
            "source": f"{config.RULE_VERSION} C3",
        },
        {
            "check": "기존점 매출·재고 회전·매출총이익률이 같은 방향으로 움직이는가",
            "threshold": "방향 일치",
            "kind": "정성 · 원문(MD&A) 확인",
            "source": "팀 1차 항목 · 뮤즈 원문 대조 대상",
        },
    ]
    for trigger in (doc.get("v2") or {}).get("falsification_triggers") or []:
        checks.append({
            "check": trigger["statement"],
            "threshold": trigger["status"],
            "kind": f"v2 반증 · {trigger['evidence_kind']}",
            "source": f"{config.V2_SUPPLEMENT_VERSION} §6.7 ({trigger['trigger_id']})",
        })
    return checks


def _outcome_block(result: dict[str, Any], symbol: str) -> dict[str, Any]:
    follow = result.get("follow_up") or {}
    record = (follow.get("records") or {}).get(symbol)
    if not record:
        return {
            "status": "N/A",
            "separated": True,
            "reason": "사후 평가 레코드가 이 실행에 포함되지 않았다(--with-follow-up 필요).",
            "separation_note": _SEPARATION,
        }
    follow_meta = record.get("follow_up") or {}
    verdict = record.get("verdict") or {}
    hypothesis = record.get("hypothesis") or {}
    observation = (record.get("observations") or [{}])[0]
    return {
        "status": "제공",
        "separated": True,
        "separation_note": _SEPARATION,
        "record_file": "out/outcomes.json",
        "frozen_commit": record.get("frozen_commit"),
        "follow_up": {
            "label": follow_meta.get("label"),
            "fiscal_period": follow_meta.get("fiscal_period"),
            "accession": follow_meta.get("accession"),
            "filing_url": follow_meta.get("filing_url"),
            "accepted_at": follow_meta.get("accepted_at"),
            "is_53_week": follow_meta.get("is_53_week"),
        },
        "observed_metrics": observation.get("metrics"),
        "quant_status_applying_frozen_rule": observation.get("screen_status_applying_frozen_rule"),
        "hypothesis_result": {
            "statement": hypothesis.get("statement"),
            "falsifier": hypothesis.get("falsifier"),
            "result": hypothesis.get("result"),
            "result_code": hypothesis.get("result_code"),
        },
        "verdict_change": {
            "b": verdict.get("quant_status_b"),
            "follow_up": verdict.get("quant_status_follow_up"),
            "changed": verdict.get("changed"),
            "candidate_any_step": verdict.get("candidate_any_step"),
        },
        "notes": observation.get("notes"),
    }


_SEPARATION = (
    "사후 평가는 B 판정을 파일·커밋으로 고정한 뒤에 열린 다음 연차공시(FY2024 10-K)로 만든 "
    "별도 레코드다. 판정 로직·임계치·사례 선택에 되먹이지 않았다."
)


# ---------------------------------------------------------------------------
# ① 사업이 좋아졌나?
# ---------------------------------------------------------------------------
def _business_question(doc: dict[str, Any], review: dict[str, Any] | None) -> dict[str, Any]:
    checks = {c["check_id"]: c for c in doc["screen"]["checks"]}
    margin = _metric(doc, "operating_margin")
    dcf = _metric(doc, "diluted_fcf_per_share")
    conv = _series(doc, "cash_conversion_3y")[0]
    fcf_rows = _series(doc, "free_cash_flow")

    why: list[dict[str, Any]] = []
    if margin:
        delta = (margin.get("change_detail") or {}).get("delta_pp")
        why.append({
            "check": "C1 영업이익률 개선",
            "passed": checks["C1_operating_margin_improved"]["passed"],
            "value": f"{margin['value'] * 100:,.2f}%" if margin["value"] is not None else "N/A",
            "change": f"{delta:+.2f}pp" if delta is not None else "N/A",
            "text": (f"영업이익률 {margin['value'] * 100:,.2f}% ({delta:+.2f}pp)"
                     if margin["value"] is not None and delta is not None else "영업이익률 계산 불가"),
        })
    if dcf:
        delta = (dcf.get("change_detail") or {}).get("delta_usd")
        why.append({
            "check": "C2 희석주당 FCF 개선",
            "passed": checks["C2_diluted_fcf_per_share_improved"]["passed"],
            "value": f"${dcf['value']:,.2f}/주" if dcf["value"] is not None else "N/A",
            "change": f"{delta:+,.2f}" if delta is not None else "N/A",
            "text": (f"희석주당 FCF ${dcf['value']:,.2f} ({delta:+,.2f})"
                     if dcf["value"] is not None and delta is not None else "희석주당 FCF 계산 불가"),
        })
    why.append({
        "check": "C3 3년 누적 FCF > 0",
        "passed": checks["C3_three_year_cumulative_fcf_positive"]["passed"],
        "value": (f"{checks['C3_three_year_cumulative_fcf_positive']['value'] / 1e9:,.3f} B$"
                  if checks["C3_three_year_cumulative_fcf_positive"].get("value") is not None else "N/A"),
        "change": None,
        "text": (f"3년 누적 FCF ${checks['C3_three_year_cumulative_fcf_positive']['value'] / 1e9:,.3f}B, "
                 f"현금전환 {conv['value'] * 100:,.0f}%" if conv["value"] is not None else "현금전환 계산 불가"),
    })

    # 같은 판정을 다르게 보는 근거(정량 안에서의 반대편)
    counter_bits: list[dict[str, Any]] = []
    caveats: list[dict[str, Any]] = []
    if fcf_rows:
        latest_fcf = fcf_rows[-1]
        limits = latest_fcf.get("limitations") or []
        if limits:
            caveats.append({
                "kind": "정량 · 입력 추적 주의",
                "text": "; ".join(limits[:2]),
                "evidence_kind": config.EVIDENCE_XBRL,
            })
        if len(fcf_rows) >= 2 and fcf_rows[-1]["value"] and fcf_rows[-2]["value"]:
            change = fcf_rows[-1]["value"] / fcf_rows[-2]["value"] - 1.0
            counter_bits.append({
                "kind": "정량 · 총 FCF 방향",
                "text": (f"총 FCF {fcf_rows[-2]['value'] / 1e9:,.3f}B → {fcf_rows[-1]['value'] / 1e9:,.3f}B "
                         f"({change * 100:+.1f}%) — 재고 축소 등 운전자본 회수가 섞였는지 원문 확인 필요"),
                "evidence_kind": config.EVIDENCE_XBRL,
            })
    v2 = doc.get("v2") or {}
    for signal in (v2.get("moat_direction") or {}).get("signals") or []:
        if signal.get("direction") == "-":
            counter_bits.append({
                "kind": f"해자 방향 신호 · {signal['input']}",
                "text": signal["detail"],
                "evidence_kind": signal["evidence_kind"],
            })
    for trigger in v2.get("falsification_triggers") or []:
        if trigger.get("status") == "관측됨":
            counter_bits.append({
                "kind": f"반증 관측 · {trigger['trigger_id']}",
                "text": f"{trigger['statement']} — {trigger['detail']}",
                "evidence_kind": trigger["evidence_kind"],
            })

    status = doc["screen_status"]
    if status == config.STATUS_CANDIDATE:
        headline = "좋아졌다 — 1차 게이트 3개를 모두 통과"
    elif status == config.STATUS_MIXED:
        headline = "엇갈린다 — 두 지표 중 하나만 개선"
    elif status == config.STATUS_WATCH:
        headline = "아직 아니다 — 두 지표 모두 개선되지 않음"
    else:
        headline = "판단 보류 — 필수 입력 결측"

    return {
        "question": "사업이 좋아졌나?",
        "answer": headline,
        "quant_label": status,
        "rule": doc["screen"]["rule_statement"],
        "why_this_verdict": why,
        "qualitative_status": (review or {}).get("status"),
        "counter_view": report.counterargument(doc),
        "counter_bits": counter_bits,
        "caveats": caveats,
        "note": "v1 동결 규칙의 정량 판정이다. v2 보조 지표(GP/A·Owner Earnings·해자 방향)는 판정을 바꾸지 않는다.",
    }


# ---------------------------------------------------------------------------
# ② 주가에 이미 반영됐나?
# ---------------------------------------------------------------------------
def _derived_eps(doc: dict[str, Any]) -> dict[str, Any] | None:
    """파생 EPS = 순이익 ÷ 희석주식수. 공시 EPS 태그가 아니라 계산값임을 밝힌다."""
    shares = None
    dcf = _metric(doc, "diluted_fcf_per_share")
    if dcf:
        for i in dcf.get("inputs", []):
            if i.get("input_id") == "diluted_shares":
                shares = i.get("value")
    net_income = None
    latest_end = doc["fiscal_period"]["latest_period_end"]
    conv = _series(doc, "cash_conversion_3y")
    if conv:
        for i in conv[0].get("inputs", []):
            if i.get("input_id") == "net_income" and i.get("period_end") == latest_end:
                net_income = i.get("value")
    if not net_income or not shares:
        return None
    return {"value": net_income / shares, "formula": "net_income / weighted_average_diluted_shares",
            "net_income": net_income, "diluted_shares": shares,
            "note": "공시 EPS 태그가 아니라 순이익÷희석주식수로 계산한 파생값"}


def _price_question(doc: dict[str, Any], a_doc: dict[str, Any] | None) -> dict[str, Any]:
    ctx = doc.get("price_context") or {}
    price = (ctx.get("price") or {}).get("value")
    v2 = doc.get("v2") or {}
    oe = v2.get("owner_earnings_range") or {}
    out: dict[str, Any] = {
        "question": "주가에 이미 반영됐나?",
        "close": price,
        "price_date": (ctx.get("price") or {}).get("price_date"),
        "price_verified": (ctx.get("price") or {}).get("verified"),
        "fcf_yield": ctx.get("fcf_yield_latest"),
        "fcf_yield_3y_avg": ctx.get("fcf_yield_3y_avg"),
        "fcf_yield_vs_3y_avg_pp": ctx.get("fcf_yield_vs_3y_avg_pp"),
        "peer_diff_pp": (ctx.get("peer") or {}).get("diff_pp"),
        "owner_earnings": oe.get("price_context"),
        "owner_earnings_range": {"low": oe.get("range_low"), "high": oe.get("range_high")},
        "margin_of_safety": {
            "number": None,
            "reason": ("할인율(자본비용)·성장률을 추정하지 않았다. 내재가치를 계산하지 않으므로 "
                       "안전마진 수치도 만들지 않고, 배수·수익률 구간만 적는다(§6.10·§6.11)."),
        },
        "eps_derived": _derived_eps(doc),
    }
    dcf = _metric(doc, "diluted_fcf_per_share")
    if price and dcf and dcf["value"] is not None:
        out["fcf_multiple"] = round(price / dcf["value"], 2)
    eps = out["eps_derived"]
    if price and eps and eps["value"]:
        out["eps_multiple"] = round(price / eps["value"], 2)

    ret = ctx.get("price_return") or {}
    price_change = ret.get("change_pct")
    margin_rec = _metric(doc, "operating_margin")
    dcf_rec = _metric(doc, "diluted_fcf_per_share")
    margin_delta = (margin_rec.get("change_detail") or {}).get("delta_pp") if margin_rec and margin_rec.get("change_detail") else None
    dcf_delta = (dcf_rec.get("change_detail") or {}).get("delta_usd") if dcf_rec and dcf_rec.get("change_detail") else None

    # 마진 비교가 회계기간·구성 왜곡으로 빠진 경우(§6.4)에는 이 칸에서도 쓰지 않는다.
    signals = (v2.get("moat_direction") or {}).get("signals") or []
    margin_usable = any(s.get("input") == "영업마진 방향" and s.get("direction") is not None
                        for s in signals) if signals else True
    if not margin_usable:
        out["margin_comparison_note"] = (
            "영업마진 변화는 이 해 회계기간·구성 왜곡으로 비교에서 제외했다(§6.4) — "
            + next((s.get("detail") for s in signals if s.get("input") == "영업마진 방향"), ""))
        margin_delta_used = None
    else:
        margin_delta_used = margin_delta

    bits = []
    if price_change is not None:
        bits.append(f"A→B 가격 {price_change * 100:+.1f}%")
    if margin_delta_used is not None:
        bits.append(f"영업이익률 {margin_delta_used:+.2f}pp")
    if dcf_delta is not None:
        bits.append(f"희석주당 FCF {dcf_delta:+,.2f}")
    out["price_vs_fundamentals"] = " · ".join(bits) if bits else None

    signs = [s for s in ((margin_delta_used or 0) if margin_delta_used is not None else None,
                         dcf_delta) if s is not None]
    up = bool(signs) and all(s > 0 for s in signs)
    down = bool(signs) and all(s < 0 for s in signs)
    mixed = bool(signs) and not up and not down

    if price is None:
        answer = "가격 데이터가 없어 판정 보류"
    elif price_change is None or not signs:
        answer = "가격 변화 또는 지표 변화가 없어 방향을 판정하지 않는다"
    elif price_change > 0 and down:
        answer = "가격이 먼저 움직였다 — 지표는 후퇴했는데 가격은 올랐다(기대 선반영)"
    elif price_change < 0 and up:
        answer = "가격이 지표를 따라오지 않았다 — 지표는 개선됐는데 가격은 내렸다"
    elif price_change > 0 and mixed:
        answer = "가격은 올랐지만 지표는 엇갈린다 — 개선과 후퇴가 섞여 기대가 먼저 반영됐을 수 있다"
    elif price_change < 0 and mixed:
        answer = "가격은 내렸지만 지표는 엇갈린다 — 어느 지표를 보느냐로 판정이 갈린다"
    elif price_change > 0 and up:
        answer = "지표와 가격이 같은 방향 — 실적 개선을 가격이 함께 반영"
    else:
        answer = "지표와 가격이 함께 후퇴 — 추가 반영 여부는 아래 배수로 본다"
    out["answer"] = answer
    out["how_to_read"] = ("여기는 '지금 사라'가 아니라 '지불 가격 대비 가치가 충분한가'를 보는 칸이다. "
                          "배수·수익률은 구간으로만 읽고, 점추정 목표주가를 만들지 않는다.")
    return out


# ---------------------------------------------------------------------------
# 근거 세 영역
# ---------------------------------------------------------------------------
def _filing_ref(doc: dict[str, Any], fiscal_label: str | None = None,
                period_start: str | None = None, period_end: str | None = None) -> dict[str, Any]:
    """공시 종류·회계기간·접수번호를 한 덩어리로 묶는다(v2.0.1 ③)."""
    period = doc.get("fiscal_period") or {}
    return {
        "form": doc.get("form"),
        "accession": doc.get("accession"),
        "accepted_at": doc.get("accepted_at"),
        "fiscal_period": fiscal_label or period.get("latest_label"),
        "period_start": period_start or period.get("latest_period_start"),
        "period_end": period_end or period.get("latest_period_end"),
        "filing_url": doc.get("filing_url"),
    }


def _source_label(filing: dict[str, Any], prefix: str) -> str:
    """`<규칙·절> · 10-K <accession> · FY2023 (2023-01-30~2024-01-28)` 형식."""
    span = ""
    if filing.get("period_start") and filing.get("period_end"):
        span = f" ({filing['period_start']}~{filing['period_end']})"
    return (f"{prefix} · {filing.get('form') or '10-K'} {filing.get('accession')} · "
            f"{filing.get('fiscal_period') or 'N/A'}{span}")


def _usd_m(value: float | None) -> str | None:
    return None if value is None else f"{value / 1e6:,.0f} M$"


def _evidence_sections(doc: dict[str, Any], business: dict[str, Any],
                       price_q: dict[str, Any], review: dict[str, Any] | None) -> dict[str, Any]:
    filing = _filing_ref(doc)
    filing_basis = []
    units = {"C1": "%", "C2": "$/주", "C3": "B$"}
    for item in business["why_this_verdict"]:
        check = item["check"]
        code = check.split()[0]
        changed = item["change"] not in (None, "N/A")
        if code == "C3":
            history = (doc.get("fiscal_period") or {}).get("history") or []
            span_label = (f"{history[0]['label']}~{history[-1]['label']}" if history
                          else (doc.get("fiscal_period") or {}).get("latest_label"))
            item_filing = _filing_ref(doc, span_label,
                                      history[0]["period_start"] if history else None,
                                      history[-1]["period_end"] if history else None)
        else:
            item_filing = filing
        filing_basis.append({
            "area": "공시 근거",
            "item": check,
            "passed": item["passed"],
            "value": item["value"],
            "unit": units.get(code),
            "change": (item["change"] if code == "C1" else
                       (f"{item['change']} $/주" if changed else None)),
            "change_unit": (("pp" if code == "C1" else "$/주") if changed else None),
            "text": item["text"],
            "evidence_kind": config.EVIDENCE_XBRL,
            "source": _source_label(item_filing, f"{config.RULE_VERSION} {code}"),
            "filing": item_filing,
        })
    for key, label, section in (("gp_to_assets", "GP/A(보조)", "§6.3"),
                                ("owner_earnings_range", "Owner Earnings 구간(보조)", "§6.6"),
                                ("shareholder_return", "주주환원율(현금 기준, 보조)", "§6.10")):
        block = ((doc.get("v2") or {}).get(key)) or {}
        if key == "gp_to_assets" and block.get("value") is not None:
            item_filing = _filing_ref(doc, block.get("fiscal_period"))
            filing_basis.append({
                "area": "공시 근거",
                "item": label,
                "passed": None,
                "value": f"{block['value'] * 100:,.2f}%",
                "unit": "%",
                "change": (f"{block['change_pp']:+.2f}pp" if block.get("change_pp") is not None else None),
                "change_unit": ("pp" if block.get("change_pp") is not None else None),
                "text": (f"총이익/총자산 {block['value'] * 100:,.2f}%"
                         + (f" ({block['change_pp']:+.2f}pp)" if block.get("change_pp") is not None else "")
                         + f" · 같은 날 {((block.get('peer') or {}).get('symbol'))} 대비 "
                         + (f"{block['peer']['gap_pp']:+.2f}pp" if (block.get("peer") or {}).get("gap_pp") is not None else "N/A")),
                "evidence_kind": config.EVIDENCE_XBRL,
                "supplementary_only": True,
                "source": _source_label(item_filing, section),
                "filing": item_filing,
            })
        elif key == "owner_earnings_range" and block.get("range_low") is not None:
            item_filing = _filing_ref(doc, block.get("fiscal_period"))
            filing_basis.append({
                "area": "공시 근거",
                "item": label,
                "passed": None,
                "value": f"{block['range_low'] / 1e9:,.3f} B$ ~ {block['range_high'] / 1e9:,.3f} B$",
                "unit": "B$",
                "change": None,
                "change_unit": None,
                "text": (f"총 CapEx 하한 ${block['range_low'] / 1e9:,.3f}B ~ D&A 상한 "
                         f"${block['range_high'] / 1e9:,.3f}B (폭 ${block.get('width', 0) / 1e6:,.0f}M)"),
                "evidence_kind": config.EVIDENCE_XBRL,
                "supplementary_only": True,
                "source": _source_label(item_filing, section),
                "filing": item_filing,
            })
        elif key == "shareholder_return" and (block.get("ratio_pct") is not None or block.get("total_return")):
            item_filing = _filing_ref(doc, block.get("fiscal_period"))
            total = block.get("total_return") or {}
            fcf = block.get("fcf") or {}
            ratio_pct = block.get("ratio_pct")
            filing_basis.append({
                "area": "공시 근거",
                "item": label,
                "passed": None,
                "value": (None if ratio_pct is None else f"{ratio_pct:,.2f}%"),
                "unit": "%",
                "change": None,
                "change_unit": None,
                "text": ((f"{block.get('basis')} — 총환원 {_usd_m(total.get('value'))} ÷ FCF "
                          f"{_usd_m(fcf.get('value'))} = {ratio_pct:,.2f}%") if ratio_pct is not None else
                         f"{block.get('basis')} — 총환원 또는 FCF가 없어 비율을 만들지 않았다"),
                "evidence_kind": config.EVIDENCE_XBRL,
                "supplementary_only": True,
                "source": _source_label(item_filing, section),
                "filing": item_filing,
            })

    for caveat in business.get("caveats") or []:
        filing_basis.append({
            "area": "공시 근거 · 추적 주의",
            "item": caveat["kind"],
            "passed": None,
            "value": None,
            "unit": None,
            "change": None,
            "change_unit": None,
            "text": caveat["text"],
            "evidence_kind": caveat["evidence_kind"],
            "source": _source_label(filing, "입력 메타"),
            "filing": filing,
        })

    counter_evidence = list(business["counter_bits"])
    counter_evidence.append({
        "kind": "정성 검토",
        "text": (review or {}).get("headline") or "뮤즈 정성 검토 없음",
        "evidence_kind": config.EVIDENCE_MDA if review else None,
    })
    for trigger in (doc.get("v2") or {}).get("falsification_triggers") or []:
        if trigger.get("status") in ("판정 보류", "적용 불가"):
            counter_evidence.append({
                "kind": f"반증 미확정 · {trigger['trigger_id']}",
                "text": f"{trigger['statement']} — {trigger['status']}: {trigger['detail']}",
                "evidence_kind": trigger["evidence_kind"],
            })

    return {
        "filing_basis": filing_basis,
        "counter_evidence": counter_evidence,
        "next_quarter_checks": _next_checks(doc),
    }


def _comparable_sales_definition(result: dict[str, Any]) -> dict[str, Any] | None:
    """HD·LOW comparable sales 정의 차이 기록 — 카드와 문서에 같은 내용을 싣는다."""
    block = (result.get("v2") or {}).get("comparable_sales_definition")
    if block:
        return block
    if DEFAULT_MDA_PATH.exists():
        payload = json.loads(DEFAULT_MDA_PATH.read_text(encoding="utf-8"))
        return payload.get("comparable_sales_definition")
    return None


def _book_checklist(path: Path | None = None) -> dict[str, Any]:
    path = path or DEFAULT_BOOK_CHECKLIST_PATH
    if not path.exists():
        return {"available": False, "status": "pending_user_verification",
                "status_label": "직접 확인 예정", "decision": "미정",
                "decision_status": "미정",
                "reason": f"{path} 없음"}
    payload = json.loads(path.read_text(encoding="utf-8"))
    status = (payload.get("summary") or {}).get("status", "pending_user_verification")
    return {
        "available": True,
        "status": status,
        "status_label": (payload.get("summary") or {}).get("status_label", "직접 확인 예정"),
        # ⑤ 사용자가 확인하기 전에는 `decision`이 확정처럼 읽히지 않도록 최상위 요약을 '미정'으로 둔다.
        #    원래 결정 블록은 `decision_source`에 그대로 보존한다(정보 손실 없음).
        "decision": ("미정" if status == "pending_user_verification"
                     else (payload.get("decision") or {}).get("decision", "미정")),
        "decision_status": "미정" if status == "pending_user_verification" else status,
        "decision_note": (
            "책 실물 대조는 사용자가 직접 확인할 예정이라 결정을 확정하지 않는다. "
            "`decision`은 '미정'이고, 확인이 끝나면 이 필드에 결정을 적는다."
            if status == "pending_user_verification" else None
        ),
        "decision_source": payload.get("decision"),
        "methodology_note": payload.get("methodology_note"),
        "summary": payload.get("summary"),
        "items": payload.get("items"),
    }


# ---------------------------------------------------------------------------
# v2.0.1 ① 값이 없는 필드의 사유(**null_fields**) — 누락 / 결측 / 보류
# ---------------------------------------------------------------------------
_NULL_RULES: tuple[tuple[tuple[str, str], str, str], ...] = (
    # (path에 모두 포함되어야 하는 조각들, status, reason)
    ((".q2_price", ".close"), NULL_STATUS_PENDING,
     "가격 컨텍스트가 이 실행에 없어 종가를 채우지 않았다(`python -m screen.cli prices` 필요)."),
    ((".q2_price", ".price_date"), NULL_STATUS_PENDING,
     "가격 컨텍스트가 이 실행에 없어 가격 일자를 채우지 않았다."),
    ((".q2_price", ".price_verified"), NULL_STATUS_PENDING,
     "교차 검증한 종가가 없어 검증 여부를 채우지 않았다."),
    ((".q2_price", ".fcf_yield"), NULL_STATUS_PENDING,
     "종가가 없으면 FCF 수익률을 만들지 않는다."),
    ((".q2_price", ".peer_diff_pp"), NULL_STATUS_PENDING,
     "같은 날 동종 종가가 없어 차이(%p)를 만들지 않았다."),
    (("price_context",), NULL_STATUS_PENDING,
     "해당 시점 가격 컨텍스트가 이 실행에 없다(`prices` 미실행 또는 그 시점 종가 미확보)."),
    (("filing_basis", ".unit"), NULL_STATUS_MISSING,
     "추적 주의·주석 항목은 수치가 아니므로 단위가 없다."),
    (("evidence_metrics", ".value"), NULL_STATUS_ABSENT,
     "이 지표가 계산되지 않았다(음의 자기자본 등 불안정한 입력). 사유는 해당 지표 레코드의 status·reasons에 있다."),
    (("owner_earnings_range", "ordering_note"), NULL_STATUS_MISSING,
     "두 끝값이 교차하지 않으면(총 CapEx ≥ D&A) 순서 주석을 만들지 않는다."),
    (("moat_direction.signals", ".direction"), NULL_STATUS_MISSING,
     "53주·사업매각으로 비교가 왜곡된 해의 마진 신호는 방향을 비우고 unresolved에 따로 남긴다(§6.4)."),
    (("moat_direction.roic", ".value"), NULL_STATUS_ABSENT,
     "ROIC가 N/A(보류)다 — 음의 자기자본 등으로 투하자본수익률을 계산하지 않았다."),
    ((".margin_of_safety.number",), NULL_STATUS_MISSING,
     "할인율(자본비용)·성장률을 추정하지 않았으므로 내재가치·안전마진 수치를 만들지 않는다(§6.10·§6.11)."),
    ((".margin_of_safety_number",), NULL_STATUS_MISSING,
     "할인율(자본비용)을 추정하지 않아 Owner Earnings 대비 안전마진 수치를 만들지 않는다(§6.10)."),
    ((".price_return",), NULL_STATUS_MISSING,
     "A→B 가격 변화율은 B 관측 문서에서만 계산한다(A 문서에는 비교 대상 시점이 없다)."),
    ((".annual_yields",), NULL_STATUS_MISSING,
     "연도별 FCF 수익률은 그 해 종가가 교차 검증된 경우에만 채운다(출처가 5년치만 제공한 해는 비운다)."),
    ((".price.note",), NULL_STATUS_MISSING,
     "가격 출처 메모가 없는 항목(단일 출처)은 note를 비우고 sources에 출처목록만 남긴다."),
    ((".why_this_verdict", ".change"), NULL_STATUS_MISSING,
     "C3(3년 누적)는 변화율 대신 금액만 쓰기로 동결 규칙에 정해져 있다."),
    ((".filing_basis", ".passed"), NULL_STATUS_MISSING,
     "보조 지표·추적 주의 항목은 1차 게이트 통과/미통과 판정 대상이 아니다(§6.1)."),
    ((".filing_basis", ".value"), NULL_STATUS_MISSING,
     "추적 주의 항목은 서술 주석이라 수치를 두지 않는다(내용은 text에 있다)."),
    ((".filing_basis", ".change"), NULL_STATUS_MISSING,
     "이 항목은 전년 대비 변화량을 표시하지 않는다(해당 공시에 비교 연도가 없거나 단일 시점 값)."),
    ((".trace.accession",), NULL_STATUS_MISSING,
     "3개년 누적·잔액 지표는 여러 공시·시점의 사실을 합치므로 하나의 접수번호로 표기하지 않는다."),
    ((".trace.filing_url",), NULL_STATUS_MISSING,
     "위와 같은 이유로 단일 공시 URL을 대표값으로 쓰지 않는다(개별 입력의 trace에 태그·fact_id가 있다)."),
    ((".trace.inputs", ".fact_id"), NULL_STATUS_MISSING,
     "재무상태표 잔액(instant) 입력은 태그·값만 남기고 fact_id를 기록하지 않았다(원공시 태그는 tag에 있다)."),
    ((".trace.inputs", ".context_ref"), NULL_STATUS_MISSING,
     "재무상태표 잔액(instant) 입력에는 context_ref를 남기지 않았다(태그·값은 inputs에 있다)."),
    ((".trace.inputs", ".statement"), NULL_STATUS_MISSING,
     "재무상태표 잔액(instant) 입력에는 statement 표기를 남기지 않았다."),
    ((".trace.inputs", ".reason"), NULL_STATUS_MISSING,
     "입력이 존재하는 항목은 결측 사유가 없다."),
    ((".change_vs_prior",), NULL_STATUS_MISSING,
     "변화 라벨(개선/악화/동률)은 영업이익률·희석주당 FCF에만 붙인다(나머지는 change_detail의 금액만 둔다)."),
    ((".change_detail",), NULL_STATUS_MISSING,
     "직전 회계연도 비교값이 없거나(첫 연도·잔액 지표) 변화 상세를 만들지 않는다."),
    ((".gp_to_assets.series", ".value"), NULL_STATUS_ABSENT,
     "그 회계연도 말 총자산이 이 10-K 재무상태표에 없다(재무상태표는 2개년만 제시)."),
    ((".gp_to_assets.series", ".change_pp"), NULL_STATUS_ABSENT,
     "직전 회계연도 값이 없어 변화(%p)를 계산하지 못했다."),
    ((".falsification_triggers", ".observed"), NULL_STATUS_MISSING,
     "판정 보류·적용 불가 트리거는 관측 여부(True/False)를 확정하지 않는다."),
    (("verdict.qualitative_review",), NULL_STATUS_MISSING,
     "뮤즈 정성 검토가 이 실행에 포함되지 않았다."),
    (("q1_business", ".qualitative_status"), NULL_STATUS_MISSING,
     "뮤즈 정성 검토가 이 실행에 포함되지 않아 정성 라벨이 없다."),
    (("verdict.combined_label",), NULL_STATUS_MISSING,
     "정성 검토가 없으면 정량·정성 결합 라벨을 만들지 않는다."),
    (("counter_evidence", ".evidence_kind"), NULL_STATUS_MISSING,
     "뮤즈 정검 미포함 등 성격(evidence_kind)을 특정하지 않는 반대 근거는 비운다."),
    (("q2_price", "owner_earnings_range"), NULL_STATUS_MISSING,
     "Owner Earnings 구간을 만들지 못해 배수 구간을 표시하지 않는다(사유는 v2_supplementary.owner_earnings_range.status)."),
    (("gp_to_assets", ".value"), NULL_STATUS_ABSENT,
     "총이익 또는 총자산이 결측이라 GP/A를 만들지 못했다(사유는 reasons·metric_status)."),
    (("gp_to_assets", ".change_pp"), NULL_STATUS_ABSENT,
     "직전 연도 GP/A 값이 없어 변화(%p)를 계산하지 못했다."),
    (("gp_to_assets", "peer"), NULL_STATUS_MISSING,
     "같은 관측일 비교 대상(동종 기업)이 이 실행에 없어 peer 비교를 만들지 않았다."),
    (("owner_earnings_range", ".value"), NULL_STATUS_ABSENT,
     "Owner Earnings 필수 입력(영업현금·CapEx·D&A)이 결측이라 구간을 만들지 못했다."),
    (("owner_earnings_range", ".range_low"), NULL_STATUS_ABSENT,
     "필수 입력이 결측이라 구간 하단값을 만들지 못했다."),
    (("owner_earnings_range", ".range_high"), NULL_STATUS_ABSENT,
     "필수 입력이 결측이라 구간 상단값을 만들지 못했다."),
    (("owner_earnings_range", ".width"), NULL_STATUS_ABSENT,
     "구간을 만들지 못해 폭을 계산하지 못했다."),
    (("owner_earnings_range", ".per_share"), NULL_STATUS_ABSENT,
     "구간 또는 희석주식수가 없어 주당 구간을 만들지 못했다."),
    (("shareholder_return", ".dividends_paid"), NULL_STATUS_ABSENT,
     "배당금 지급 태그(PaymentsOfDividendsCommonStock 등)가 이 공시에 없어 값을 만들지 못했다."),
    (("shareholder_return", ".share_repurchase"), NULL_STATUS_ABSENT,
     "자사주 매입 태그(PaymentsForRepurchaseOfCommonStock 등)가 이 공시에 없어 값을 만들지 못했다."),
    (("shareholder_return", ".total_return"), NULL_STATUS_ABSENT,
     "배당 또는 자사주가 결측이라 총환원액을 만들지 못했다."),
    (("shareholder_return", ".ratio"), NULL_STATUS_ABSENT,
     "총환원액 또는 FCF가 없어 주주환원율을 계산하지 못했다."),
    (("shareholder_return", ".series"), NULL_STATUS_ABSENT,
     "해당 회계연도의 배당·자사주 또는 FCF가 결측이라 추이 값을 만들지 못했다."),
    ((".strongest_counterargument",), NULL_STATUS_MISSING,
     "반대 근거는 별도 문장으로만 적고 구조화된 블록은 만들지 않았다."),
    ((".shareholder_yield_on_market_cap", ".value"), NULL_STATUS_PENDING,
     "시가총액(관측일 종가 × 그 시점 발행주식수) 분모 주주환원 수익률은 B 시점 주식수가 확정되기 전이라 보류다."),
)

_GENERIC_NULL_REASON = (
    "이 실행에서 값이 만들어지지 않았다 — 상위 블록의 status·reasons를 함께 읽는다."
)


def _iter_null_paths(node: Any, path: str = ""):
    """dict/list를 따라가며 값이 None인 잎의 경로를 낸다(목록 인덱스 포함)."""
    if isinstance(node, dict):
        for key, value in node.items():
            child = f"{path}.{key}" if path else key
            if value is None:
                yield child
            else:
                yield from _iter_null_paths(value, child)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            child = f"{path}[{index}]"
            if value is None:
                yield child
            else:
                yield from _iter_null_paths(value, child)


def _null_entry(path: str) -> dict[str, Any]:
    for needles, status, reason in _NULL_RULES:
        if all(needle in path for needle in needles):
            return {"path": path, "status": status, "reason": reason}
    return {"path": path, "status": NULL_STATUS_MISSING, "reason": _GENERIC_NULL_REASON}


def null_fields(card: dict[str, Any]) -> list[dict[str, Any]]:
    """카드의 모든 null 잎을 경로·status·사유와 함께 열거한다(결정적 순서)."""
    return [_null_entry(path) for path in _iter_null_paths(card)]


# ---------------------------------------------------------------------------
# v2.0.1 ② enum 검증
# ---------------------------------------------------------------------------
def _lookup(card: dict[str, Any], path: str) -> Any:
    node: Any = card
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def card_enum_violations(card: dict[str, Any]) -> list[str]:
    """카드가 `ENUMS`를 어기면 사유 문자열을 돌려준다(빈 목록이면 통과)."""
    out: list[str] = []
    for path in ("verdict.quant_status_a", "verdict.quant_status_b",
                 "two_questions.q1_business.quant_label", "v2_review.status"):
        value = _lookup(card, path)
        allowed = ENUMS[path]
        if value is None:
            out.append(f"{path}: 값이 없다(null) — 허용값 {allowed}")
        elif value not in allowed:
            out.append(f"{path}: '{value}'는 허용값 {allowed}에 없다")
    book = card.get("buffett_book_checklist") or {}
    status = book.get("status")
    if status not in ENUMS["buffett_book_checklist.status"]:
        out.append(f"buffett_book_checklist.status: '{status}'는 허용값 "
                   f"{ENUMS['buffett_book_checklist.status']}에 없다")
    for item in card.get("null_fields") or []:
        if item.get("status") not in ENUMS["null_fields[].status"]:
            out.append(f"null_fields[{item.get('path')}].status: '{item.get('status')}'는 허용값에 없다")
    return out


def validate_case_card(card: dict[str, Any]) -> None:
    """enum·null 사유·중복 필드 정합성을 생성 시점에 검증한다(실패 시 AssertionError)."""
    violations = card_enum_violations(card)
    assert not violations, "사례 카드 enum 위반: " + "; ".join(violations)
    # 값이 없는 필드는 모두 null_fields에 사유가 있어야 한다.
    registered = {item["path"] for item in card.get("null_fields") or []}
    missing = sorted(set(_iter_null_paths(card)) - registered)
    assert not missing, f"null_fields에 사유가 없는 결측 필드: {missing}"
    for item in card.get("null_fields") or []:
        assert item.get("reason"), f"사유 없는 결측 항목: {item}"
    assert "null_policy" in card, "null_policy 안내문이 빠졌다"
    assert_card_consistency(card)


# ---------------------------------------------------------------------------
# v2.0.1 ④ 중복 필드 정합성
# ---------------------------------------------------------------------------
def assert_card_consistency(card: dict[str, Any]) -> None:
    """같은 값을 여러 위치에 쓰는 필드가 어긋나면 바로 멈춘다(생성 시점 assert)."""
    q1 = card["two_questions"]["q1_business"]
    q2 = card["two_questions"]["q2_price"]
    verdict = card["verdict"]
    evidence = card["evidence_sections"]

    assert q1["quant_label"] == verdict["quant_status_b"], (
        f"quant_label({q1['quant_label']}) != verdict.quant_status_b({verdict['quant_status_b']})")
    assert q1["quant_label"] == (card["observation_dates"]["B"] or {}).get("screen_status"), (
        "quant_label이 observation_dates.B.screen_status와 다르다")
    assert evidence["next_quarter_checks"] == card["next_quarter_checks"], (
        "evidence_sections.next_quarter_checks가 top-level next_quarter_checks와 다르다")

    # ① 질문의 why_this_verdict ↔ [공시 근거] 표의 같은 항목
    basis = {row["item"]: row for row in evidence["filing_basis"]}
    for row in q1["why_this_verdict"]:
        matched = basis.get(row["check"])
        assert matched is not None, f"filing_basis에 {row['check']}가 없다"
        assert matched["passed"] == row["passed"], f"{row['check']} 통과 여부가 두 곳에서 다르다"
        assert matched["value"] == row["value"], f"{row['check']} 값이 두 곳에서 다르다"

    # ② 질문 종가 ↔ price_context.B 종가
    close = (((card.get("price_context") or {}).get("B") or {}).get("price") or {}).get("value")
    assert q2.get("close") == close, f"q2.close({q2.get('close')}) != price_context.B.price({close})"

    # v2 병기 블록 ↔ v2_supplementary
    v2s = card.get("v2_supplementary") or {}
    moat_direction = (v2s.get("moat_direction") or {}).get("direction")
    if card.get("v2_review") is not None:
        assert moat_direction is not None, "v2_review가 있는데 moat_direction 방향이 없다"
    sr = v2s.get("shareholder_return") or {}
    if sr and sr.get("fiscal_period"):
        assert sr["fiscal_period"] == (
            (sr.get("period_alignment") or {}).get("cash_flow_fiscal_period")
        ), "shareholder_return 회계연도가 period_alignment와 다르다"
        if sr.get("total_return") and sr.get("fcf"):
            total_value = (sr.get("total_return") or {}).get("value")
            fcf_value = (sr.get("fcf") or {}).get("value")
            if total_value is not None and fcf_value:
                expected = total_value / fcf_value
                assert abs(expected - (sr.get("ratio") or 0)) < 1e-9, (
                    "shareholder_return 비율이 총환원÷FCF와 다르다")

    book = card.get("buffett_book_checklist") or {}
    if book.get("status") == "pending_user_verification":
        assert book.get("decision") in ("미정", None), (
            "pending_user_verification인데 decision이 확정값처럼 보인다")


def build_case_cards(result: dict[str, Any], book_checklist_path: Path | None = None) -> dict[str, Any]:
    comparison = {c["symbol"]: c for c in result["comparison"]}
    comparison = {c["symbol"]: c for c in result["comparison"]}
    docs: dict[tuple[str, str], dict[str, Any]] = {
        (d["symbol"], d["as_of_label"]): d for d in result["documents"]
    }
    comparable_definition = _comparable_sales_definition(result)
    cards: list[dict[str, Any]] = []

    for symbol, comp in comparison.items():
        b = docs.get((symbol, "B"))
        a = docs.get((symbol, "A"))
        if b is None:
            continue
        review = b.get("qualitative_review") or Q.review_for(symbol, "B")
        v2 = b.get("v2") or {}
        business = _business_question(b, review)
        price_q = _price_question(b, a)

        card = {
            "schema_version": CASE_CARD_SCHEMA,
            "card_id": f"{symbol}-B-{b['trading_date']}",
            "symbol": symbol,
            "company_name": b.get("company_name"),
            "cik": b.get("cik"),
            "audience": "자비스 팀(JSON 소비) · 민준(주 사용자, 2분 리뷰)",
            "focus_observation": "B",
            "observation_dates": {
                label: {
                    "trading_date": (docs.get((symbol, label)) or {}).get("trading_date"),
                    "as_of": (docs.get((symbol, label)) or {}).get("as_of"),
                    "fiscal_period": ((docs.get((symbol, label)) or {}).get("fiscal_period") or {}).get("latest_label"),
                    "accession": (docs.get((symbol, label)) or {}).get("accession"),
                    "filing_url": (docs.get((symbol, label)) or {}).get("filing_url"),
                    "screen_status": (docs.get((symbol, label)) or {}).get("screen_status"),
                }
                for label in ("A", "B")
            },
            # --- 2분 리뷰의 두 질문 ---------------------------------------
            "two_questions": {
                "q1_business": business,
                "q2_price": price_q,
            },
            "evidence_sections": _evidence_sections(b, business, price_q, review),
            # --- 기존 필드(자비스 소비 호환) ------------------------------
            "verdict": {
                "quant_status_a": comp.get("quant_status_a"),
                "quant_status_b": comp.get("quant_status_b"),
                "transition": comp.get("transition"),
                "transition_detail": comp.get("transition_detail"),
                "caveat": comp.get("caveat"),
                "rule_version": b["screen"]["rule_version"],
                "rule_statement": b["screen"]["rule_statement"],
                "reasons": b["screen"]["reasons"],
                "qualitative_review": review,
                "combined_label": (review or {}).get("combined_label"),
                "one_line": (
                    f"{symbol} {b['fiscal_period']['latest_label']} 정량 판정은 "
                    f"{comp.get('quant_status_b')}"
                    + (f", 뮤즈 정성 검토는 {(review or {}).get('status')}" if (review or {}).get("status") else "")
                    + "."
                ),
            },
            "evidence_metrics": _evidence(b),
            "strongest_counterargument": {
                "text": report.counterargument(b),
                "branch": report.counterargument_branch(b),
                "owner": "팀 1차 분석 · 뮤즈 원문 대조 대상",
            },
            "price_context": {
                "A": (a or {}).get("price_context"),
                "B": b.get("price_context"),
                "how_to_read": (
                    "가격은 관측일 정규장 종가(교차 검증 통과)이고, FCF 수익률은 그 시점까지 "
                    "공개된 연차공시의 희석주당 FCF를 종가로 나눈 단순 비율이다. "
                    "할인율·성장률 가정 역산(DCF)이 아니며 시장 컨센서스가 아니다."
                ),
            },
            "next_quarter_checks": _next_checks(b),
            # --- v2 보조 지표 ---------------------------------------------
            "v2_supplementary": {
                "supplement_version": config.V2_SUPPLEMENT_VERSION,
                "rule_sections": (v2.get("rule_sections") or {}),
                "gp_to_assets": v2.get("gp_to_assets"),
                "owner_earnings_range": v2.get("owner_earnings_range"),
                "shareholder_return": v2.get("shareholder_return"),
                "comparable_sales_definition": comparable_definition,
                "moat_direction": v2.get("moat_direction"),
                "falsification_triggers": v2.get("falsification_triggers"),
                "affects_primary_gate": False,
            },
            "v2_review": v2.get("review"),
            "buffett_book_checklist": _book_checklist(book_checklist_path),
            "outcome": _outcome_block(result, symbol),
            "filing_links": {
                "A": {"accession": (a or {}).get("accession"), "url": (a or {}).get("filing_url"),
                      "primary_document_url": (a or {}).get("primary_document_url")},
                "B": {"accession": b.get("accession"), "url": b.get("filing_url"),
                      "primary_document_url": b.get("primary_document_url")},
            },
            "limitations": [
                "현재 시점의 사실을 알고 수행한 역사적 재현이다. 이 카드는 최신 투자 판단이 아니다.",
                "두 회사만 비교했다. 업종 순위·매수 확률·목표주가는 산출하지 않는다.",
                "정성 검토(뮤즈)는 숫자 판정을 덮어쓰지 않는다. 두 라벨을 함께 읽어야 한다.",
                "가격 지표는 단순 비율이며, 역산 시나리오·민감도는 범위 밖(보류)이다.",
                "v2 보조 지표(GP/A·Owner Earnings·주주환원율·해자 방향·반증)는 1차 게이트 판정을 바꾸지 않는다.",
                "버핏 책 실물 대조는 사용자가 직접 확인할 예정(pending_user_verification)이다. "
                "확인 전에는 '책으로 확인했다'고 쓰지 않는다.",
                "HD·LOW의 comparable sales 정의가 동일하지 않아 방향 비교만 허용한다(F1 판정 보류 유지).",
            ],
        }
        # ① 값이 없는 필드의 사유 등록(결정적 순서) — 이후 assert가 전수 검사한다.
        card["null_policy"] = NULL_POLICY
        card["null_fields"] = null_fields(card)
        # ②·④ 생성 시점 검증(enum·결석 사유·중복 필드 정합성)
        validate_case_card(card)
        cards.append(card)

    return {
        "schema_version": CASE_CARD_SCHEMA,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "audience": "자비스 팀 · 민준(주 사용자)",
        "focus_observation": "B",
        "rule_version": config.RULE_VERSION,
        "formula_version": config.FORMULA_VERSION,
        "v2_supplement_version": config.V2_SUPPLEMENT_VERSION,
        "null_policy": NULL_POLICY,
        "enums": ENUMS,
        "enum_notes": ENUM_NOTES,
        "comparable_sales_definition": comparable_definition,
        "read_flow": {
            "seconds": 120,
            "steps": [
                "① 사업이 좋아졌나? — 왜 이 판정인가 / 다르게 볼 근거",
                "② 주가에 이미 반영됐나? — 실적 대비 가격 / 장기 보유 관점 FCF·Owner Earnings 수익률",
                "근거 세 영역 — [공시 근거] [반대 근거] [다음 분기 확인]",
            ],
            "rules": [
                "정량 판정(v1)은 덮어쓰지 않는다. v2 보조 지표는 병기만 한다.",
                "v2 리뷰(해자 방향·반증 3종)가 비면 status가 '미확정'이 된다.",
            ],
        },
        "buffett_book_checklist": _book_checklist(book_checklist_path),
        "cards": cards,
        "field_guide": {
            "two_questions.q1_business": "① 사업이 좋아졌나? — 동결 규칙의 판정과 그 근거, 다르게 볼 근거",
            "two_questions.q2_price": "② 주가에 이미 반영됐나? — 종가·FCF 수익률·Owner Earnings 구간·배수, 안전마진 수치는 만들지 않음",
            "evidence_sections.filing_basis": "공시 근거 — XBRL로 검증되는 수치만. source에 10-K 접수번호·회계기간, value에 단위를 병기",
            "evidence_sections.counter_evidence": "반대 근거 — 정량 반대편·MD&A·미확정 반증",
            "evidence_sections.next_quarter_checks": "다음 분기 확인 — 동결 규칙 C1~C3 + v2 반증 3종",
            "verdict": "v1 동결 규칙의 판정(덮어쓰지 않는다)",
            "evidence_metrics": "근거 수치 4개(영업이익률·FCF·희석주당 FCF·3년 현금전환) + ROIC 보조",
            "v2_supplementary": "GP/A·Owner Earnings 구간·주주환원율(현금 기준)·comparable sales 정의·moat_direction·falsification_triggers (보조)",
            "v2_supplementary.shareholder_return": "현금 기준 배당·자사주 ÷ 같은 회계연도 FCF. 시총 기준 수익률은 주식수 미확정으로 보류",
            "v2_review": "v2 필드가 모두 채워졌는지의 검증 결과(확정/미확정)",
            "buffett_book_checklist": "책 실물 대조 상태 — pending_user_verification(직접 확인 예정), decision은 '미정'",
            "outcome": "B 판정 고정 후 사후 평가(분리 필드, 판정에 미반영)",
            "null_fields": NULL_POLICY,
            "enums": "verdict.quant_status_*·q1.quant_label·v2_review.status·buffett_book_checklist.status의 허용값",
        },
    }
