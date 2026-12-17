"""2단계 Dot 검수 지적 1 — OE 공시 근거 4중 검증 회귀 테스트.

유지 CapEx·유지 운전자본 **각각**에 대해
① 제출일(`filed > as_of`·누락·형식 오류) ② 대상 회계연도(`fiscal_year`/`fy`/기간)
③ 단위(`USD` 아님) ④ 필수 출처(`source`·`accn`·`form`·`filed`)
를 계산 전에 검사하고, 하나라도 어긋난 값은 OE 입력에서 빼는지 고정한다.

검증을 통과한 근거가 없으면 `OE = N/A`(0·추정치 금지)이고, 발굴 후보는 HOLD 로 유지하며,
하드 게이트로 확인된 FAIL 은 HOLD 로 덮지 않고 FAIL 로 남긴다.

값은 전부 가상이며 실제 공시가 아니다(실공시 경계 회귀는 test_stage2_oe_evidence.py 에 있다).
"""
import copy
import datetime as dt

import pytest

import v3_factories as F
from screener_v3 import config, maintenance, math_engine as M

COMPONENTS = config.MAINTENANCE_COMPONENTS
AS_OF = "2026-12-15"
# F.years(10) 의 마지막 5개 회계연도(2021~2025)가 모두 as_of 이전에 제출되도록 2016년부터 만든다.
YEARS_BASE = F.years(10, start_year=2016)
PERIODS = [row["period_end"] for row in YEARS_BASE]


class _Drop:
    def __repr__(self) -> str:
        return "DROP"


_DROP = _Drop()


def _filed_for(period: str, days: int = 60) -> str:
    return (dt.date.fromisoformat(period) + dt.timedelta(days=days)).isoformat()


def _component(value: float = 1.2e9, **overrides) -> dict:
    item = {
        "value": value,
        "source": "10-K FY2024 MD&A 'maintenance capital expenditures' p.42 (가상)",
        "form": "10-K",
        "accn": "0000000000-25-000001",
        "filed": "2025-03-01",
        "unit": "USD",
    }
    item.update(overrides)
    return {key: val for key, val in item.items() if val is not _DROP}


def _record(period: str = "2024-12-31", *, capex: dict | None = None, wc: dict | None = None,
            record: dict | None = None) -> dict:
    filed = _filed_for(period)
    base = {
        "period_end": period,
        "form": "10-K",
        "filed": filed,
        "accn": "0000000000-25-000001",
        "maintenance_capex": _component(1.2e9, filed=filed),
        "maintenance_working_capital": _component(1e8, filed=filed),
    }
    base.update(record or {})
    if capex is not None:
        base["maintenance_capex"] = capex
    if wc is not None:
        base["maintenance_working_capital"] = wc
    return {key: val for key, val in base.items() if val is not _DROP}


def _records_all(periods=None) -> list[dict]:
    return [_record(period) for period in (periods or PERIODS)]


def _year(years, period: str = "2024-12-31") -> dict:
    return next(row for row in years if row["period_end"] == period)


def _years_with_records(records, as_of: str = AS_OF):
    years = copy.deepcopy(YEARS_BASE)
    for row in years:
        row.pop("maintenance_evidence", None)
        row.pop("maintenance_capex", None)
        row.pop("maintenance_working_capital", None)
    summary = maintenance.attach_evidence(years, records=records, as_of=as_of)
    return years, summary


def _analyze(years):
    return M.analyze(F.company_bundle(years))


def _concept_payload(period_end: str = "2024-12-31", *, capex_value: float = 2e9,
                     wc_value: float = 1e8, capex=None, wc=None) -> dict:
    def node(value, overrides):
        row = {
            "start": f"{int(period_end[:4]) - 1}-12-31",
            "end": period_end,
            "val": value,
            "form": "10-K",
            "filed": "2025-03-01",
            "accn": "0000000000-25-000009",
            "fy": 2025,
            "fp": "FY",
        }
        row.update(overrides or {})
        row = {key: val for key, val in row.items() if val is not _DROP}
        return {"units": {"USD": [row]}}

    return {"facts": {"hd": {
        "MaintenanceCapitalExpenditures": node(capex_value, capex),
        "MaintenanceWorkingCapital": node(wc_value, wc),
    }}}


