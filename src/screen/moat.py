"""해자 방향(§6.4)과 반증 기준(§6.7) — v2 리뷰 필드.

두 필드는 **정량 판정을 덮어쓰지 않는다.** v1 라벨(혼재/관찰/보류/후보)은 그대로 두고
`moat_direction`·`falsification_triggers`를 별도 필드로 병기한다.

근거의 성격을 섞지 않는다
------------------------
* ``config.EVIDENCE_XBRL``: 원공시 XBRL 사실값으로 직접 계산되는 항목(영업마진 방향,
  GP/A 방향, ROIC, 투하자본 증가율).
* ``config.EVIDENCE_MDA``: MD&A 서술(기존점 매출·거래건수·객단가)로만 확인되는 항목.
  이 파이프라인은 MD&A 수치를 스스로 검증하지 않으므로 ``verified_by_pipeline: false``로
  남기고 판정 근거로 단독 사용하지 않는다.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import config, facts as F
from . import metrics as M

POS, NEG, FLAT = "+", "-", "0"

STATUS_CONFIRMED = "확정"
STATUS_UNCONFIRMED = "미확정"

TRIGGER_OBSERVED = "관측됨"
TRIGGER_NOT_OBSERVED = "관측 안 됨"
TRIGGER_UNDECIDED = "판정 보류"
TRIGGER_NOT_APPLICABLE = "적용 불가"


# ---------------------------------------------------------------------------
# MD&A 관측값 (파이프라인 미검증 · 뮤즈 원문 대조 기록)
# ---------------------------------------------------------------------------
def load_mda_observations(path: Path, symbol: str | None = None) -> dict[str, Any]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if symbol is None:
        return payload
    return {
        "symbol": symbol,
        "source": payload.get("source"),
        "verified_by_pipeline": payload.get("verified_by_pipeline", False),
        "periods": (payload.get("companies") or {}).get(symbol, {}),
        "note": payload.get("note"),
        # v2.0.1: 양사 comparable sales 정의가 동일하지 않다는 기록(방향 비교만 허용).
        "comparable_sales_definition": payload.get("comparable_sales_definition"),
    }


def _mda_signal(mda: dict[str, Any], period: str) -> dict[str, Any]:
    row = (mda.get("periods") or {}).get(period) or {}
    comp, txn = row.get("comp_sales_pct"), row.get("transactions_pct")
    if comp is None and txn is None:
        return {"input": "기존점 매출·거래건수(MD&A)", "evidence_kind": config.EVIDENCE_MDA,
                "direction": None, "detail": "MD&A 관측값 없음 — 원문 대조 필요",
                "verified_by_pipeline": False}
    values = [v for v in (comp, txn) if v is not None]
    direction = NEG if all(v < 0 for v in values) else POS if all(v > 0 for v in values) else FLAT
    parts = []
    if comp is not None:
        parts.append(f"기존점 매출 {comp:+.1f}%")
    if txn is not None:
        parts.append(f"거래건수 {txn:+.1f}%")
    return {
        "input": "기존점 매출·거래건수(MD&A)",
        "evidence_kind": config.EVIDENCE_MDA,
        "direction": direction,
        "detail": ", ".join(parts) + f" ({period}) — 원문 대조 기록, 파이프라인 미검증",
        "verified_by_pipeline": False,
    }


# ---------------------------------------------------------------------------
# 투자자본 (ROIC와 같은 정의, §6.2)
# ---------------------------------------------------------------------------
def invested_capital(filing: dict[str, Any], period_end: str) -> dict[str, Any] | None:
    values, source = M._balance_values(filing, period_end)
    picked = {key: M._lookup(values, tags) for key, tags in M._BS.items()}
    eq, cash = picked["equity"][1], picked["cash"][1]
    if eq is None or cash is None:
        return None
    debt = ((picked["debt_noncurrent"][1] or 0.0) + (picked["debt_current"][1] or 0.0)
            + (picked["short_term"][1] or 0.0) + (picked["lease_fin"][1] or 0.0))
    lease_op = picked["lease_op"][1]
    leases = lease_op if lease_op is not None else (
        (picked["lease_op_current"][1] or 0.0) + (picked["lease_op_noncurrent"][1] or 0.0))
    return {
        "period_end": period_end,
        "equity": eq,
        "invested_capital": eq + debt + leases - cash,
        "source": source,
    }


# ---------------------------------------------------------------------------
# §6.4 해자 방향
# ---------------------------------------------------------------------------
def _metric(metrics: list[dict[str, Any]], metric_id: str, index: int = -1):
    rows = [r for r in metrics if r["metric_id"] == metric_id]
    return rows[index] if rows else None


def moat_direction(
    metrics: list[dict[str, Any]],
    *,
    symbol: str,
    mda: dict[str, Any] | None = None,
    peer: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """연도별 해자 방향 라벨(확대/유지/축소). 정량 판정은 건드리지 않는다.

    규칙(사전 정의, 팀 규칙):
    1) 방향 신호를 모은다: ①영업마진 방향(XBRL) ②GP/A 방향(XBRL) ③기존점·거래건수
       방향(MD&A) ④경쟁사 대비 영업마진 방향(XBRL).
    2) 신호가 모두 +(또는 0과 +)면 '확대', 모두 0이면 '유지', 모두 −면 '축소'.
    3) +와 −가 섞이면 순방향으로 '유지~확대' / '유지~축소', 합이 0이면 '유지'.
    4) '축소'인데 ROIC가 계산되어 양수(투하자본수익이 남아 있음)면 한 단계 낮춰
       '유지~축소'로 적는다(methodology §6.4 HD 사례와 같은 처리).
    5) 마진이 53주·사업매각 등으로 왜곡된 연도는 마진 신호를 '확인 불가'로 둔다.
    """
    signals: list[dict[str, Any]] = []
    unresolved: list[str] = []
    margin = _metric(metrics, "operating_margin")
    period = _latest_mda_period(mda or {}, margin)
    mda_period = ((mda or {}).get("periods") or {}).get(period) or {}
    margin_usable = mda_period.get("margin_signal_usable", True)

    if margin and margin.get("change_detail"):
        delta_pp = margin["change_detail"]["delta_pp"]
        tol = config.TOLERANCE_OP_MARGIN_PP
        direction = POS if delta_pp > tol else NEG if delta_pp < -tol else FLAT
        if not margin_usable:
            direction = None
            signals.append({
                "input": "영업마진 방향",
                "evidence_kind": config.EVIDENCE_XBRL,
                "direction": None,
                "detail": (f"{margin['fiscal_period']['label']} 영업이익률 "
                           f"{margin['change_detail']['this_value'] * 100:.2f}% "
                           f"({delta_pp:+.2f}pp) — "
                           + (mda_period.get("margin_signal_note") or "회계기간·구성 왜곡으로 비교 불가")),
            })
            unresolved.append("영업마진 방향(회계기간·구성 왜곡)")
        else:
            signals.append({
                "input": "영업마진 방향",
                "evidence_kind": config.EVIDENCE_XBRL,
                "direction": direction,
                "detail": (f"{margin['fiscal_period']['label']} 영업이익률 "
                           f"{margin['change_detail']['this_value'] * 100:.2f}% "
                           f"({delta_pp:+.2f}pp, 허용오차 ±{tol}pp)"),
            })
    else:
        unresolved.append("영업마진 방향(결측)")

    gp_rows = [r for r in metrics if r["metric_id"] == "gp_to_assets"]
    gp_usable = [r for r in gp_rows if r["value"] is not None]
    if len(gp_usable) >= 2 and gp_usable[-1].get("change_detail"):
        delta_pp = gp_usable[-1]["change_detail"]["delta_pp"]
        direction = POS if delta_pp > 0 else NEG if delta_pp < 0 else FLAT
        signals.append({
            "input": "GP/A 방향",
            "evidence_kind": config.EVIDENCE_XBRL,
            "direction": direction,
            "detail": (f"GP/A {gp_usable[-2]['value'] * 100:.2f}% → "
                       f"{gp_usable[-1]['value'] * 100:.2f}% ({delta_pp:+.2f}pp)"),
        })
    else:
        unresolved.append("GP/A 방향(연도 2개 미만 또는 결측)")

    if mda:
        signals.append(_mda_signal(mda, period))

    if peer and margin_usable and peer.get("margin_usable", True):
        peer_margin = peer.get("margin_delta_pp")
        if peer_margin is not None and margin and margin.get("change_detail"):
            mine = margin["change_detail"]["delta_pp"]
            direction = POS if mine > peer_margin else NEG if mine < peer_margin else FLAT
            signals.append({
                "input": "경쟁사 대비 영업마진 방향",
                "evidence_kind": config.EVIDENCE_XBRL,
                "direction": direction,
                "detail": (f"{symbol} {mine:+.2f}pp vs {peer.get('symbol')} {peer_margin:+.2f}pp "
                           f"(같은 회계연도 비교)"),
            })

    roic = _metric(metrics, "roic")
    roic_value = roic["value"] if roic else None

    dirs = [s["direction"] for s in signals if s["direction"] in (POS, NEG, FLAT)]
    pos = sum(1 for d in dirs if d == POS)
    neg = sum(1 for d in dirs if d == NEG)
    flat = sum(1 for d in dirs if d == FLAT)

    if not dirs:
        direction = config.MOAT_HOLD
        rule_trace = "방향 신호가 하나도 없어 보류"
    elif neg == 0 and pos == 0:
        direction = config.MOAT_STABLE
        rule_trace = f"신호 {flat}개가 모두 동률 → 유지"
    elif neg == 0:
        direction = config.MOAT_WIDENING
        rule_trace = f"확대 신호 {pos}개, 축소 신호 0개 → 확대"
    elif pos == 0:
        direction = config.MOAT_NARROWING
        rule_trace = f"축소 신호 {neg}개, 확대 신호 0개 → 축소"
        if roic_value is not None and roic_value > 0:
            direction = f"{config.MOAT_STABLE}~{config.MOAT_NARROWING}"
            rule_trace += (f"; ROIC {roic_value * 100:.2f}%로 투하자본수익이 남아 있어 "
                           f"'{config.MOAT_STABLE}~{config.MOAT_NARROWING}'로 기록")
    else:
        net = pos - neg
        if net > 0:
            direction = f"{config.MOAT_STABLE}~{config.MOAT_WIDENING}"
        elif net < 0:
            direction = f"{config.MOAT_STABLE}~{config.MOAT_NARROWING}"
        else:
            direction = config.MOAT_STABLE
        rule_trace = f"확대 {pos}개 · 축소 {neg}개 · 동률 {flat}개 → {direction}"

    return {
        "direction": direction,
        "label_meaning": "해자 수준이 아니라 '지난 회계연도에 넓어졌는가'의 방향 라벨(팀 규칙)",
        "rule_version": f"{config.V2_SUPPLEMENT_VERSION} §6.4",
        "rule_trace": rule_trace,
        "signals": signals,
        "unresolved": unresolved,
        "roic": {
            "value": roic_value,
            "status": roic["metric_status"] if roic else None,
            "note": ("ROIC가 N/A면 해자 수준을 확인할 수 없다는 한계를 그대로 남긴다(§6.4 LOW 사례)."
                     if roic_value is None else
                     "ROIC는 수준 참고값이고 방향 판정 입력은 아니다(2개년 잔액만 추출)."),
        },
        "separated_from_quant_label": True,
    }


def _latest_mda_period(mda: dict[str, Any], margin: dict[str, Any] | None) -> str:
    fy = (margin or {}).get("fiscal_period", {}).get("label")
    periods = mda.get("periods") or {}
    if fy and fy in periods:
        return fy
    return sorted(periods)[-1] if periods else ""


# ---------------------------------------------------------------------------
# §6.7 반증 기준
# ---------------------------------------------------------------------------
def _op_income_growth(entry: dict[str, Any], years: list[dict[str, Any]]) -> dict[str, Any]:
    facts = entry.get("facts", {})
    latest, prior = years[0], years[1] if len(years) > 1 else None
    if prior is None:
        return {"value": None, "reason": "직전 회계연도 없음"}
    tag, row, _ = F.resolve_duration(facts, "operating_income",
                                     latest["period_start"], latest["period_end"])
    ptag, prow, _ = F.resolve_duration(facts, "operating_income",
                                       prior["period_start"], prior["period_end"])
    if row is None or prow is None:
        return {"value": None, "reason": "영업이익 결측"}
    cur, prev = F.fact_value(row), F.fact_value(prow)
    if prev <= 0:
        return {"value": None, "reason": "직전 영업이익이 0 이하라 증가율을 해석하지 않음"}
    return {"value": cur / prev - 1.0, "latest": cur, "prior": prev,
            "tags": [tag, ptag], "fiscal_periods": [latest["label"], prior["label"]]}


def _comparison_limit(mda: dict[str, Any] | None) -> dict[str, Any]:
    """comparable sales 정의 차이 — 방향 비교만 허용, F1은 판정 보류로 둔다."""
    definition = (mda or {}).get("comparable_sales_definition") or {}
    if not definition:
        return {"identical": None, "status": "정의 기록 없음",
                "allowed_use": "방향 비교만 허용(정의 기록이 없어 동일성 확인 불가)",
                "f1_status": "판정 보류",
                "note": "MD&A 관측 파일에 comparable sales 정의 기록이 없다."}
    return {
        "identical": definition.get("identical"),
        "status": definition.get("status"),
        "allowed_use": definition.get("allowed_use"),
        "f1_status": definition.get("f1_status") or TRIGGER_UNDECIDED,
        "hd": (definition.get("hd") or {}).get("key_terms"),
        "low": (definition.get("low") or {}).get("key_terms"),
        "note": definition.get("f1_note"),
    }


def falsification_triggers(
    metrics: list[dict[str, Any]],
    entry: dict[str, Any],
    years: list[dict[str, Any]],
    *,
    symbol: str,
    mda: dict[str, Any] | None = None,
    peer: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """§6.7 반증 3종을 이 회사·이 시점 자료로 채점한다.

    '관측됨'만 해자 해석 하향 사유다. 검증할 자료가 없으면 비워 두지 않고
    '판정 보류/적용 불가'로 사유를 적는다(빈 필드는 v2 리뷰 미확정 사유, §6.7 검증).
    """
    triggers: list[dict[str, Any]] = []
    margin = _metric(metrics, "operating_margin")
    period = _latest_mda_period(mda or {}, margin)
    row = ((mda or {}).get("periods") or {}).get(period) or {}

    # ---- ① 가격 인상 국면에서 경쟁사 대비 거래건수 감소가 더 큰가 -----------
    txn = row.get("transactions_pct")
    ticket = row.get("ticket_pct")
    peer_txn = (peer or {}).get("transactions_pct")
    observed = None
    note_bits = []
    if txn is None:
        status = TRIGGER_UNDECIDED
        note_bits.append("거래건수(MD&A) 관측값이 없어 판정하지 못함 — 원문 대조 필요")
    else:
        note_bits.append(f"거래건수 {txn:+.1f}% ({period}, MD&A 대조 기록 · 파이프라인 미검증)")
        if ticket is not None:
            note_bits.append(f"객단가 {ticket:+.1f}%")
        if ticket is None:
            status = TRIGGER_UNDECIDED
            note_bits.append("객단가 방향을 몰라 '가격 인상 국면'인지 확정하지 못함")
        elif ticket <= 0:
            status = TRIGGER_UNDECIDED
            note_bits.append("객단가가 상승한 국면이 아니라 트리거의 전제(가격 인상)가 성립하지 않음")
        elif peer_txn is None:
            status = TRIGGER_UNDECIDED
            note_bits.append("경쟁사 거래건수 관측값이 없어 상대 비교 불가")
        else:
            observed = txn < peer_txn
            status = TRIGGER_OBSERVED if observed else TRIGGER_NOT_OBSERVED
            note_bits.append(f"경쟁사({peer.get('symbol')}) 거래건수 {peer_txn:+.1f}%와 비교")
    # comparable sales 정의가 다르면 방향 비교만 허용하고 F1은 판정 보류로 둔다(v2.0.1 #70).
    limit = _comparison_limit(mda)
    if limit.get("identical") is False and status in (TRIGGER_OBSERVED, TRIGGER_NOT_OBSERVED):
        observed = None
        status = TRIGGER_UNDECIDED
        note_bits.append("양사 comparable sales 정의가 동일하지 않아 확정 판정을 보류한다 — "
                         "방향 비교만 허용")
    triggers.append({
        "trigger_id": "F1_price_hike_volume_loss_vs_peer",
        "statement": "가격 인상 국면에서 경쟁사 대비 거래건수(기존점) 감소가 더 크다",
        "evidence_kind": config.EVIDENCE_MDA,
        "status": status,
        "observed": observed,
        "detail": " · ".join(note_bits),
        "needs": "MD&A 원문의 기존점 매출·거래건수·객단가 정의 대조(양사 정의가 동일하지 않음)",
        "comparison_limit": _comparison_limit(mda),
    })

    # ---- ② ROIC < 자본비용 ---------------------------------------------------
    roic = _metric(metrics, "roic")
    roic_value = roic["value"] if roic else None
    triggers.append({
        "trigger_id": "F2_roic_below_cost_of_capital",
        "statement": "ROIC가 자본비용보다 낮다",
        "evidence_kind": config.EVIDENCE_XBRL,
        "status": TRIGGER_NOT_APPLICABLE,
        "observed": None,
        "detail": ("자본비용(할인율) 추정 방법·수치를 사전에 기록한 적이 없어 이 기준은 적용하지 않는다"
                   + (f". 참고 ROIC {roic_value * 100:.2f}%" if roic_value is not None else
                      ". ROIC 자체가 N/A(보류)")),
        "needs": "자본비용 추정 방법을 사전 등록한 뒤에만 적용(§6.7 조건)",
    })

    # ---- ③ 이익 성장 < 투하자본 성장 지속 -----------------------------------
    ic_end = invested_capital(entry, years[0]["period_end"])
    ic_begin = (invested_capital(entry, years[1]["period_end"])
                if len(years) > 1 else None)
    growth = _op_income_growth(entry, years)
    status = TRIGGER_UNDECIDED
    observed = None
    detail_bits = []
    if growth.get("value") is None:
        detail_bits.append(f"영업이익 증가율 계산 불가({growth.get('reason')})")
    else:
        detail_bits.append(
            f"영업이익 {growth['prior'] / 1e9:,.3f}B → {growth['latest'] / 1e9:,.3f}B "
            f"({growth['value'] * 100:+.2f}%)"
        )
    if ic_end is None or ic_begin is None:
        detail_bits.append("투하자본 기초·기말 잔액을 만들지 못함")
    elif ic_begin["invested_capital"] <= 0:
        detail_bits.append("기초 투하자본이 0 이하라 성장률을 해석하지 않음")
    elif growth.get("value") is not None:
        ic_growth = ic_end["invested_capital"] / ic_begin["invested_capital"] - 1.0
        observed = growth["value"] < ic_growth
        status = TRIGGER_OBSERVED if observed else TRIGGER_NOT_OBSERVED
        detail_bits.append(
            f"투하자본 {ic_begin['invested_capital'] / 1e9:,.3f}B → "
            f"{ic_end['invested_capital'] / 1e9:,.3f}B ({ic_growth * 100:+.2f}%)"
        )
        detail_bits.append("1개년 관측 — '지속'은 다음 회계연도 공시로만 판정")
    if ic_end is not None and ic_end["equity"] <= 0:
        detail_bits.append("자기자본 음수: ROIC는 보류지만 투하자본 증가율은 참고로만 계산")
    triggers.append({
        "trigger_id": "F3_earnings_growth_slower_than_capital",
        "statement": "이익 성장이 투하자본 성장보다 느린 상태가 지속된다",
        "evidence_kind": config.EVIDENCE_XBRL,
        "status": status,
        "observed": observed,
        "detail": " · ".join(detail_bits),
        "needs": "다음 회계연도 공시로 지속성 확인(1개년은 '지속' 판정이 아니다)",
    })
    return triggers


# ---------------------------------------------------------------------------
# v2 리뷰 확정/미확정 (뮤즈 검산 ③)
# ---------------------------------------------------------------------------
REQUIRED_TRIGGER_IDS = (
    "F1_price_hike_volume_loss_vs_peer",
    "F2_roic_below_cost_of_capital",
    "F3_earnings_growth_slower_than_capital",
)


def validate_v2_review(direction: dict[str, Any] | None,
                       triggers: list[dict[str, Any]] | None) -> dict[str, Any]:
    """해자 방향·반증 3종이 비어 있으면 v2 리뷰를 '확정'으로 표시하지 않는다.

    검사 항목: 방향 라벨 존재, 라벨이 보류가 아님, 반증 3종이 모두 ID·문장·상태를
    갖추었는지, 상태가 '판정 보류'만으로 채워지지 않았는지.
    """
    missing: list[str] = []
    warnings: list[str] = []

    if not direction:
        missing.append("moat_direction")
        label = None
    else:
        label = direction.get("direction")
        if not label:
            missing.append("moat_direction.direction")
        elif label == config.MOAT_HOLD:
            missing.append("moat_direction.direction(보류)")

    present = {t.get("trigger_id"): t for t in (triggers or [])}
    for trigger_id in REQUIRED_TRIGGER_IDS:
        item = present.get(trigger_id)
        if item is None:
            missing.append(f"falsification_triggers[{trigger_id}]")
            continue
        if not item.get("statement"):
            missing.append(f"falsification_triggers[{trigger_id}].statement")
        if not item.get("status"):
            missing.append(f"falsification_triggers[{trigger_id}].status")
    undecided = [t["trigger_id"] for t in (triggers or [])
                 if t.get("status") == TRIGGER_UNDECIDED]
    if undecided:
        warnings.append("판정 보류 트리거: " + ", ".join(undecided)
                        + " — 사유는 detail에 적혀 있고, 해자 하향 근거로 쓰지 않는다")

    status = STATUS_CONFIRMED if not missing else STATUS_UNCONFIRMED
    return {
        "status": status,
        "missing_fields": missing,
        "warnings": warnings,
        "rule": ("v2 리뷰는 해자 방향 라벨과 반증 3종이 모두 채워져야 '확정'이다. "
                 "비어 있으면 v1 정량 라벨은 그대로 두되 v2 리뷰는 미확정으로 표시한다."),
        "affects_quant_label": False,
    }
