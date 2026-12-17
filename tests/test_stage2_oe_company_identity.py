"""2단계 Dot 검수 지적 3 — OE 근거 '회사 일치' 검증 회귀 테스트.

고정하는 규칙
1. 회사 키·CIK·티커 매칭 **없이** 모든 종목에 일괄 적용되는 구조(최상위 `list`,
   `records` 목록 단독)는 **전면 거부**한다(`company_key_missing`).
2. 티커·CIK 키로 매칭하되, 레코드가 `cik`/`ticker` 를 밝히면 분석 회사의 CIK·티커와
   **모두** 일치해야 한다(CIK 는 10자리 0패딩 정규화 비교). 어긋나면 그 레코드는
   `cik_mismatch`/`ticker_mismatch` 로 거부한다.
3. 엔진 재검증(`math_engine._evidenced`)도 근거 구성요소가 밝힌 회사가 분석 회사와
   다르면 OE 입력에서 뺀다.

값은 전부 가상이다. 회사 식별자는 실존 CIK(홈디포 `0000354950`, 로우스 `0000060667`)만
쓰고, 근거 값·접수번호·문구는 실제 공시가 아니다.
"""
import copy
import datetime as dt
import json

import pytest

import v3_factories as F
from screener_v3 import config, maintenance, math_engine as M

HD_CIK = "0000354950"
LOW_CIK = "0000060667"
AS_OF = "2026-12-15"
YEARS = F.years(10, start_year=2016)          # 2016-12-31 … 2025-12-31
PERIODS = [row["period_end"] for row in YEARS]


def _filed_for(period: str, days: int = 60) -> str:
    return (dt.date.fromisoformat(period) + dt.timedelta(days=days)).isoformat()


def _component(value: float = 1.2e9, *, filed: str = "2025-03-01", **overrides) -> dict:
    item = {
        "value": value,
        "source": "10-K MD&A 'maintenance capital expenditures' p.42 (가상)",
        "form": "10-K",
        "accn": "0000354950-25-000001",
        "filed": filed,
        "unit": "USD",
    }
    item.update(overrides)
    return item


def _record(period: str = "2024-12-31", **overrides) -> dict:
    filed = _filed_for(period)
    row = {
        "period_end": period,
        "form": "10-K",
        "filed": filed,
        "accn": "0000354950-25-000001",
        "maintenance_capex": _component(1.2e9, filed=filed),
        "maintenance_working_capital": _component(1e8, filed=filed),
    }
    row.update(overrides)
    return row


def _records(periods=None, **overrides) -> list[dict]:
    return [_record(period, **overrides) for period in (periods or PERIODS)]


def _years_without_evidence() -> list[dict]:
    years = copy.deepcopy(YEARS)
    for row in years:
        row.pop("maintenance_evidence", None)
        row.pop("maintenance_capex", None)
        row.pop("maintenance_working_capital", None)
    return years


def _write(tmp_path, payload) -> str:
    path = tmp_path / "maintenance_evidence.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


def _bundle(years, *, cik=HD_CIK, ticker="HD") -> dict:
    bundle = F.company_bundle(years)
    bundle["cik"] = cik
    bundle["ticker"] = ticker
    return bundle


# ---------------------------------------------------------------------------
# 1) 파일 단계 — 회사 키로 매칭된 근거만 그 회사에 적용된다
# ---------------------------------------------------------------------------
def test_ticker_keyed_evidence_applies_to_its_own_company(tmp_path):
    path = _write(tmp_path, {"HD": _records()})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD",
                                          as_of=AS_OF)
    assert summary["status"] == "complete"
    assert summary["evidence_file"]["matched_key"] == "HD"
    assert summary["evidence_file"]["status"] == "ok"
    assert years[-1]["maintenance_capex"] == pytest.approx(1.2e9)

    analysis = M.analyze(_bundle(years, cik=354950, ticker="HD"))
    dcf = analysis["valuation"]["dcf"]
    assert dcf["status"] == "ok"
    assert dcf["oe"]["status"] == "complete"
    assert dcf["cash_flow_inputs"]["oe_1986_5y_average"] is not None


