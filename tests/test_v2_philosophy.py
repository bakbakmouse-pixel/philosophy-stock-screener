"""v2 철학 가설 규칙 검산 — 뮤즈 검산 6항목 + 보조 지표 동작.

뮤즈(#49·#51·#52) 요청 6항목을 각각 하나 이상의 테스트로 고정한다.

① GP/A는 보조 지표로만 들어가고 1차 게이트 판정을 바꾸지 않는다
② Owner Earnings가 [총 CapEx 기준 하한, D&A 기준 상한] 구간으로 표시되고 단일값으로 쓰이지 않는다
③ 해자 방향(moat_direction)·반증 3종(falsification_triggers)이 비면 v2 리뷰 판정이 확정되지 않는다
④ 음수 자본 기업의 ROIC가 N/A(보류)로 처리된다
⑤ 기존 B 판정(decisions.json)이 소급 변경되지 않는다
⑥ §6.12 버핏 책 검증은 사용자가 직접 확인할 예정(pending_user_verification)으로 표시된다

합성 입력은 factories에만 있고, 실증 값은 실 번들 테스트에서 따로 고정한다.
"""
from __future__ import annotations

import json
from pathlib import Path

import factories as fx
import pytest

from screen import case_cards, config, moat, replay

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "data" / "bundle" / "hd_low_bundle.json"
DECISIONS = ROOT / "out" / "decisions.json"
METHODOLOGY = ROOT / "research" / "methodology.md"
BOOK_CHECKLIST = ROOT / "data" / "v2" / "buffett_book_checklist.json"

GROSS_PROFIT = "GrossProfit"
COGS = "CostOfGoodsAndServicesSold"
D_AND_A = "DepreciationDepletionAndAmortization"
ASSETS = "Assets"


def v2_data(gross_profit=50e9, cogs=70e9, d_and_a=1e9, assets=200e9, **overrides) -> dict:
    """합성 v2 입력. 모든 숫자는 테스트용 가공값이다."""
    data = {k: dict(v) for k, v in fx.BASE.items()}
    years = list(fx.PERIODS)
    data[D_AND_A] = {y: d_and_a for y in years}
    data[ASSETS] = {y: assets for y in years}
    if gross_profit is not None:
        data[GROSS_PROFIT] = {y: gross_profit for y in years}
    if cogs is not None:
        data[COGS] = {y: cogs for y in years}
    for tag, per_year in overrides.items():
        data[tag] = per_year
    return data


def built(data: dict | None = None, **kwargs):
    data = v2_data() if data is None else data
    return replay.build(fx.bundle(fx.a_filing(data), fx.b_filing(data)), log=lambda *_: None, **kwargs)


def doc_of(result, label="B"):
    return next(d for d in result["documents"] if d["as_of_label"] == label)


def metric_of(doc, metric_id, index=-1):
    rows = [m for m in doc["metrics"] if m["metric_id"] == metric_id]
    return rows[index] if rows else None


# ---------------------------------------------------------------------------
# ① GP/A는 보조 — 1차 게이트 판정을 바꾸지 않는다
# ---------------------------------------------------------------------------
def test_01a_gp_to_assets_record_is_marked_supplementary():
    doc = doc_of(built())
    gp = metric_of(doc, "gp_to_assets")
    assert gp is not None
    assert gp["supplementary"]["gate"] == "보조 — 1차 게이트 아님"
    assert gp["supplementary"]["gate_changed_by_this_metric"] is False
    assert gp["supplementary"]["novy_marx_2013_variable"] is True
    assert gp["formula_version"] == config.FORMULA_VERSION_V2
    # 총이익 50e9 / 총자산 200e9
    assert gp["value"] == pytest.approx(0.25)


def test_01b_extreme_gp_to_assets_does_not_move_the_verdict():
    base = built()
    loss_making = v2_data(gross_profit=-50e9)          # GP/A = -25%
    extreme = built(loss_making)
    assert doc_of(base)["screen_status"] == doc_of(extreme)["screen_status"]
    assert replay._decision_fingerprint(base) == replay._decision_fingerprint(extreme)
    assert metric_of(doc_of(extreme), "gp_to_assets")["value"] == pytest.approx(-0.25)