def _attach_concept(payload, period_end: str = "2024-12-31", as_of: str = AS_OF):
    years = [{"period_end": period_end}]
    summary = maintenance.attach_evidence(years, payload=payload, records=[], as_of=as_of)
    return years, summary


# ---------------------------------------------------------------------------
# 1) 정상 입력 — 검증을 모두 통과하면 OE 가 계산된다
# ---------------------------------------------------------------------------
def test_valid_evidence_produces_oe():
    years, summary = _years_with_records(_records_all())
    assert summary["status"] == "complete"
    assert summary["rejection_counts"] == {}
    for row in years[-config.OE_BASE_YEARS:]:
        evidence = row["maintenance_evidence"]
        assert evidence["status"] == "complete"
        assert evidence["rejected"] == []
        for name in COMPONENTS:
            component = evidence["components"][name]
            assert component["status"] == "ok"
            assert component["unit"] == "USD"
            assert component["accn"] and component["form"] == "10-K" and component["filed"]
            assert component["period_end"] == row["period_end"]

    analysis = _analyze(years)
    dcf = analysis["valuation"]["dcf"]
    assert dcf["status"] == "ok"
    assert dcf["oe"]["status"] == "complete"
    assert dcf["cash_flow_inputs"]["oe_1986_5y_average"] is not None


def test_valid_company_facts_concept_produces_oe_inputs():
    years, summary = _attach_concept(_concept_payload())
    assert summary["status"] == "complete"
    evidence = years[0]["maintenance_evidence"]
    assert evidence["status"] == "complete"
    for name in COMPONENTS:
        component = evidence["components"][name]
        assert component["status"] == "ok"
        assert component["source"] == maintenance.SOURCE_COMPANY_FACTS
        assert component["accn"] == "0000000000-25-000009"
        assert component["unit"] == "USD"


# ---------------------------------------------------------------------------
# 2) 거부 사례 — 유지 CapEx / 유지 운전자본 각각
# ---------------------------------------------------------------------------
REJECTION_CASES = [
    ("filed_after_as_of", {"filed": "2026-12-16"}, "filed_after_as_of"),
    ("filed_missing", {"filed": _DROP}, "filed_missing"),
    ("filed_invalid", {"filed": "2025-13-45"}, "filed_invalid"),
    ("unit_eur", {"unit": "EUR"}, "unit_not_usd"),
    ("unit_krw", {"unit": "KRW"}, "unit_not_usd"),
    ("unit_shares", {"unit": "shares"}, "unit_not_usd"),
    ("unit_per_share", {"unit": "USD/shares"}, "unit_not_usd"),
    ("unit_missing", {"unit": _DROP}, "unit_missing"),
    ("accn_missing", {"accn": _DROP}, "accn_missing"),
    ("form_missing", {"form": _DROP}, "form_missing"),
    ("source_missing", {"source": "   "}, "source_missing"),
    ("fiscal_year_mismatch", {"fiscal_year": 2019}, "fiscal_year_mismatch"),
    ("fiscal_year_invalid", {"fiscal_year": "FY-2024"}, "fiscal_year_invalid"),
    ("period_mismatch", {"period_end": "2023-12-31"}, "period_mismatch"),
    ("value_missing", {"value": None}, "value_missing"),
]


def _single_period_records(component: str, overrides: dict) -> list[dict]:
    """한 구성요소만 지정한 이상값으로 바꾼 레코드 1건(나머지는 정상)."""
    record_level = {key: _DROP for key, val in overrides.items()
                    if val is _DROP and key in ("filed", "accn", "form")}
    comp = _component(**{"value": 1.2e9, **overrides})
    kwargs = {"capex": comp} if component == "maintenance_capex" else {"wc": comp}
    return [_record("2024-12-31", record=record_level, **kwargs)]


@pytest.mark.parametrize("component", COMPONENTS)
@pytest.mark.parametrize("case,overrides,reason", REJECTION_CASES,
                         ids=[c[0] for c in REJECTION_CASES])