def test_other_company_can_not_use_the_evidence(tmp_path):
    """홈디포(HD) 근거 파일이 로우스(LOW) 분석에 들어가지 않는다 → OE = N/A."""
    path = _write(tmp_path, {"HD": _records()})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=60667, ticker="LOW",
                                          as_of=AS_OF)
    assert summary["status"] == "missing"
    assert summary["evidence_file"]["records"] == 0
    assert summary["evidence_file"]["matched_key"] is None
    assert all(row.get("maintenance_capex") is None for row in years)

    analysis = M.analyze(_bundle(years, cik=60667, ticker="LOW"))
    dcf = analysis["valuation"]["dcf"]
    assert dcf["reason"] == "OE_UNVERIFIED"
    assert dcf["cash_flow_inputs"]["oe_1986_5y_average"] is None
    assert analysis["verdict"]["label"] == "HOLD"
    assert analysis["verdict"]["hold_category"] == "evidence"


@pytest.mark.parametrize("key", ["354950", "0000354950", "CIK0000354950"])
def test_cik_keys_are_matched_with_zero_padding(tmp_path, key):
    path = _write(tmp_path, {key: _records()})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD",
                                          as_of=AS_OF)
    assert summary["evidence_file"]["matched_key"] == key
    assert summary["status"] == "complete"


def test_record_cik_is_compared_after_zero_padding(tmp_path):
    """레코드 CIK `354950` 과 분석 회사 CIK `0000354950` 은 같은 회사다."""
    path = _write(tmp_path, {"HD": _records(cik="354950")})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik="0000354950",
                                          ticker="HD", as_of=AS_OF)
    assert summary["status"] == "complete"


# ---------------------------------------------------------------------------
# 2) 회사 확인 없는 일괄 적용 구조 — 전면 거부
# ---------------------------------------------------------------------------
def test_top_level_list_file_is_rejected(tmp_path):
    path = _write(tmp_path, _records())
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD",
                                          as_of=AS_OF)
    assert summary["status"] == "missing"
    assert summary["evidence_file"]["status"] == "rejected"
    assert summary["evidence_file"]["reasons"] == ["company_key_missing"]
    assert summary["rejection_counts"].get("company_key_missing") == 1
    assert summary["source"] is None
    assert all(row.get("maintenance_capex") is None for row in years)


@pytest.mark.parametrize("container", ["records", "record", "data", "years", "items", "rows"])
def test_records_only_file_is_rejected(tmp_path, container):
    path = _write(tmp_path, {container: _records()})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD",
                                          as_of=AS_OF)
    assert summary["evidence_file"]["status"] == "rejected"
    assert "company_key_missing" in summary["evidence_file"]["reasons"]
    assert all(row.get("maintenance_capex") is None for row in years)


def test_top_level_identity_block_must_match(tmp_path):
    """`{"cik": LOW, "records": [...]}` 는 HD 분석에서 읽지 않는다."""
    path = _write(tmp_path, {"cik": LOW_CIK, "ticker": "LOW", "records": _records()})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD",
                                          as_of=AS_OF)
    assert summary["evidence_file"]["status"] == "rejected"
    assert "cik_mismatch" in summary["evidence_file"]["reasons"]
    assert "ticker_mismatch" in summary["evidence_file"]["reasons"]
    assert all(row.get("maintenance_capex") is None for row in years)


def test_top_level_identity_block_that_matches_is_used(tmp_path):
    path = _write(tmp_path, {"cik": "354950", "ticker": "hd", "records": _records()})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=HD_CIK, ticker="HD",
                                          as_of=AS_OF)
    assert summary["evidence_file"]["status"] == "ok"
    assert summary["status"] == "complete"


# ---------------------------------------------------------------------------
# 3) 키는 맞아도 레코드 내부 식별자가 다르면 거부
# ---------------------------------------------------------------------------
def test_record_cik_conflict_under_matching_ticker_key_is_rejected(tmp_path):
    path = _write(tmp_path, {"HD": _records(cik=LOW_CIK)})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD",
                                          as_of=AS_OF)
    assert summary["status"] == "missing"
    rejected = summary["records_rejected"]
    assert rejected and rejected[0]["reasons"] == ["cik_mismatch"]
    assert rejected[0]["period_end"] == PERIODS[0]
    assert summary["rejection_counts"].get("cik_mismatch") == len(PERIODS)
    assert all(row.get("maintenance_capex") is None for row in years)


