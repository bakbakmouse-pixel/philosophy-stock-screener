"""뮤즈(독립 검토)의 정성 의견 — 정량 판정과 분리해 병기한다.

이 파일은 **의견 데이터**다. 어떤 계산에도 입력으로 들어가지 않고, 스크리닝
판정(`screen_status` / `quant_status`)을 덮어쓰지 않는다(지시서: "뮤즈의 정성
의견은 별도 필드에 연결하고 숫자 판정을 덮어쓰지 않는다").

출처: 셋톡 공동 작업방 #34 (2026-12-15) 뮤즈 메시지 — B 시점 정성 보정.
뮤즈가 제시한 수치 중 피클 파이프라인이 원공시 XBRL로 검증하지 않은 항목은
`unverified_by_pickle` 에 그대로 표시한다(지어내지 않고 미검증으로 남긴다).
"""
from __future__ import annotations

from typing import Any

REVIEW_SCHEMA_VERSION = "qualitative-review-1.0.0"
REVIEWER = "뮤즈 (독립 검토: 투자 논리·원문 대조·검산)"
REVIEW_SOURCE = "셋톡 공동 작업방 #34 (2026-12-15) — B 시점 정성 보정"

#: 정량 판정을 대체하지 않는 별도 검토 라벨. B(2024-04-30) 시점 기준.
REVIEWS: dict[str, dict[str, Any]] = {
    "HD": {
        "status": "관찰",
        "quant_status_b": "혼재",
        "headline": "HD 관찰 — 재고 축소로 늘어난 현금은 일회성, 기존점 매출은 감소",
        "basis": [
            "FY2023 잉여현금흐름 증가의 상당 부분이 재고 축소(운전자본 방출)에서 나와 "
            "이듬해에 반복되기 어렵다.",
            "기존점(comp) 매출 -3.2% — 현금 증가를 가격 결정력이나 수요 개선으로 읽을 수 없다.",
        ],
        "unverified_by_pickle": [
            "기존점 매출 -3.2%는 뮤즈가 제시한 값이며, 이 저장소의 XBRL 파이프라인은 "
            "기존점 매출을 수치화하지 않는다(원공시 본문 대조 항목).",
            "재고 감소액의 정확한 분해(재고 단가·수량)는 본문 MD&A 확인이 필요하다.",
        ],
        "effect_on_quant": "없음 — 정량 판정은 혼재로 유지한다(별도 필드 병기 원칙).",
        "combined_label": "혼재(정량) / 관찰(정성)",
    },
    "LOW": {
        "status": "보류",
        "quant_status_b": "혼재",
        "headline": "LOW 보류 — 총·주당 FCF 감소와 캐나다 매각·53주 왜곡을 보정해야 판단 가능",
        "basis": [
            "FY2023 총 FCF와 희석주당 FCF가 모두 감소해 '현금이 개선됐다'고 말할 수 없다.",
            "캐나다 사업 매각(캐나다 소매 사업 정리)으로 기간 간 비교 가능성이 떨어진다.",
            "FY2022가 53주(370일) 회계연도여서 FY2023(363일)과 기간 길이가 달라 "
            "마진·현금 변화에 왜곡이 섞인다.",
        ],
        "unverified_by_pickle": [
            "캐나다 매각의 손익·현금흐름 영향을 이 파이프라인은 분리하지 않는다"
            "(XBRL 연결 수치만 사용).",
        ],
        "effect_on_quant": "없음 — 정량 판정은 혼재로 유지한다(별도 필드 병기 원칙).",
        "combined_label": "혼재(정량) / 보류(정성)",
    },
}


def review_for(symbol: str, as_of_label: str) -> dict[str, Any] | None:
    """B 시점에만 뮤즈 정성 검토가 있다. A는 검토 대상이 아니다."""
    payload = REVIEWS.get(symbol)
    if payload is None:
        return None
    record = {
        "schema_version": REVIEW_SCHEMA_VERSION,
        "symbol": symbol,
        "as_of_label": as_of_label,
        "reviewer": REVIEWER,
        "source": REVIEW_SOURCE,
        "status": payload["status"],
        "headline": payload["headline"],
        "basis": list(payload["basis"]),
        "unverified_by_pickle": list(payload["unverified_by_pickle"]),
        "quant_status": payload["quant_status_b"],
        "overrides_quant": False,
        "effect_on_quant": payload["effect_on_quant"],
        "combined_label": payload["combined_label"],
        "note": (
            "정성 의견은 판단의 근거를 넓히기 위한 별도 필드다. 숫자 판정을 덮어쓰지 않으며 "
            "정량 라벨과 함께 읽어야 한다."
        ),
    }
    if as_of_label != "B":
        record["applicable"] = False
        record["note"] = (
            f"뮤즈 정성 검토는 B(2024-04-30) 시점에 수행됐다. {as_of_label} 시점에는 적용하지 않는다."
        )
        record["status"] = None
        record["basis"] = []
        record["combined_label"] = None
        record["quant_status"] = None
    return record


def combined_labels() -> dict[str, dict[str, str | None]]:
    return {
        sym: {"quant": v["quant_status_b"], "qualitative": v["status"],
              "combined": v["combined_label"]}
        for sym, v in REVIEWS.items()
    }
