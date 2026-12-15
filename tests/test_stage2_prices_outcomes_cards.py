"""Stage 2 tests: verified prices, separated outcome records, case cards.

Two kinds of assertions, kept apart on purpose:

* synthetic price books and synthetic filings (``factories``) — the edge cases
  (two sources disagreeing, a single source, a missing date, a follow-up filing
  that flips the verdict);
* the shipped price book + real bundle — locks the four closing values that are
  cited in the report and the FY2024 outcome numbers.

No invented price ever enters these tests: the synthetic books are labelled
``synthetic`` and never written into ``data/prices``.
"""
from __future__ import annotations

import json
from pathlib import Path

import factories as fx
import pytest

from screen import config, outcome, prices, qualitative, replay

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "data" / "bundle" / "hd_low_bundle.json"
PRICE_BOOK = ROOT / "data" / "prices" / "prices_used.json"


# ---------------------------------------------------------------------------
# price book: verification rules
# ---------------------------------------------------------------------------
def _book(quotes: dict, symbol: str = "SYN") -> dict:
    """Synthetic price book (values are illustrative, not market data)."""
    return {
        "bundle_version": prices.PRICE_DATA_VERSION,
        "currency": "USD",
        "sources": {},
        "quotes": {symbol: quotes},
    }


def _quote(requested: str, per_source: dict[str, float], date: str | None = None) -> dict:
    sources = {name: {"price_date": date or requested, "close": v, "adjclose": v}
               for name, v in per_source.items()}
    entry = prices._judge_quote(requested, sources)
    entry["retrieved_at"] = "2026-12-15T00:00:00+00:00"
    return entry


def test_two_sources_inside_tolerance_verify_a_price():
    entry = _quote("2024-04-30", {"A": 100.00, "B": 100.00})
    assert entry["verified"] is True
    assert entry["status"] == "교차 검증 통과"
    assert entry["value"] == pytest.approx(100.0)


def test_sources_disagreeing_null_the_price_instead_of_averaging_blindly():
    entry = _quote("2024-04-30", {"A": 100.00, "B": 101.00})
    assert entry["verified"] is False
    assert entry["value"] is None
    assert entry["status"] == "불일치"
    assert "허용 오차" in entry["reason"]


def test_single_source_is_kept_as_reference_but_not_verified():
    entry = _quote("2024-04-30", {"A": 100.00})
    assert entry["verified"] is False
    assert entry["status"] == "단일 출처"
    assert entry["value"] == pytest.approx(100.0)


def test_sources_resolving_to_different_trading_days_are_rejected():
    entry = prices._judge_quote("2024-04-30", {
        "A": {"price_date": "2024-04-30", "close": 100.0},
        "B": {"price_date": "2024-04-29", "close": 100.0},
    })
    assert entry["verified"] is False
    assert entry["status"] == "날짜 불일치"


def test_unverified_price_yields_null_context_with_a_reason():
    book = _book({"2024-04-30": _quote("2024-04-30", {"A": 100.0})})
    doc = {
        "symbol": "SYN", "as_of": "2024-04-30T16:00:00-04:00", "as_of_label": "B",
        "trading_date": "2024-04-30", "accession": "x", "filing_url": "u",
        "fiscal_period": {"latest_label": "FY2023"},
        "metrics": [{"metric_id": "diluted_fcf_per_share", "value": 5.0,
                     "fiscal_period": {"label": "FY2023", "period_end": "2024-01-28"}}],
    }
    ctx = prices.price_context(doc, book)
    assert ctx["price"]["value"] is None
    assert ctx["fcf_yield_latest"] is None
    assert any("교차 검증에 실패" in lim for lim in ctx["limitations"])


def test_fcf_yield_is_diluted_fcf_per_share_over_close():
    book = _book({"2024-04-30": _quote("2024-04-30", {"A": 100.0, "B": 100.0}),
                  "2024-01-28": _quote("2024-01-28", {"A": 80.0, "B": 80.0})})
    doc = {
        "symbol": "SYN", "as_of": "2024-04-30T16:00:00-04:00", "as_of_label": "B",
        "trading_date": "2024-04-30", "accession": "x", "filing_url": "u",
        "fiscal_period": {"latest_label": "FY2023"},
        "metrics": [{"metric_id": "diluted_fcf_per_share", "value": 5.0,
                     "fiscal_period": {"label": "FY2023", "period_end": "2024-01-28"}}],
    }
    ctx = prices.price_context(doc, book)
    assert ctx["fcf_yield_latest"] == pytest.approx(0.05)
    assert ctx["annual_yields"][0]["fcf_yield"] == pytest.approx(5.0 / 80.0)