def test_01c_gp_to_assets_is_absent_from_the_frozen_fingerprint():
    result = built()
    fingerprint = replay._decision_fingerprint(result)
    for key in ("SYN@A", "SYN@B"):
        assert all(not mid.startswith("gp_to_assets") for mid in fingerprint[key]["metrics"])
        assert all(not mid.startswith("owner_earnings") for mid in fingerprint[key]["metrics"])
    assert config.V1_GATE_METRIC_IDS == (
        "operating_margin", "free_cash_flow", "diluted_fcf_per_share",
        "cash_conversion_3y", "roic",
    )
    assert "gp_to_assets" not in config.V1_GATE_METRIC_IDS


def test_01d_gross_profit_falls_back_to_revenue_minus_cost_of_revenue():
    with_gp = built(v2_data(gross_profit=50e9, cogs=70e9))
    no_gp = built(v2_data(gross_profit=None, cogs=70e9))
    # 매출 130e9(FY4) - 매출원가 70e9 = 60e9 / 총자산 200e9
    assert metric_of(doc_of(no_gp), "gp_to_assets")["value"] == pytest.approx(60e9 / 200e9)
    assert metric_of(doc_of(no_gp), "gp_to_assets")["supplementary"]["gross_profit_path"] == \
        "revenue_minus_cost_of_revenue"
    assert metric_of(doc_of(with_gp), "gp_to_assets")["supplementary"]["gross_profit_path"] == "gross_profit"
    assert any("매출 − 매출원가" in r for r in metric_of(doc_of(no_gp), "gp_to_assets")["reasons"])


def test_01e_missing_gross_profit_and_cost_holds_with_a_reason():
    data = v2_data(gross_profit=None, cogs=None)
    gp = metric_of(doc_of(built(data)), "gp_to_assets")
    assert gp["value"] is None
    assert gp["metric_status"] == "보류"
    assert gp["reasons"]


def test_01f_missing_assets_holds_with_a_reason():
    data = v2_data(gross_profit=50e9)
    data.pop(ASSETS)
    gp = metric_of(doc_of(built(data)), "gp_to_assets")
    assert gp["value"] is None
    assert gp["metric_status"] == "보류"
    assert any("총자산" in r for r in gp["reasons"])


# ---------------------------------------------------------------------------
# ② Owner Earnings — 하한·상한 구간, 단일값 아님
# ---------------------------------------------------------------------------
def test_02a_owner_earnings_is_a_range_between_capex_and_dna():
    doc = doc_of(built())
    rec = metric_of(doc, "owner_earnings_range")
    block = rec["owner_earnings_range"]
    fcf = metric_of(doc, "free_cash_flow")
    # FY4: OCF 21e9 - CapEx 2e9 = 19e9 / 상한: OCF 21e9 - D&A 1e9 = 20e9
    assert block["conservative_lower"]["value"] == pytest.approx(19e9)
    assert block["approximation_upper"]["value"] == pytest.approx(20e9)
    assert block["range_low"] == pytest.approx(19e9)
    assert block["range_high"] == pytest.approx(20e9)
    assert block["width"] == pytest.approx(1e9)
    assert block["conservative_lower"]["value"] == pytest.approx(fcf["value"])
    assert block["point_estimate_used"] is False if "point_estimate_used" in block else True
    assert rec["supplementary"]["point_estimate_used"] is False
    assert block["not_a_single_value"]
    assert block["assumption_sensitive"] is False
    assert block["per_share"]["low"] == pytest.approx(19e9 / 100e6)


def test_02b_upper_endpoint_is_not_the_point_estimate():
    rec = metric_of(doc_of(built()), "owner_earnings_range")
    block = rec["owner_earnings_range"]
    assert rec["value"] == pytest.approx(block["conservative_lower"]["value"])
    assert block["approximation_upper"]["value"] != block["conservative_lower"]["value"]
    # 단일값으로 읽히지 않도록 두 끝값과 폭이 모두 남는다
    assert {"range_low", "range_high", "width", "width_ratio_of_lower"} <= set(block)


def test_02c_missing_dna_holds_the_range_with_a_reason():
    data = v2_data()
    data.pop(D_AND_A)
    rec = metric_of(doc_of(built(data)), "owner_earnings_range")
    assert rec["value"] is None
    assert rec["metric_status"] == "보류"
    assert any("감가상각비" in r for r in rec["reasons"])