def test_component_rejection_per_component(component, case, overrides, reason):
    """거부 사례마다 해당 구성요소만 빠지고, 값은 0·추정치로 채우지 않는다."""
    years, summary = _years_with_records(_single_period_records(component, overrides))
    target = _year(years)
    evidence = target["maintenance_evidence"]
    assert evidence["status"] == "partial"
    # 두 구성요소가 모두 검증을 통과해야 OE 입력이 된다(한쪽만 있으면 0·추정치로 채우지 않음).
    assert target.get("maintenance_capex") is None
    assert target.get("maintenance_working_capital") is None
    rejected = {item["component"]: item for item in evidence["rejected"]}
    assert rejected[component]["status"] == "rejected"
    assert reason in rejected[component]["reasons"]
    assert rejected[component]["path"] == "evidence_file"
    assert rejected[component]["labels"]
    assert summary["status"] != "complete"
    assert summary["rejection_counts"].get(reason, 0) >= 1


@pytest.mark.parametrize("component", COMPONENTS)
def test_record_level_provenance_is_inherited_but_verified(component):
    """구성요소에 accn·form·filed 가 없으면 같은 레코드(같은 공시) 값을 상속한다."""
    records = [{
        "period_end": "2024-12-31", "form": "10-K", "filed": "2025-03-01",
        "accn": "0000000000-25-000777",
        "maintenance_capex": {"value": 1.2e9, "source": "10-K p.42", "unit": "USD"},
        "maintenance_working_capital": {"value": 0.1e9, "source": "10-K 주석 12", "unit": "USD"},
    }]
    years, _ = _years_with_records(records)
    target = _year(years)
    assert target["maintenance_evidence"]["status"] == "complete"
    for name in COMPONENTS:
        component_evidence = target["maintenance_evidence"]["components"][name]
        assert component_evidence["accn"] == "0000000000-25-000777"
        assert component_evidence["form"] == "10-K"
        assert component_evidence["filed"] == "2025-03-01"


# ---------------------------------------------------------------------------
# 3) Company Facts custom 개념 경로도 같은 4가지 검증을 한다
# ---------------------------------------------------------------------------
CONCEPT_CASES = [
    ("accn_missing", {"accn": _DROP}, "accn_missing"),
    ("form_missing", {"form": _DROP}, "form_missing"),
    ("filed_missing", {"filed": _DROP}, "filed_missing"),
    ("filed_after_cutoff", {"filed": "2026-12-16"}, "filed_after_as_of"),
    ("fiscal_year_before_period", {"fy": 2019}, "fiscal_year_mismatch"),
]


@pytest.mark.parametrize("component", COMPONENTS)
@pytest.mark.parametrize("case,overrides,reason", CONCEPT_CASES, ids=[c[0] for c in CONCEPT_CASES])
def test_company_facts_candidate_rejections(component, case, overrides, reason):
    key = "capex" if component == "maintenance_capex" else "wc"
    payload = _concept_payload(**{key: overrides})
    years, summary = _attach_concept(payload)
    evidence = years[0]["maintenance_evidence"]
    assert evidence["status"] in {"partial", "missing"}
    assert evidence["components"][component] is None
    rejections = [item for item in evidence["candidate_rejections"]
                  if item["component"] == component]
    assert rejections, evidence["candidate_rejections"]
    assert reason in rejections[0]["reasons"]
    assert rejections[0]["path"] == "companyfacts"
    assert summary["status"] != "complete"


@pytest.mark.parametrize("component", COMPONENTS)
def test_company_facts_non_usd_unit_is_rejected(component):
    key = "capex" if component == "maintenance_capex" else "wc"
    payload = _concept_payload(**{key: {}})
    tag = ("MaintenanceCapitalExpenditures" if component == "maintenance_capex"
           else "MaintenanceWorkingCapital")
    node = payload["facts"]["hd"][tag]
    node["units"] = {"EUR": node["units"]["USD"]}
    years, _ = _attach_concept(payload)
    evidence = years[0]["maintenance_evidence"]
    assert evidence["components"][component] is None
    rejections = [item for item in evidence["candidate_rejections"]
                  if item["component"] == component]
    assert "unit_not_usd" in rejections[0]["reasons"]


def test_concept_candidate_for_other_period_is_not_used():
    payload = _concept_payload(period_end="2023-12-31")
    years, _ = _attach_concept(payload, period_end="2024-12-31")
    assert years[0]["maintenance_evidence"]["status"] == "missing"
    assert years[0].get("maintenance_capex") is None