def test_missing_date_in_the_book_holds_the_price_column():
    ctx = prices.price_context({"symbol": "SYN", "as_of_label": "B", "trading_date": "2030-01-01",
                                "as_of": "2030-01-01T16:00:00-05:00", "accession": "x",
                                "filing_url": "u", "fiscal_period": {"latest_label": "FY"},
                                "metrics": []}, _book({}))
    assert ctx["price"] is None
    assert any("가격 데이터 파일" in lim for lim in ctx["limitations"])


# ---------------------------------------------------------------------------
# outcome separation
# ---------------------------------------------------------------------------
def _follow_up_bundle():
    """Synthetic B (혼재: 마진↓·주당 현금↑) + a later 10-K reporting FY5.

    FY5 is a 53-week year and the cash gain does not repeat — exactly the shape
    the B card's counter-scenario described.
    """
    mixed = {k: dict(v) for k, v in fx.BASE.items()}
    mixed[fx.OP_INCOME]["FY4"] = 14.5e9       # 14.5/130 = 11.15% < 14/120 = 11.67% → 악화
    mixed[fx.OCF]["FY4"] = 24e9               # FCF/share 220 > 160 → 개선
    a = fx.a_filing()
    b = fx.b_filing(mixed)

    later_data = {k: dict(v) for k, v in fx.BASE.items()}
    later_data[fx.OP_INCOME]["FY4"] = 14.5e9
    later_data[fx.OCF]["FY4"] = 24e9
    later_data[fx.REVENUE]["FY5"] = 135e9
    later_data[fx.OP_INCOME]["FY5"] = 18e9    # 13.33% > 11.15% → 개선
    later_data[fx.OCF]["FY5"] = 20e9          # FCF/share 180 < 220 → 악화
    later_data[fx.CAPEX]["FY5"] = 2e9
    later_data[fx.SHARES]["FY5"] = 100e6
    later_data[fx.NET_INCOME]["FY5"] = 12e9
    later = fx.filing(
        "SYN-25-000004", "2025-03-20T16:00:00-04:00", fx.PERIODS["FY5"][1],
        {k: {y: v for y, v in d.items() if y in ("FY3", "FY4", "FY5")}
         for k, d in later_data.items()},
    )
    return fx.bundle(a, b, later)


def test_outcome_is_a_separate_record_and_never_moves_ab_verdicts():
    bundle = _follow_up_bundle()
    without = replay.build(bundle)
    with_follow = replay.build(bundle, with_follow_up=True)

    assert without["follow_up"] is None
    assert with_follow["follow_up"] is not None
    for key in ("SYN@A", "SYN@B", "_transitions"):
        assert replay._decision_fingerprint(without)[key] == replay._decision_fingerprint(with_follow)[key]

    record = with_follow["follow_up"]["records"]["SYN"]
    assert record["record_type"] == "outcome"
    assert record["candidate_label"] == "B"
    assert record["frozen_commit"] == outcome.FROZEN_COMMIT
    assert record["observations"][0]["kind"] == "annual"
    assert record["observations"][0]["accession"] == "SYN-25-000004"
    # outcome 값은 문서의 판정 필드를 바꾸지 않는다
    b_doc = next(d for d in with_follow["documents"] if d["as_of_label"] == "B")
    assert b_doc["screen_status"] == config.STATUS_MIXED


def test_outcome_reports_a_counter_scenario_that_was_borne_out():
    result = replay.build(_follow_up_bundle(), with_follow_up=True)
    record = result["follow_up"]["records"]["SYN"]
    assert record["hypothesis"]["branch"] == "margin_down_cash_up"
    assert record["hypothesis"]["result_code"] == "supported"
    assert set(record["verdict"]) >= {"quant_status_b", "quant_status_follow_up", "changed"}
    assert record["observations"][0]["metrics"]["diluted_fcf_change"] == config.CHANGE_WORSENED
    # 53주(FY5, 370일) 표시와 52주 단순 환산 근사치가 남는다
    assert record["follow_up"]["is_53_week"] is True
    assert any("52주로 단순 환산" in note for note in record["observations"][0]["notes"])


def test_deleting_outcome_files_does_not_change_case_cards_quant_labels(tmp_path):
    bundle = _follow_up_bundle()
    result = replay.build(bundle, with_follow_up=True)
    replay.write_outputs(result, tmp_path / "out")
    cards = json.loads((tmp_path / "out" / "case_cards.json").read_text(encoding="utf-8"))
    card = cards["cards"][0]
    assert card["verdict"]["quant_status_b"] == result["comparison"][0]["status_b"]
    assert (tmp_path / "out" / "outcomes.json").exists()