def test_02d_ordering_inversion_is_flagged_not_hidden():
    # CapEx 2e9 < D&A 3e9 → 두 끝값이 교차한다
    rec = metric_of(doc_of(built(v2_data(d_and_a=3e9))), "owner_earnings_range")
    block = rec["owner_earnings_range"]
    assert block["ordering_inverted"] is True
    assert block["ordering_note"]
    assert block["range_low"] <= block["range_high"]


def test_02e_sign_flip_across_the_range_marks_assumption_sensitive():
    data = v2_data(d_and_a=1e9)
    data[fx.OCF]["FY4"] = 1.5e9          # 하한 1.5-2 = -0.5e9, 상한 1.5-1 = +0.5e9
    block = metric_of(doc_of(built(data)), "owner_earnings_range")["owner_earnings_range"]
    assert block["assumption_sensitive"] is True
    assert block["range_low"] < 0 < block["range_high"]


# ---------------------------------------------------------------------------
# ③ 해자 방향·반증 3종이 비면 v2 리뷰는 미확정
# ---------------------------------------------------------------------------
def test_03a_empty_v2_fields_leave_the_review_unconfirmed():
    review = moat.validate_v2_review(None, [])
    assert review["status"] == moat.STATUS_UNCONFIRMED
    assert "moat_direction" in review["missing_fields"]
    assert any("falsification_triggers" in m for m in review["missing_fields"])
    assert review["affects_quant_label"] is False


def test_03b_hold_label_counts_as_unconfirmed():
    direction = {"direction": config.MOAT_HOLD}
    triggers = [{"trigger_id": tid, "statement": "x", "status": moat.TRIGGER_UNDECIDED}
                for tid in moat.REQUIRED_TRIGGER_IDS]
    review = moat.validate_v2_review(direction, triggers)
    assert review["status"] == moat.STATUS_UNCONFIRMED


def test_03c_missing_one_trigger_is_unconfirmed():
    direction = {"direction": config.MOAT_NARROWING}
    triggers = [{"trigger_id": tid, "statement": "x", "status": moat.TRIGGER_NOT_APPLICABLE}
                for tid in moat.REQUIRED_TRIGGER_IDS[:-1]]
    review = moat.validate_v2_review(direction, triggers)
    assert review["status"] == moat.STATUS_UNCONFIRMED
    assert any(moat.REQUIRED_TRIGGER_IDS[-1] in m for m in review["missing_fields"])


def test_03d_complete_fields_confirm_the_review():
    direction = {"direction": "유지~축소"}
    triggers = [{"trigger_id": tid, "statement": "x", "status": moat.TRIGGER_NOT_APPLICABLE}
                for tid in moat.REQUIRED_TRIGGER_IDS]
    review = moat.validate_v2_review(direction, triggers)
    assert review["status"] == moat.STATUS_CONFIRMED
    assert review["missing_fields"] == []


def test_03e_replay_fills_all_three_triggers_and_labels_evidence_kind():
    doc = doc_of(built())
    v2 = doc["v2"]
    triggers = v2["falsification_triggers"]
    assert [t["trigger_id"] for t in triggers] == list(moat.REQUIRED_TRIGGER_IDS)
    assert all(t["status"] for t in triggers)
    assert v2["moat_direction"]["direction"]
    assert v2["review"]["status"] in (moat.STATUS_CONFIRMED, moat.STATUS_UNCONFIRMED)
    kinds = {s["evidence_kind"] for s in v2["moat_direction"]["signals"]}
    assert kinds <= {config.EVIDENCE_XBRL, config.EVIDENCE_MDA}
    for signal in v2["moat_direction"]["signals"]:
        if signal["evidence_kind"] == config.EVIDENCE_MDA:
            assert signal["verified_by_pipeline"] is False


def test_03f_case_card_exposes_v2_review_and_fields():
    result = built()
    card = case_cards.build_case_cards(result)["cards"][0]
    v2 = card["v2_supplementary"]
    assert v2["moat_direction"] and v2["falsification_triggers"]
    assert v2["gp_to_assets"] and v2["owner_earnings_range"]
    assert card["v2_review"]["status"] in (moat.STATUS_CONFIRMED, moat.STATUS_UNCONFIRMED)
    assert v2["affects_primary_gate"] is False