# ---------------------------------------------------------------------------
# 4) 거부된 근거 → OE = N/A · HOLD, 확인된 FAIL 은 FAIL 유지
# ---------------------------------------------------------------------------
def test_rejected_evidence_leaves_oe_na_and_hold():
    records = _records_all()
    for record in records:
        record["maintenance_capex"] = _component(1.2e9, unit="EUR")
    years, summary = _years_with_records(records)
    analysis = _analyze(years)
    dcf = analysis["valuation"]["dcf"]
    verdict = analysis["verdict"]
    assert summary["status"] != "complete"
    assert dcf["status"] == "unavailable"
    assert dcf["reason"] == "OE_UNVERIFIED"
    assert dcf["oe"]["status"] == "missing"
    assert dcf["cash_flow_inputs"]["oe_1986_5y_average"] is None
    assert verdict["label"] == "HOLD"
    assert verdict["hold_category"] == "evidence"
    assert "OE_UNVERIFIED" in [item["code"] for item in verdict["hold_reasons"]["evidence"]]
    # 0 으로 채우지 않았는지: 연차 레코드의 OE 입력은 비어 있다.
    for row in analysis["financials"]["derived"]:
        assert row["maintenance_capex"] is None
        assert row["oe_1986"] is None
        assert row["oe_evidence"]["missing"]


def test_confirmed_gate_fail_stays_fail_with_rejected_evidence():
    records = _records_all()
    for record in records:
        record["maintenance_working_capital"] = _component(1e8, unit="KRW")
    years, _ = _years_with_records(records)
    bundle = F.company_bundle(years)
    for row in bundle["financials"]["years"]:
        row["equity"] = -5e9          # 자기자본 음수 → 하드 게이트 FAIL
    analysis = M.analyze(bundle)
    assert analysis["gate"]["status"] == "FAIL"
    assert analysis["verdict"]["label"] == "FAIL"
    assert analysis["valuation"]["dcf"]["reason"] == "OE_UNVERIFIED"
    assert analysis["verdict"]["hold_category"] is None
    assert all(row["oe_1986"] is None for row in analysis["financials"]["derived"])


def test_engine_revalidates_evidence_injected_outside_maintenance_module():
    """maintenance 를 거치지 않고 들어온 구성요소도 같은 규칙으로 다시 검사한다."""
    years = F.years(10)
    for row in years:
        row["maintenance_evidence"]["components"]["maintenance_capex"]["unit"] = "EUR"
    analysis = _analyze(years)
    derived = analysis["financials"]["derived"]
    assert all(row["maintenance_capex"] is None for row in derived)
    assert all(row["oe_1986"] is None for row in derived)
    assert analysis["valuation"]["dcf"]["reason"] == "OE_UNVERIFIED"


def test_engine_revalidation_rejects_missing_accn_and_period_mismatch():
    years = F.years(10)
    for row in years:
        del row["maintenance_evidence"]["components"]["maintenance_working_capital"]["accn"]
    analysis = _analyze(years)
    assert all(row["oe_1986"] is None for row in analysis["financials"]["derived"])

    years = F.years(10)
    for row in years:
        row["maintenance_evidence"]["components"]["maintenance_working_capital"]["period_end"] = "1999-12-31"
    analysis = _analyze(years)
    assert all(row["oe_1986"] is None for row in analysis["financials"]["derived"])


def test_fiscal_year_label_of_january_year_end_is_accepted():
    """소매 52/53주 회계연도(FY2024 = 2025-02-02 종료) 라벨은 거부하지 않는다."""
    records = [{
        "period_end": "2025-02-02", "filed": "2025-03-13", "accn": "0000354950-25-000010",
        "form": "10-K", "fiscal_year": 2024,
        "maintenance_capex": _component(1.7e9, filed="2025-03-13"),
        "maintenance_working_capital": _component(0.0, source="10-K 주석 12(가상)",
                                                  filed="2025-03-13"),
    }]
    years = [{"period_end": "2025-02-02"}]
    summary = maintenance.attach_evidence(years, records=records, as_of=AS_OF)
    assert summary["status"] == "complete"
    assert years[0]["maintenance_capex"] == pytest.approx(1.7e9)