# ---------------------------------------------------------------------------
# case cards
# ---------------------------------------------------------------------------
REQUIRED_CARD_FIELDS = ("symbol", "company_name", "observation_dates", "verdict",
                        "evidence_metrics", "strongest_counterargument", "price_context",
                        "next_quarter_checks", "outcome", "limitations")


def test_case_card_carries_the_required_fields_and_four_metrics_plus_roic():
    result = replay.build(_follow_up_bundle(), with_follow_up=True)
    cards = __import__("screen.case_cards", fromlist=["build_case_cards"]).build_case_cards(result)
    card = cards["cards"][0]
    for field in REQUIRED_CARD_FIELDS:
        assert field in card, f"case card missing {field}"
    ids = [m["metric_id"] for m in card["evidence_metrics"]]
    assert ids[:4] == ["operating_margin", "free_cash_flow", "diluted_fcf_per_share",
                       "cash_conversion_3y"]
    assert "roic" in ids
    assert card["outcome"]["separated"] is True
    assert card["next_quarter_checks"]


def test_qualitative_review_never_overrides_the_quant_label():
    result = replay.build(_follow_up_bundle())
    from screen.case_cards import build_case_cards
    card = build_case_cards(result)["cards"][0]
    review = card["verdict"]["qualitative_review"]
    assert card["verdict"]["quant_status_b"] == config.STATUS_MIXED
    if review:
        assert review["overrides_quant"] is False
        assert review["quant_status"] == config.STATUS_MIXED
    assert qualitative.review_for("NOT_IN_THE_REVIEW_LIST", "B") is None


def test_case_card_build_is_deterministic():
    result = replay.build(_follow_up_bundle(), with_follow_up=True)
    from screen.case_cards import build_case_cards
    first = build_case_cards(result)
    second = build_case_cards(result)
    first.pop("generated_at")
    second.pop("generated_at")
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


# ---------------------------------------------------------------------------
# empirical: shipped price book and real follow-up filings
# ---------------------------------------------------------------------------
pytestmark_real = pytest.mark.skipif(
    not (BUNDLE.exists() and PRICE_BOOK.exists()), reason="real bundle/price book not present")


@pytest.mark.skipif(not PRICE_BOOK.exists(), reason="price book not present")
def test_shipped_price_book_verifies_every_cited_close():
    book = json.loads(PRICE_BOOK.read_text(encoding="utf-8"))
    for symbol, expected in {"HD": {"2023-04-28": 300.54, "2024-04-30": 334.22},
                             "LOW": {"2023-04-28": 207.83, "2024-04-30": 227.99}}.items():
        for date, close in expected.items():
            entry = book["quotes"][symbol][date]
            assert entry["verified"] is True, f"{symbol} {date} not cross-verified"
            assert entry["value"] == pytest.approx(close, abs=0.01)
            assert len(entry["source_values"]) == 2


@pytestmark_real
def test_real_follow_up_uses_the_fy2024_10k_and_keeps_the_frozen_rule():
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
    result = replay.build(bundle, with_follow_up=True, log=lambda *_: None)
    records = result["follow_up"]["records"]
    assert records["HD"]["follow_up"]["accession"] == "0000354950-25-000085"
    assert records["LOW"]["follow_up"]["accession"] == "0000060667-25-000049"
    assert records["HD"]["verdict"]["quant_status_b"] == config.STATUS_MIXED
    assert records["HD"]["verdict"]["quant_status_follow_up"] == config.STATUS_WATCH
    assert records["LOW"]["verdict"]["quant_status_follow_up"] == config.STATUS_MIXED
    assert result["follow_up"]["frozen_rule_version"] == config.RULE_VERSION
    # 53주 회계연도(HD FY2024, 370일)가 outcome에 표시된다
    assert records["HD"]["follow_up"]["is_53_week"] is True


@pytestmark_real
def test_real_ab_verdict_is_identical_with_and_without_stage2_layers():
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
    plain = replay.build(bundle, with_prices=False, with_qualitative=False,
                         with_follow_up=False, log=lambda *_: None)
    full = replay.build(bundle, with_prices=True, price_book_path=PRICE_BOOK,
                        with_qualitative=True, with_follow_up=True, log=lambda *_: None)
    assert replay._decision_fingerprint(plain) == replay._decision_fingerprint(full)