# ---------------------------------------------------------------------------
# ④ 음수 자본 기업의 ROIC = N/A(보류)
# ---------------------------------------------------------------------------
def test_04a_negative_equity_holds_roic_but_keeps_gp_to_assets():
    data = v2_data(gross_profit=50e9)
    data["StockholdersEquity"] = {y: -5e9 for y in fx.PERIODS}
    data["CashAndCashEquivalentsAtCarryingValue"] = {y: 1e9 for y in fx.PERIODS}
    doc = doc_of(built(data))
    roic = metric_of(doc, "roic")
    assert roic["value"] is None
    assert roic["metric_status"] == "보류"
    assert any("음수" in r for r in roic["reasons"])
    # §6.3: 자본구조 중립 지표인 GP/A는 그대로 계산된다
    assert metric_of(doc, "gp_to_assets")["value"] == pytest.approx(0.25)
    assert metric_of(doc, "owner_earnings_range")["metric_status"] == "완료"


def test_04b_negative_equity_does_not_confirm_a_moat_level():
    data = v2_data(gross_profit=50e9)
    data["StockholdersEquity"] = {y: -5e9 for y in fx.PERIODS}
    data["CashAndCashEquivalentsAtCarryingValue"] = {y: 1e9 for y in fx.PERIODS}
    doc = doc_of(built(data))
    roic_note = doc["v2"]["moat_direction"]["roic"]
    assert roic_note["value"] is None
    assert "N/A" in roic_note["note"] or "한계" in roic_note["note"]


# ---------------------------------------------------------------------------
# ⑤ B 판정(decisions.json) 소급 변경 없음
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not BUNDLE.exists(), reason="real-data bundle not present")
def test_05a_frozen_b_decisions_match_the_committed_fingerprint():
    result = replay.build(json.loads(BUNDLE.read_text(encoding="utf-8")), log=lambda *_: None)
    fresh = replay._decision_fingerprint(result)
    committed = json.loads(DECISIONS.read_text(encoding="utf-8"))
    assert fresh == committed


@pytest.mark.skipif(not BUNDLE.exists(), reason="real-data bundle not present")
def test_05b_v2_layer_does_not_move_ab_verdicts():
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
    with_v2 = replay.build(bundle, log=lambda *_: None, with_v2=True)
    without = replay.build(bundle, log=lambda *_: None, with_v2=False)
    assert replay._decision_fingerprint(with_v2) == replay._decision_fingerprint(without)
    assert [d["screen_status"] for d in with_v2["documents"]] == \
           [d["screen_status"] for d in without["documents"]]
    # v2 레코드는 with_v2와 무관하게 문서에 남되, 판정 지문에는 없다
    assert metric_of(doc_of(with_v2, "B"), "gp_to_assets") is not None


# ---------------------------------------------------------------------------
# ⑥ 버핏 책 검증 — 직접 확인 예정(pending_user_verification)
# ---------------------------------------------------------------------------
def test_06a_book_checklist_is_pending_user_verification():
    payload = json.loads(BOOK_CHECKLIST.read_text(encoding="utf-8"))
    assert payload["decision"]["status"] == "pending_user_verification"
    assert payload["decision"]["status_label"] == "직접 확인 예정"
    assert payload["summary"]["pending_user_verification"] == payload["summary"]["total"] == 7
    assert payload["summary"]["book_verified"] == 0
    for item in payload["items"]:
        assert item["status"] == "pending_user_verification"
        assert item["status_label"] == "직접 확인 예정"


def test_06b_case_cards_carry_the_book_status():
    result = built()
    cards = case_cards.build_case_cards(result)
    assert cards["buffett_book_checklist"]["status"] == "pending_user_verification"
    assert cards["cards"][0]["buffett_book_checklist"]["status_label"] == "직접 확인 예정"


def test_06c_methodology_section_6_12_is_not_overwritten():
    text = METHODOLOGY.read_text(encoding="utf-8")
    section = text.split("### 6.12")[-1]
    assert "미검증" in section
    assert "책 검증 생략" not in text


