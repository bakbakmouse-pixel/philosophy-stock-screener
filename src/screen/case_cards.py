"""Case cards for a 2-minute review by the JARVIS team and 민준 (main user).

One card per company, focused on the B observation date.  A card is meant to be
read in this order:

    한 줄 결론 → A→B 판정 → 근거 수치(4개 + ROIC) → 가장 강한 반대 근거
    → 가격 지표 → 다음 분기 확인 항목 → 사후 평가(분리)

The card never merges the quantitative verdict with the qualitative review and
never merges the post-B outcome with the B judgement: those live in their own
keys with an explicit separation note.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from . import config, qualitative as Q, report

CASE_CARD_SCHEMA = "case-cards-1.0.0"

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


def build_case_cards(result: dict[str, Any]) -> dict[str, Any]:
    comparison = {c["symbol"]: c for c in result["comparison"]}
    docs: dict[tuple[str, str], dict[str, Any]] = {
        (d["symbol"], d["as_of_label"]): d for d in result["documents"]
    }
    cards: list[dict[str, Any]] = []

    for symbol, comp in comparison.items():
        b = docs.get((symbol, "B"))
        a = docs.get((symbol, "A"))
        if b is None:
            continue
        review = b.get("qualitative_review") or Q.review_for(symbol, "B")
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
            ],
        }
        cards.append(card)

    return {
        "schema_version": CASE_CARD_SCHEMA,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "audience": "자비스 팀 · 민준(주 사용자)",
        "focus_observation": "B",
        "rule_version": config.RULE_VERSION,
        "formula_version": config.FORMULA_VERSION,
        "cards": cards,
        "field_guide": {
            "verdict.quant_status_b": "동결 규칙(screen-rules-v1.0.0)의 정량 판정 — 덮어쓰지 않는다",
            "verdict.qualitative_review": "뮤즈 정성 보정(별도 필드, 판정 대체 아님)",
            "evidence_metrics": "근거 수치 4개(영업이익률·FCF·희석주당 FCF·3년 현금전환) + ROIC 보조",
            "strongest_counterargument": "가장 강한 반대 근거와 그 근거가 뒤집히는 조건",
            "price_context": "관측일 종가·FCF 수익률·3년 평균·동종 비교 (할인·역산 아님)",
            "next_quarter_checks": "다음 공시에서 확인할 항목과 임계값",
            "outcome": "B 판정 고정 후 사후 평가(분리 필드, 판정에 미반영)",
        },
    }