def test_record_ticker_conflict_under_matching_cik_key_is_rejected(tmp_path):
    path = _write(tmp_path, {HD_CIK: _records(ticker="LOW")})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD",
                                          as_of=AS_OF)
    assert summary["status"] == "missing"
    assert summary["records_rejected"][0]["reasons"] == ["ticker_mismatch"]
    assert all(row.get("maintenance_capex") is None for row in years)


def test_record_identity_that_can_not_be_checked_is_rejected():
    """분석 회사 식별자가 없는데 레코드가 회사를 밝히면 대조 불가 → 거부."""
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, records=_records(cik=HD_CIK), as_of=AS_OF)
    assert summary["status"] == "missing"
    assert summary["records_rejected"][0]["reasons"] == ["company_unverified"]
    assert all(row.get("maintenance_capex") is None for row in years)


def test_only_the_conflicting_record_is_dropped(tmp_path):
    """같은 파일 안에서도 다른 회사 레코드만 빠지고 나머지는 쓴다."""
    records = _records()
    records[-1] = _record(PERIODS[-1], cik=LOW_CIK)
    path = _write(tmp_path, {"HD": records})
    years = _years_without_evidence()
    summary = maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD",
                                          as_of=AS_OF)
    assert summary["status"] == "partial"
    assert years[-1].get("maintenance_capex") is None
    assert years[-2]["maintenance_capex"] == pytest.approx(1.2e9)
    assert summary["rejection_counts"].get("cik_mismatch") == 1


# ---------------------------------------------------------------------------
# 4) 엔진 재검증 — 저장된 번들을 다른 회사로 분석하면 근거를 쓰지 않는다
# ---------------------------------------------------------------------------
def test_engine_accepts_evidence_of_the_same_company_then_rejects_other_company(tmp_path):
    path = _write(tmp_path, {"HD": _records(cik=354950, ticker="HD")})
    years = _years_without_evidence()
    maintenance.attach_evidence(years, evidence_path=path, cik=354950, ticker="HD", as_of=AS_OF)

    same = M.analyze(_bundle(copy.deepcopy(years), cik=354950, ticker="HD"))
    assert same["valuation"]["dcf"]["oe"]["status"] == "complete"

    other = M.analyze(_bundle(copy.deepcopy(years), cik=60667, ticker="LOW"))
    assert all(row["maintenance_capex"] is None for row in other["financials"]["derived"])
    assert other["valuation"]["dcf"]["reason"] == "OE_UNVERIFIED"


def test_engine_rejects_injected_provenance_with_conflicting_ticker():
    years = F.years(10)
    for row in years:
        component = row["maintenance_evidence"]["components"]["maintenance_capex"]
        component["company_cik"] = "354950"
        component["company_ticker"] = "LOW"
    analysis = M.analyze(_bundle(years, cik=354950, ticker="HD"))
    derived = analysis["financials"]["derived"]
    assert all(row["maintenance_capex"] is None for row in derived)
    assert analysis["valuation"]["dcf"]["reason"] == "OE_UNVERIFIED"


def test_engine_rejects_injected_cik_field_on_component():
    years = F.years(10)
    for row in years:
        row["maintenance_evidence"]["components"]["maintenance_working_capital"]["cik"] = LOW_CIK
    analysis = M.analyze(_bundle(years, cik=354950, ticker="HD"))
    assert all(row["maintenance_working_capital"] is None for row in analysis["financials"]["derived"])
    assert analysis["valuation"]["dcf"]["reason"] == "OE_UNVERIFIED"


def test_engine_without_company_identity_keeps_previous_behaviour():
    """분석 회사 식별자가 없으면(테스트 팩토리 경로) 예전과 같이 근거를 그대로 쓴다."""
    analysis = M.analyze(F.company_bundle())
    assert analysis["valuation"]["dcf"]["oe"]["status"] == "complete"