# ---------------------------------------------------------------------------
# 2분 리뷰 화면 구조(두 질문 · 근거 세 영역)
# ---------------------------------------------------------------------------
def test_card_has_two_questions_and_three_evidence_areas():
    card = case_cards.build_case_cards(built())["cards"][0]
    q1 = card["two_questions"]["q1_business"]
    q2 = card["two_questions"]["q2_price"]
    assert q1["question"] == "사업이 좋아졌나?"
    assert q2["question"] == "주가에 이미 반영됐나?"
    assert q1["why_this_verdict"] and q1["counter_view"]
    assert q2["margin_of_safety"]["number"] is None
    assert set(card["evidence_sections"]) == {"filing_basis", "counter_evidence", "next_quarter_checks"}
    assert card["evidence_sections"]["filing_basis"]
    assert card["evidence_sections"]["counter_evidence"]
    assert card["evidence_sections"]["next_quarter_checks"]
    # v2 반증 3종이 '다음 분기 확인'에 함께 실린다
    assert sum(1 for c in card["evidence_sections"]["next_quarter_checks"]
               if c["kind"].startswith("v2 반증")) == len(moat.REQUIRED_TRIGGER_IDS)


def test_card_build_is_deterministic():
    result = built()
    first = case_cards.build_case_cards(result)
    second = case_cards.build_case_cards(result)
    first.pop("generated_at")
    second.pop("generated_at")
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


# ---------------------------------------------------------------------------
# 실증: 실제 번들에서 v2 값이 방법론·뮤즈 메모와 일치하는지
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not BUNDLE.exists(), reason="real-data bundle not present")
def test_real_gp_to_assets_matches_the_methodology_numbers():
    result = replay.build(json.loads(BUNDLE.read_text(encoding="utf-8")), log=lambda *_: None)
    docs = {(d["symbol"], d["as_of_label"]): d for d in result["documents"]}
    hd = metric_of(docs[("HD", "B")], "gp_to_assets")["value"]
    low = metric_of(docs[("LOW", "B")], "gp_to_assets")["value"]
    # methodology §4·§6.3의 B 기준 값(HD 0.67, LOW 0.69)과 같은 구간
    assert hd == pytest.approx(50960000000 / 76530000000)
    assert low == pytest.approx(28844000000 / 41795000000)
    assert 0.66 < hd < 0.67 and 0.68 < low < 0.70


@pytest.mark.skipif(not BUNDLE.exists(), reason="real-data bundle not present")
def test_real_owner_earnings_range_for_both_companies():
    result = replay.build(json.loads(BUNDLE.read_text(encoding="utf-8")), log=lambda *_: None)
    docs = {(d["symbol"], d["as_of_label"]): d for d in result["documents"]}
    hd = metric_of(docs[("HD", "B")], "owner_earnings_range")["owner_earnings_range"]
    low = metric_of(docs[("LOW", "B")], "owner_earnings_range")["owner_earnings_range"]
    assert hd["conservative_lower"]["value"] == pytest.approx(21172000000 - 3226000000)
    assert hd["approximation_upper"]["value"] == pytest.approx(21172000000 - 3247000000)
    assert low["conservative_lower"]["value"] == pytest.approx(8140000000 - 1964000000)
    assert low["approximation_upper"]["value"] == pytest.approx(8140000000 - 1923000000)


@pytest.mark.skipif(not BUNDLE.exists(), reason="real-data bundle not present")
def test_real_v2_review_is_confirmed_with_moat_direction():
    result = replay.build(json.loads(BUNDLE.read_text(encoding="utf-8")), log=lambda *_: None)
    docs = {(d["symbol"], d["as_of_label"]): d for d in result["documents"]}
    hd = docs[("HD", "B")]["v2"]
    low = docs[("LOW", "B")]["v2"]
    # methodology §6.4 사례: HD는 '유지~축소'
    assert hd["moat_direction"]["direction"] == "유지~축소"
    assert low["moat_direction"]["direction"] == "축소"
    assert hd["review"]["status"] == moat.STATUS_CONFIRMED
    assert low["review"]["status"] == moat.STATUS_CONFIRMED
    # LOW의 마진 비교는 53주·캐나다 매각으로 제외된다
    assert any(s["input"] == "영업마진 방향" and s["direction"] is None
               for s in low["moat_direction"]["signals"])
