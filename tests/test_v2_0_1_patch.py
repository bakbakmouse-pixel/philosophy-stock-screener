"""v2.0.1 보완 패치 검산 (#70·#78·#83 합의).

세 갈래를 각각 고정한다.

A. comparable sales 정의 차이 — 방향 비교만 허용, F1 판정 보류 유지
B. 자비스 '기업 발굴 노트' 연동용 사례 카드 5건
   ① null 결측의 status·사유 통일  ② enum 허용값 고정
   ③ filing_basis source·value 추적성 ④ 중복 필드 정합성 assert
   ⑤ buffett_book_checklist.decision 오독 방지
C. 현금 기준 배당·자사주 주주환원율 (보조 지표) + B 판정 동결

합성 입력은 factories에만 있고, 실증 값은 실제 번들 테스트에서 고정한다.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import factories as fx
import pytest

from screen import case_cards, config, moat, replay

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "data" / "bundle" / "hd_low_bundle.json"
DECISIONS = ROOT / "out" / "decisions.json"
PRICES = ROOT / "data" / "prices" / "prices_used.json"
MDA = ROOT / "data" / "v2" / "mda_observations.json"
SCHEMA_DOC = ROOT / "docs" / "case_card_schema_v2.0.1.md"

needs_bundle = pytest.mark.skipif(not BUNDLE.exists(), reason="real-data bundle not present")


def synthetic_result(**kwargs):
    data = {k: dict(v) for k, v in fx.BASE.items()}
    return replay.build(fx.bundle(fx.a_filing(data), fx.b_filing(data)),
                        log=lambda *_: None, **kwargs)


def real_result(**kwargs):
    kwargs.setdefault("with_prices", True)
    kwargs.setdefault("price_book_path", PRICES)
    kwargs.setdefault("with_outcomes", True)
    return replay.build(json.loads(BUNDLE.read_text(encoding="utf-8")), log=lambda *_: None, **kwargs)


def card_of(result, symbol=None):
    cards = case_cards.build_case_cards(result)
    if symbol is None:
        return cards, cards["cards"][0]
    return cards, next(c for c in cards["cards"] if c["symbol"] == symbol)


def metric_of(doc, metric_id):
    rows = [m for m in doc["metrics"] if m["metric_id"] == metric_id]
    return rows[-1] if rows else None


# ---------------------------------------------------------------------------
# A. comparable sales 정의 차이
# ---------------------------------------------------------------------------
def test_a1_mda_file_declares_the_definition_difference():
    payload = json.loads(MDA.read_text(encoding="utf-8"))
    block = payload["comparable_sales_definition"]
    assert block["identical"] is False
    assert block["status"] == "정의 비동일"
    assert any("52주" in t for t in block["hd"]["key_terms"])
    assert any("이전(relocation)" in t for t in block["hd"]["key_terms"])
    assert any("폐점" in t for t in block["hd"]["key_terms"])
    assert any("13개월" in t for t in block["low"]["key_terms"])
    assert any("재편입" in t for t in block["low"]["key_terms"])
    assert any("폐쇄 발표 월" in t for t in block["low"]["key_terms"])
    assert "방향 비교만" in block["allowed_use"]
    assert block["f1_status"] == "F1 판정 보류 유지"
    assert block["differences"]


def test_a2_case_cards_carry_the_definition_note():
    cards, card = card_of(synthetic_result())
    block = cards["comparable_sales_definition"]
    assert block["identical"] is False
    assert card["v2_supplementary"]["comparable_sales_definition"] == block
    assert any("comparable sales" in lim for lim in card["limitations"])


def test_a3_f1_trigger_is_held_with_the_definition_limit():
    result = synthetic_result()
    triggers = {t["trigger_id"]: t for t in result["documents"][0]["v2"]["falsification_triggers"]}
    f1 = triggers["F1_price_hike_volume_loss_vs_peer"]
    assert f1["status"] == moat.TRIGGER_UNDECIDED
    assert f1["observed"] is None
    limit = f1["comparison_limit"]
    assert limit["identical"] is False
    assert "방향 비교만" in limit["allowed_use"]
    assert limit["f1_status"] == "F1 판정 보류 유지"


@needs_bundle
def test_a4_comparison_markdown_states_both_definitions_and_the_f1_hold():
    from screen import report
    md = report.render_markdown(real_result())
    assert "comparable sales 정의 차이" in md
    assert "52주" in md and "13개월" in md
    assert "방향 비교만 허용" in md
    assert "F1 판정 보류 유지" in md
    html = report.render_html(real_result())
    assert "comparable sales 정의 차이" in html


# ---------------------------------------------------------------------------
# B-① null 결측의 status·사유 통일
# ---------------------------------------------------------------------------
def test_b1_every_null_field_has_a_status_and_reason():
    cards, card = card_of(synthetic_result())
    registered = {item["path"]: item for item in card["null_fields"]}
    nulls = set(case_cards._iter_null_paths(card))
    assert nulls, "합성 카드에도 결측이 있어야 이 검사가 의미를 갖는다"
    assert nulls == set(registered)
    for item in card["null_fields"]:
        assert item["status"] in case_cards.NULL_STATUS_VALUES
        assert item["reason"]
        assert item["reason"] != case_cards._GENERIC_NULL_REASON
    assert card["null_policy"] == case_cards.NULL_POLICY
    assert cards["null_policy"] == case_cards.NULL_POLICY


@needs_bundle
def test_b2_real_cards_have_no_unexplained_null():
    _, card = card_of(real_result())
    statuses = {item["status"] for item in card["null_fields"]}
    assert statuses <= set(case_cards.NULL_STATUS_VALUES)
    # 실제 카드에서는 모든 결측에 개별 사유가 붙는다(예비 문구로 넘기지 않는다).
    assert all(item["reason"] != case_cards._GENERIC_NULL_REASON for item in card["null_fields"])


def test_b3_missing_key_and_null_are_treated_the_same():
    card = {
        "verdict": {"quant_status_a": "혼재", "quant_status_b": "혼재"},
        "two_questions": {"q1_business": {"quant_label": "혼재", "why_this_verdict": []},
                          "q2_price": {"close": None}},
    }
    paths = set(case_cards._iter_null_paths(card))
    assert "two_questions.q2_price.close" in paths          # null
    assert "two_questions.q2_price.price_date" not in paths  # 키 없음은 훑지 않는다
    entry = case_cards._null_entry("two_questions.q2_price.close")
    assert entry["status"] == case_cards.NULL_STATUS_PENDING


# ---------------------------------------------------------------------------
# B-② enum 허용값 고정
# ---------------------------------------------------------------------------
def test_b4_enums_are_fixed_and_published():
    assert config.QUANT_STATUS_VALUES == ("정량 검토 후보", "혼재", "관찰", "보류")
    assert case_cards.ENUMS["v2_review.status"] == ["확정", "미확정"]
    assert case_cards.ENUMS["buffett_book_checklist.status"] == [
        "pending_user_verification", "book_verified"]
    assert case_cards.ENUMS["two_questions.q1_business.quant_label"] == list(config.QUANT_STATUS_VALUES)
    payload, card = card_of(synthetic_result())
    assert payload["enums"] == case_cards.ENUMS
    assert case_cards.card_enum_violations(card) == []


def test_b5_enum_violation_stops_card_generation():
    card = {
        "verdict": {"quant_status_a": "혼재", "quant_status_b": "매수"},
        "two_questions": {"q1_business": {"quant_label": "매수"}, "q2_price": {}},
        "v2_review": {"status": "대충확정"},
        "buffett_book_checklist": {"status": "done"},
        "null_fields": [{"path": "x", "status": "몰라", "reason": "r"}],
        "observation_dates": {"B": {"screen_status": "매수"}},
        "evidence_sections": {"next_quarter_checks": [], "filing_basis": []},
        "next_quarter_checks": [],
    }
    violations = case_cards.card_enum_violations(card)
    assert any("verdict.quant_status_b" in v for v in violations)
    assert any("v2_review.status" in v for v in violations)
    assert any("buffett_book_checklist.status" in v for v in violations)
    assert any("null_fields" in v for v in violations)
    with pytest.raises(AssertionError):
        case_cards.validate_case_card(card)


def test_b6_schema_document_lists_every_enum_path():
    text = SCHEMA_DOC.read_text(encoding="utf-8")
    for path in case_cards.ENUMS:
        assert path.split("[")[0] in text, f"{path}가 스키마 문서에 없다"
    assert "case-cards-2.0.1" in text


# ---------------------------------------------------------------------------
# B-③ filing_basis 추적성
# ---------------------------------------------------------------------------
def test_b7_filing_basis_source_carries_form_period_and_accession():
    _, card = card_of(synthetic_result())
    for row in card["evidence_sections"]["filing_basis"]:
        filing = row["filing"]
        assert filing["form"] and filing["accession"] and filing["fiscal_period"]
        assert filing["accession"] in row["source"]
        assert filing["form"] in row["source"]
        assert filing["fiscal_period"] in row["source"]


def test_b8_every_filing_basis_value_carries_a_unit():
    _, card = card_of(synthetic_result())
    for row in card["evidence_sections"]["filing_basis"]:
        if row["value"] is None:
            continue
        assert row["unit"] in ("%", "$/주", "B$", "M$", "배")
        assert any(token in row["value"] for token in ("%", "주", "B$", "M$", "배")), row


@needs_bundle
def test_b9_c3_three_year_row_labels_the_whole_span():
    _, card = card_of(real_result())
    c3 = next(r for r in card["evidence_sections"]["filing_basis"] if r["item"].startswith("C3"))
    assert "~" in c3["filing"]["fiscal_period"]
    assert c3["filing"]["period_start"] < c3["filing"]["period_end"]
    assert c3["unit"] == "B$"


# ---------------------------------------------------------------------------
# B-④ 중복 필드 정합성 assert
# ---------------------------------------------------------------------------
def test_b10_consistency_assert_passes_on_generated_cards():
    _, card = card_of(synthetic_result())
    case_cards.assert_card_consistency(card)          # 예외가 없어야 한다


@pytest.mark.parametrize("mutate", [
    lambda c: c["two_questions"]["q1_business"].__setitem__("quant_label", "관찰"),
    lambda c: c["verdict"].__setitem__("quant_status_b", "관찰"),
    lambda c: c["evidence_sections"]["next_quarter_checks"].append({"check": "추가"}),
    lambda c: c["two_questions"]["q2_price"].__setitem__("close", 1.23),
    lambda c: c["evidence_sections"]["filing_basis"][0].__setitem__("passed", "아무거나"),
    lambda c: c["buffett_book_checklist"].__setitem__("decision", "책 검증 완료"),
])
def test_b11_consistency_assert_catches_mismatch(mutate):
    _, card = card_of(synthetic_result())
    broken = copy.deepcopy(card)
    mutate(broken)
    with pytest.raises(AssertionError):
        case_cards.assert_card_consistency(broken)


# ---------------------------------------------------------------------------
# B-⑤ 버핏 책 decision 오독 방지
# ---------------------------------------------------------------------------
def test_b12_pending_book_decision_is_not_a_conclusion():
    payload, card = card_of(synthetic_result())
    for book in (payload["buffett_book_checklist"], card["buffett_book_checklist"]):
        assert book["status"] == "pending_user_verification"
        assert book["decision"] == "미정"
        assert book["decision_status"] == "미정"
        assert book["decision_note"]
        # 원본 결정 블록은 보존한다(정보 손실 없음)
        assert book["decision_source"]["status"] == "pending_user_verification"


# ---------------------------------------------------------------------------
# C. 현금 기준 배당·자사주 주주환원율
# ---------------------------------------------------------------------------
@needs_bundle
def test_c1_real_cash_basis_shareholder_return_values():
    result = real_result()
    docs = {(d["symbol"], d["as_of_label"]): d for d in result["documents"]}
    hd = metric_of(docs[("HD", "B")], "shareholder_return")["shareholder_return"]
    low = metric_of(docs[("LOW", "B")], "shareholder_return")["shareholder_return"]

    assert hd["fiscal_period"] == "FY2023"
    assert hd["dividends_paid"]["value"] == pytest.approx(8383000000)
    assert hd["share_repurchase"]["value"] == pytest.approx(7951000000)
    assert hd["total_return"]["value"] == pytest.approx(16334000000)
    assert hd["fcf"]["value"] == pytest.approx(17946000000)
    assert round(hd["ratio_pct"], 1) == pytest.approx(91.0)

    assert low["fiscal_period"] == "FY2023"
    assert low["dividends_paid"]["value"] == pytest.approx(2531000000)
    assert low["share_repurchase"]["value"] == pytest.approx(6138000000)
    assert low["total_return"]["value"] == pytest.approx(8669000000)
    assert low["fcf"]["value"] == pytest.approx(6176000000)
    assert round(low["ratio_pct"], 1) == pytest.approx(140.4)


def test_c2_four_required_conditions_are_explicit():
    result = synthetic_result()
    rec = metric_of(result["documents"][0], "shareholder_return")
    block = rec["shareholder_return"]
    # ① 현금흐름표 기준
    assert block["basis"] == "현금흐름표 기준(Cash basis)"
    assert rec["supplementary"]["cash_basis"] is True
    # ② FCF 정의
    assert "영업활동현금흐름" in block["fcf_definition"]
    assert "abs(capex)" in block["fcf"]["formula"]
    # ③ 회계연도와 관측시점 기간 구분
    alignment = block["period_alignment"]
    assert alignment["same_period"] is False
    assert alignment["cash_flow_fiscal_period"] == block["fiscal_period"]
    assert alignment["observation_instant"]
    assert alignment["note"]
    # ④ 단일 연도 우열 단정 금지 + 원천 태그명
    assert "단정하지 않는다" in block["single_year_caution"]
    assert block["source_tags"]["dividends_paid"] == list(config.CONCEPTS["dividends_paid"])
    assert block["source_tags"]["share_repurchase"] == list(config.CONCEPTS["share_repurchase"])
    assert "현금흐름표" in block["source_tags"]["statement"]


def test_c3_market_cap_yield_is_held_with_a_reason():
    result = synthetic_result()
    block = metric_of(result["documents"][0], "shareholder_return")["shareholder_return"]
    held = block["shareholder_yield_on_market_cap"]
    assert held["value"] is None
    assert held["status"] == "보류"
    assert "주식수" in held["reason"]
    assert held["needs"]


def test_c4_fcf_denominator_matches_the_v1_fcf_record():
    result = synthetic_result()
    doc = result["documents"][0]
    sr = metric_of(doc, "shareholder_return")["shareholder_return"]
    fcf = metric_of(doc, "free_cash_flow")
    assert sr["fcf"]["value"] == pytest.approx(fcf["value"])
    assert sr["fcf"]["tags"]["operating_cash_flow"] in config.CONCEPTS["operating_cash_flow"]
    assert sr["fcf"]["tags"]["capex"] in config.CONCEPTS["capex"]


def test_c5_missing_dividend_tags_hold_the_metric_with_a_reason():
    data = {k: dict(v) for k, v in fx.BASE.items()}
    result = replay.build(fx.bundle(fx.a_filing(data), fx.b_filing(data)), log=lambda *_: None)
    rec = metric_of(result["documents"][0], "shareholder_return")
    assert rec["metric_status"] == "보류"
    assert rec["value"] is None
    assert any("배당" in r for r in rec["reasons"])
    assert rec["shareholder_return"]["shareholder_yield_on_market_cap"]["status"] == "보류"


@needs_bundle
def test_c6_three_year_series_is_exposed_for_the_single_year_caution():
    block = metric_of(real_result()["documents"][2], "shareholder_return")["shareholder_return"]
    assert [row["fiscal_period"] for row in block["series"]] == ["FY2021", "FY2022", "FY2023"]
    assert block["series"][-1]["ratio"] == pytest.approx(block["ratio"])


# ---------------------------------------------------------------------------
# B 판정 동결 — 이번 패치도 decisions.json을 건드리지 않는다
# ---------------------------------------------------------------------------
@needs_bundle
def test_c7_decision_fingerprint_is_unchanged_and_not_byte_moved(tmp_path):
    result = real_result()
    assert replay._decision_fingerprint(result) == json.loads(DECISIONS.read_text(encoding="utf-8"))
    assert "shareholder_return" not in config.V1_GATE_METRIC_IDS
    for key in ("HD@B", "LOW@B"):
        assert all(not mid.startswith("shareholder_return")
                   for mid in replay._decision_fingerprint(result)[key]["metrics"])

    replay.write_outputs(result, tmp_path)
    assert (tmp_path / "decisions.json").read_bytes() == DECISIONS.read_bytes()


@needs_bundle
def test_c8_real_verdicts_do_not_move_with_the_new_metric():
    with_sr = real_result()
    without = replay.build(json.loads(BUNDLE.read_text(encoding="utf-8")), log=lambda *_: None,
                           with_prices=False, with_v2=False)
    assert replay._decision_fingerprint(with_sr) == replay._decision_fingerprint(without)
    assert [(d["symbol"], d["screen_status"]) for d in with_sr["documents"]] == \
           [(d["symbol"], d["screen_status"]) for d in without["documents"]]


def test_c9_versions_are_bumped_for_the_patch():
    assert config.V2_SUPPLEMENT_VERSION == "v2-philosophy-supplement-1.1.0"
    assert config.FORMULA_VERSION_V2 == "metric-formulas-v2.0.1"
    assert case_cards.CASE_CARD_SCHEMA == "case-cards-2.0.1"
    assert "shareholder_return" in config.V2_METRIC_IDS
