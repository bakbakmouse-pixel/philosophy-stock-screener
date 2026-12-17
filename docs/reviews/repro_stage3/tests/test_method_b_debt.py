#!/usr/bin/env python3
"""방식 B 차입금 처리 회귀 테스트 — '태그 못 찾으면 0' 경로가 다시 생기지 않게 고정한다.

기대값의 출처는 **10-K 연결 재무상태표(SEC R-file)의 차입금 줄 합**이다
(`results/debt_audit_25.json`, `DEBT_AUDIT_25.md`). 즉 해석기 출력이 아니라 원공시를 기준으로 고정했다.

실행:
    python3 -m pytest docs/reviews/repro_stage3/tests -q
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
RESULT = HERE.parent / "results" / "method_b.json"
FIXTURE = HERE / "fixtures" / "debt_cases_6.json"

spec = importlib.util.spec_from_file_location("run_method_b", TOOLS / "run_method_b.py")
mb = importlib.util.module_from_spec(spec)
sys.modules["run_method_b"] = mb
spec.loader.exec_module(mb)


def _inst(pairs: dict[str, float]) -> dict:
    return {name: {"val": val, "name": name, "accn": "TEST", "filed": "2026-01-01"} for name, val in pairs.items()}


def _cases():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for ticker, body in data["cases"].items():
        for date, case in body["by_date"].items():
            yield ticker, date, case


CASES = list(_cases())


# ---------------------------------------------------------------------------
# 1) 6종목 × 4시점 — 원공시(10-K 대차대조표) 차입금과 일치
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("ticker,date,case", CASES, ids=[f"{t}-{d}" for t, d, _ in CASES])
def test_six_tickers_match_filing(ticker, date, case):
    out = mb.resolve_debt(_inst(case["instants"]))
    assert out["debt"] is not None, f"{ticker} {date} 차입금 결측: {out['reason']}"
    assert out["status"] in ("확인", "무차입")
    assert abs(out["debt"] - case["expected_debt"]) <= 1, (
        f"{ticker} {date} 차입금 {out['debt']:,.0f} ≠ 원공시 {case['expected_debt']:,.0f}")
    assert out["used"], f"{ticker} {date} 근거 태그 없음"


def test_regression_cases_were_wrong_before():
    """수정 전(0·부분 합산) 값이 남아 있지 않은지 — 6종목 집중 회귀."""
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    wrong_before = {
        "DAR": [0, 0, 0, 0],
        "KO": ["!=파일링", "!=파일링", 0, 0],
        "MDLZ": [0, 0, 0, 0],
        "KHC": [0, 0, 0, 0],
        "GIS": [0, 0, None, None],
        "PPC": [0, None, None, 0],
    }
    for ticker, old_values in wrong_before.items():
        by_date = data["cases"][ticker]["by_date"]
        for (date, case), old in zip(by_date.items(), old_values):
            if old is None or old == "!=파일링":
                continue
            assert case["old_debt"] == old, f"{ticker} {date} 수정 전 값 기록이 다르다"
            assert case["expected_debt"] > old, f"{ticker} {date} 수정 후가 더 크지 않다"


# ---------------------------------------------------------------------------
# 2) 합계 태그 ↔ 구성항목 이중계상 금지
# ---------------------------------------------------------------------------
def test_total_absorbs_components_loans_and_notes_payable():
    """KO 2023 형 — 'Loans and notes payable'(4,557) = CP(4,209) + 기타 단기차입(348)."""
    out = mb.resolve_debt(_inst({
        "us-gaap_LongTermDebtNoncurrent": 35_547_000_000,
        "us-gaap_LongTermDebtCurrent": 1_960_000_000,
        "us-gaap_NotesAndLoansPayable": 4_557_000_000,
        "us-gaap_CommercialPaper": 4_209_000_000,
        "us-gaap_OtherShortTermBorrowings": 348_000_000,
    }))
    assert out["debt"] == 42_064_000_000
    assert set(out["used"]) == {"us-gaap_NotesAndLoansPayable", "us-gaap_LongTermDebtCurrent",
                               "us-gaap_LongTermDebtNoncurrent"}


def test_debt_current_total_absorbs_current_maturities():
    """PEP 형 — 'Short-term debt obligations'(3,414) 안에 유동분이 이미 포함."""
    out = mb.resolve_debt(_inst({
        "us-gaap_LongTermDebtNoncurrent": 35_657_000_000,
        "us-gaap_DebtCurrent": 3_414_000_000,
        "us-gaap_ShortTermBorrowings": 3_414_000_000,
    }))
    assert out["debt"] == 39_071_000_000
    assert set(out["used"]) == {"us-gaap_DebtCurrent", "us-gaap_LongTermDebtNoncurrent"}


def test_combined_tag_equal_to_components_is_not_double_counted():
    """CPB 형 — 합계 태그와 구성항목이 같으면 값이 같아야 한다(두 번 더하지 않음)."""
    out = mb.resolve_debt(_inst({
        "us-gaap_DebtLongtermAndShorttermCombinedAmount": 4_689_000_000,
        "us-gaap_DebtCurrent": 191_000_000,
        "us-gaap_LongTermDebtAndCapitalLeaseObligations": 4_498_000_000,
    }))
    assert out["debt"] == 4_689_000_000


def test_including_current_maturities_total_minus_current_portion():
    """'...IncludingCurrentMaturities' 총액 + 유동분 태그 — 유동분을 두 번 세지 않는다."""
    out = mb.resolve_debt(_inst({
        "us-gaap_LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities": 43_023_000_000,
        "us-gaap_LongTermDebtCurrent": 648_000_000,
        "us-gaap_NotesAndLoansPayable": 1_499_000_000,
    }))
    # 유동분 648 은 유동부채로 계산되고, 총액에서 차감되어 장기 42,375 + 유동 648 + 단기 1,499
    assert out["debt"] == 44_522_000_000


# ---------------------------------------------------------------------------
# 3) 0 으로 채우지 않는다 — 무차입 / 결측 구분
# ---------------------------------------------------------------------------
def test_no_debt_tags_is_zero_only_when_nothing_reported():
    out = mb.resolve_debt(_inst({}))
    assert out["debt"] == 0
    assert out["status"] == "무차입"


def test_zero_reported_line_is_zero():
    out = mb.resolve_debt(_inst({"us-gaap_LongTermDebtNoncurrent": 0}))
    assert out["debt"] == 0
    assert out["status"] == "확인"


def test_debt_current_smaller_than_components_is_missing():
    """유동부채 총액이 구성합보다 작으면 '구성항목이 총액에 안 들어감' → 확정 불가."""
    out = mb.resolve_debt(_inst({
        "us-gaap_LongTermDebtNoncurrent": 5_000_000_000,
        "us-gaap_DebtCurrent": 100_000_000,
        "us-gaap_ShortTermBorrowings": 400_000_000,
        "us-gaap_LongTermDebtCurrent": 300_000_000,
    }))
    assert out["debt"] is None
    assert out["status"] == "결측"


def test_combined_tag_contradicting_components_is_missing():
    out = mb.resolve_debt(_inst({
        "us-gaap_DebtLongtermAndShorttermCombinedAmount": 9_000_000_000,
        "us-gaap_DebtCurrent": 1_000_000_000,
        "us-gaap_LongTermDebtNoncurrent": 5_000_000_000,
    }))
    assert out["debt"] is None
    assert out["status"] == "결측"
    assert "합계 태그" in out["reason"]


def test_long_term_debt_alone_with_ambiguous_current_is_missing():
    """`LongTermDebt` 만 있고 유동분 포함 여부를 확정할 수 없으면 0 도 추정도 하지 않는다."""
    out = mb.resolve_debt(_inst({
        "us-gaap_LongTermDebt": 6_000_000_000,
        "us-gaap_LongTermDebtCurrent": 500_000_000,
        "us-gaap_DebtCurrent": 900_000_000,
    }))
    assert out["debt"] is None
    assert out["status"] == "결측"


def test_long_term_debt_alone_without_current_tags_is_used():
    """SJM 2023 형 — 장기차입금 한 줄뿐(유동분 태그 없음)."""
    out = mb.resolve_debt(_inst({
        "us-gaap_ShortTermBorrowings": 0,
        "us-gaap_LongTermDebt": 4_314_200_000,
    }))
    assert out["debt"] == 4_314_200_000
    assert out["status"] == "확인"


def test_non_debt_tags_are_ignored():
    """차입과 무관한 태그(자산·공정가치·만기표 등)는 차입금으로 세지 않는다."""
    out = mb.resolve_debt(_inst({
        "us-gaap_LongTermDebtFairValue": 9_000_000_000,
        "us-gaap_DebtInstrumentFairValue": 9_000_000_000,
        "us-gaap_LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo": 1_000_000_000,
        "us-gaap_FinanceLeaseLiabilityNoncurrent": 500_000_000,
        "us-gaap_LongTermInvestments": 2_000_000_000,
    }))
    assert out["debt"] == 0
    assert out["status"] == "무차입"


# ---------------------------------------------------------------------------
# 4) 저장된 결과 파일과의 정합 — 결과 파일이 코드와 함께 움직였는지
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not RESULT.exists(), reason="results/method_b.json 없음")
def test_results_file_matches_fixture_expectations():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    rows = {r["ticker"]: r for r in json.loads(RESULT.read_text(encoding="utf-8"))["rows"]}
    checked = 0
    for ticker, body in data["cases"].items():
        row = rows.get(ticker)
        if not row:
            continue
        ic_points = (row.get("detail") or {}).get("roic_detail", {}).get("ic_points") or []
        got = {p["period_end"]: p.get("debt") for p in ic_points}
        for date, case in body["by_date"].items():
            if date not in got:
                continue
            assert got[date] is not None
            assert abs(got[date] - case["expected_debt"]) <= 1, f"{ticker} {date} 결과 파일 차입금 불일치"
            checked += 1
    assert checked >= 12, f"검증된 시점이 너무 적다({checked})"
