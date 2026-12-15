"""Case cards — 2분 리뷰용 카드 (자비스 '기업 발굴 노트' 화면 구조).

카드의 읽기 순서는 화면 예시와 같다.

    ① 사업이 좋아졌나?     → 왜 이 판정인가 / 다르게 볼 근거
    ② 주가에 이미 반영됐나? → 실적 대비 가격 / 장기 보유 관점 FCF·Owner Earnings 수익률
    근거 세 영역           → [공시 근거] [반대 근거] [다음 분기 확인]

지키는 선:
* 정량 판정(v1)과 정성 검토, 사후 평가(outcome), v2 보조 지표는 각각 별도 키다. 서로 덮어쓰지 않는다.
* v2 필드(GP/A·Owner Earnings 구간·moat_direction·falsification_triggers)는 `v2_supplementary`에
  그대로 실리고, 비어 있으면 `v2_review.status`가 '미확정'이 된다.
* 버핏 책 대조는 사용자가 직접 확인할 예정(`pending_user_verification`)이며, 확인 전에는
  '책으로 확인했다'고 쓰지 않는다.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from . import config, qualitative as Q, report

CASE_CARD_SCHEMA = "case-cards-2.0.0"
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BOOK_CHECKLIST_PATH = ROOT / "data" / "v2" / "buffett_book_checklist.json"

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
            "value": f"${dcf['value']:,.2f}" if dcf["value"] is not None else "N/A",
            "change": f"{delta:+,.2f}" if delta is not None else "N/A",
            "text": (f"희석주당 FCF ${dcf['value']:,.2f} ({delta:+,.2f})"
                     if dcf["value"] is not None and delta is not None else "희석주당 FCF 계산 불가"),
        })
    why.append({
        "check": "C3 3년 누적 FCF > 0",
        "passed": checks["C3_three_year_cumulative_fcf_positive"]["passed"],
        "value": (f"${checks['C3_three_year_cumulative_fcf_positive']['value'] / 1e9:,.3f}B"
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
def _evidence_sections(doc: dict[str, Any], business: dict[str, Any],
                       price_q: dict[str, Any], review: dict[str, Any] | None) -> dict[str, Any]:
    filing_basis = []
    for item in business["why_this_verdict"]:
        filing_basis.append({
            "area": "공시 근거",
            "item": item["check"],
            "passed": item["passed"],
            "value": item["value"],
            "change": item["change"],
            "text": item["text"],
            "evidence_kind": config.EVIDENCE_XBRL,
            "source": f"{config.RULE_VERSION} · {doc['accession']}",
        })
    for key, label in (("gp_to_assets", "GP/A(보조)"), ("owner_earnings_range", "Owner Earnings 구간(보조)")):
        block = ((doc.get("v2") or {}).get(key)) or {}
        if key == "gp_to_assets" and block.get("value") is not None:
            filing_basis.append({
                "area": "공시 근거",
                "item": label,
                "passed": None,
                "value": f"{block['value'] * 100:,.2f}%",
                "change": (f"{block['change_pp']:+.2f}pp" if block.get("change_pp") is not None else None),
                "text": (f"총이익/총자산 {block['value'] * 100:,.2f}%"
                         + (f" ({block['change_pp']:+.2f}pp)" if block.get("change_pp") is not None else "")
                         + f" · 같은 날 {((block.get('peer') or {}).get('symbol'))} 대비 "
                         + (f"{block['peer']['gap_pp']:+.2f}pp" if (block.get("peer") or {}).get("gap_pp") is not None else "N/A")),
                "evidence_kind": config.EVIDENCE_XBRL,
                "supplementary_only": True,
                "source": "§6.3",
            })
        elif key == "owner_earnings_range" and block.get("range_low") is not None:
            filing_basis.append({
                "area": "공시 근거",
                "item": label,
                "passed": None,
                "value": f"${block['range_low'] / 1e9:,.3f}B ~ ${block['range_high'] / 1e9:,.3f}B",
                "change": None,
                "text": (f"총 CapEx 하한 ${block['range_low'] / 1e9:,.3f}B ~ D&A 상한 "
                         f"${block['range_high'] / 1e9:,.3f}B (폭 ${block.get('width', 0) / 1e6:,.0f}M)"),
                "evidence_kind": config.EVIDENCE_XBRL,
                "supplementary_only": True,
                "source": "§6.6",
            })

    for caveat in business.get("caveats") or []:
        filing_basis.append({
            "area": "공시 근거 · 추적 주의",
            "item": caveat["kind"],
            "passed": None,
            "value": None,
            "change": None,
            "text": caveat["text"],
            "evidence_kind": caveat["evidence_kind"],
            "source": f"{doc['accession']} 입력 메타",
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


def _book_checklist(path: Path | None = None) -> dict[str, Any]:
    path = path or DEFAULT_BOOK_CHECKLIST_PATH
    if not path.exists():
        return {"available": False, "status": "pending_user_verification",
                "status_label": "직접 확인 예정", "reason": f"{path} 없음"}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        "available": True,
        "status": payload.get("summary", {}).get("status", "pending_user_verification"),
        "status_label": payload.get("summary", {}).get("status_label", "직접 확인 예정"),
        "decision": payload.get("decision"),
        "methodology_note": payload.get("methodology_note"),
        "summary": payload.get("summary"),
        "items": payload.get("items"),
    }


def build_case_cards(result: dict[str, Any], book_checklist_path: Path | None = None) -> dict[str, Any]:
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
                "v2 보조 지표(GP/A·Owner Earnings·해자 방향·반증)는 1차 게이트 판정을 바꾸지 않는다.",
                "버핏 책 실물 대조는 사용자가 직접 확인할 예정(pending_user_verification)이다. "
                "확인 전에는 '책으로 확인했다'고 쓰지 않는다.",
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
        "v2_supplement_version": config.V2_SUPPLEMENT_VERSION,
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
            "evidence_sections.filing_basis": "공시 근거 — XBRL로 검증되는 수치만",
            "evidence_sections.counter_evidence": "반대 근거 — 정량 반대편·MD&A·미확정 반증",
            "evidence_sections.next_quarter_checks": "다음 분기 확인 — 동결 규칙 C1~C3 + v2 반증 3종",
            "verdict": "v1 동결 규칙의 판정(덮어쓰지 않는다)",
            "evidence_metrics": "근거 수치 4개(영업이익률·FCF·희석주당 FCF·3년 현금전환) + ROIC 보조",
            "v2_supplementary": "GP/A·Owner Earnings 구간·moat_direction·falsification_triggers (보조)",
            "v2_review": "v2 필드가 모두 채워졌는지의 검증 결과(확정/미확정)",
            "buffett_book_checklist": "책 실물 대조 상태 — pending_user_verification(직접 확인 예정)",
            "outcome": "B 판정 고정 후 사후 평가(분리 필드, 판정에 미반영)",
        },
    }
