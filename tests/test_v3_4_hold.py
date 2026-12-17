"""Regression inputs are synthetic unless a test says otherwise."""
import pytest
import v3_factories as F
from screener_v3 import data, math_engine as m, service


def test_hsy_quality_does_not_replace_total_when_valuation_disappears():
    gate = {"status": "PASS"}
    moat = {"total_score": 81.97, "coverage": 1.0}
    baseline = m.verdict(gate, moat, {
        "market_cap": 38e9, "dcf": {"status": "ok", "safety_margin": {"base": 0.0898}},
        "owner_earnings_spread": 0.0069047,
    })
    # 2단계 규약 변경: base 안전마진 8.98% < 20% 이므로 WATCH 가 아니라 HOLD(가정 민감도)다.
    assert baseline["label"] == "HOLD"
    assert baseline["hold_category"] == "assumption"
    assert "THIN_SAFETY_MARGIN" in baseline["reason_codes"]
    assert baseline["total_score"] == pytest.approx(67.55, abs=0.02)
    after = m.verdict(gate, moat, {"market_cap": None, "dcf": {"status": "unavailable"}})
    assert after["label"] == "HOLD"
    assert after["quality_score"] == 81.97
    assert after["total_score"] is None
    assert after["valuation_score"] is None


@pytest.mark.parametrize("margin,spread", [(None, 0.10), (0.45, None)])
def test_partial_valuation_is_not_reweighted(margin, spread):
    v = m.verdict({"status": "PASS"}, {"total_score": 90.0}, {
        "market_cap": 1e9, "dcf": {"status": "ok", "safety_margin": {"base": margin}},
        "owner_earnings_spread": spread,
    })
    assert (v["label"], v["total_score"], v["valuation_score"]) == ("HOLD", None, None)


def test_latest_core_gap_and_failed_evidence_are_hold():
    years = F.years(10)
    years[-1]["gross_profit"] = None
    v = m.analyze(F.company_bundle(years))["verdict"]
    assert "gpa" in v["missing_core_inputs"]
    assert v["label"] == "HOLD"
    v = m.verdict({"status": "PASS"}, {"total_score": 90.0}, {
        "market_cap": 1e9, "dcf": {"status": "ok", "safety_margin": {"base": 0.45}},
        "owner_earnings_spread": 0.10,
    }, evidence_mismatch=True)
    assert v["label"] == "HOLD"
    assert "EVIDENCE_MISMATCH" in v["reason_codes"]


@pytest.mark.parametrize("price_date,shares_date,filed,reason", [
    (None, "2010-01-27", "2010-02-03", "invalid_shares_date"),
    ("2026-12-15", None, None, "invalid_shares_date"),
    ("2026-12-15", "2026-12-16", None, "invalid_shares_date"),
    ("2026-12-15", "2026-12-14", "2026-12-16", "shares_filed_after_price"),
])
def test_unverifiable_or_future_share_dates_are_rejected(price_date, shares_date, filed, reason):
    shares = {"cover_outstanding": {"status": "ok", "value": 100, "period_end": shares_date,
                                    "filed": filed}}
    cap = data._market_cap_choice(shares, 10, price_date=price_date)
    assert cap["value"] is None
    assert cap["reason"] == reason


def test_debt_aggregate_is_not_added_to_current_and_ignores_old_short_term():
    # Same tag structure as the INTU filing, with independent fixture values.
    def fact(value, end, filed):
        return {"units": {"USD": [{"end": end, "val": value, "filed": filed, "form": "10-Q"}]}}
    gaap = {
        "LongTermDebt": fact(7_000_000_000, "2026-10-31", "2026-11-19"),
        "LongTermDebtCurrent": fact(600_000_000, "2026-10-31", "2026-11-19"),
        "ShortTermBorrowings": fact(200_000_000, "2016-01-31", "2016-02-19"),
    }
    bs = data.build_latest_balance_sheet(gaap)
    assert bs["total_debt"] == 7_000_000_000
    assert bs["debt_components_used"] == ["long_term_debt_noncurrent"]
    assert bs["fields"]["short_term_debt"]["snapshot_status"] == "stale"
    debt = m.build_evidence({}, {}, bs)["metrics"]["long_term_debt"]
    assert debt["verification_status"] == "verified"
    assert debt["checks"][0]["expected"] == bs["total_debt"]


def test_total_sort_places_hold_below_comparable_scores():
    rows = [{"ticker": "HSY", "label": "HOLD", "quality_score": 81.97, "total_score": None},
            {"ticker": "TEST", "label": "WATCH", "total_score": 67.55}]
    assert [r["ticker"] for r in service._sort_rows(rows, "score")] == ["TEST", "HSY"]


def test_same_filing_current_debt_total_is_kept_when_separate_from_long_term():
    def fact(value, tag_date, accession):
        return {"units": {"USD": [{"end": tag_date, "val": value, "filed": "2026-09-22",
                                   "form": "10-Q", "accn": accession}]}}
    gaap = {
        "LongTermDebt": fact(4_000_000_000, "2026-08-28", "0000000000-26-000001"),
        "DebtCurrent": fact(1_500_000_000, "2026-08-28", "0000000000-26-000001"),
        "LongTermDebtCurrent": fact(800_000_000, "2026-02-27", "0000000000-26-000002"),
        "ShortTermBorrowings": fact(500_000_000, "2026-08-28", "0000000000-26-000001"),
    }
    bs = data.build_latest_balance_sheet(gaap)
    assert bs["total_debt"] == 5_500_000_000
    assert bs["debt_components_used"] == ["long_term_debt_noncurrent", "long_term_debt_current"]
    debt = m.build_evidence({}, {}, bs)["metrics"]["long_term_debt"]
    assert debt["checks"][0]["expected"] == 5_500_000_000
    assert debt["verification_status"] == "verified"
