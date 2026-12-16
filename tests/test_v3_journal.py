"""v3.1 투자 Journal 테스트 — 판정 고정 저장 · 반증 조건 · 자동 대조(drift_check).

가상 데이터만 쓴다(`tests/v3_factories.py`). Journal 파일은 pytest tmp_path 로 돌린다.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import v3_factories as F
from api_v3.app import app
from screener_v3 import cache as cache_module
from screener_v3 import config, data, journal, math_engine, service

# 쓰기 API 는 토큰이 필요하다(v3.3.1). 테스트는 토큰을 설정하고 헤더로 보낸다.
WRITE_TOKEN = "test-write-token-0123456789"


# ---------------------------------------------------------------------------
# 준비물
# ---------------------------------------------------------------------------
class _MemoryCache:
    def __init__(self):
        self.store: dict[str, dict] = {}

    def get(self, key: str, ttl: int):
        payload = self.store.get(key)
        return {**payload, "cached": True} if payload else None

    def set(self, key: str, payload: dict):
        self.store[key] = payload

    def age_seconds(self, key: str):
        return 1.0 if key in self.store else None

    def clear(self):
        self.store.clear()


@pytest.fixture(autouse=True)
def journal_file(tmp_path, monkeypatch):
    path = tmp_path / "journal.json"
    monkeypatch.setenv("SCREENER_JOURNAL_PATH", str(path))
    monkeypatch.setenv(config.WRITE_TOKEN_ENV, WRITE_TOKEN)
    return path


def _years_with_filed(n: int = 10, start_year: int = 2017):
    """연차 시계열에 실제 제출일(filed)을 붙인다 — 새 공시 감지 테스트용."""
    years = F.years(n, start_year=start_year)
    for i, row in enumerate(years):
        filed = f"{start_year + i + 1}-02-01"
        for name in ("revenue", "net_income", "capex", "diluted_shares"):
            row[f"{name}__filed"] = filed
    return years


def _analysis(bundle=None, **kwargs):
    return math_engine.analyze(bundle or F.company_bundle(**kwargs))


def _client(monkeypatch, bundle):
    monkeypatch.setattr(cache_module, "analyze_cache", _MemoryCache())
    monkeypatch.setattr(cache_module, "screen_cache", _MemoryCache())
    monkeypatch.setattr(service, "cache", cache_module)
    monkeypatch.setattr(service.edgar, "resolve_ticker",
                        lambda ticker, refresh=False: ({"cik": 999999, "title": "Test Fixture Inc."},
                                                       {"api_status": "cached"}))
    monkeypatch.setattr(service.data, "build_company_data",
                        lambda ticker, refresh=False, **kwargs: bundle)
    return TestClient(app, headers={"Authorization": f"Bearer {WRITE_TOKEN}"})


# ---------------------------------------------------------------------------
# 저장 구조
# ---------------------------------------------------------------------------
def test_create_entry_persists_snapshot_and_conditions(journal_file):
    analysis = _analysis()
    entry = journal.create_entry(analysis, note="금리 하락 시 재확인")
    assert journal_file.exists()
    stored = json.loads(journal_file.read_text(encoding="utf-8"))
    assert len(stored["entries"]) == 1
    saved = stored["entries"][0]
    assert saved["entry_id"] == entry["entry_id"]
    assert saved["entry_id"].startswith("jrn_")
    assert saved["ticker"] == "TEST"
    assert saved["note"] == "금리 하락 시 재확인"

    assert saved["verdict"]["label"] in {"PASS", "WATCH", "HOLD", "FAIL"}
    assert saved["price"]["price"] == pytest.approx(100.0)
    assert set(saved["key_metrics"]) >= {"revenue_ttm", "operating_income_ttm", "net_income_ttm",
                                         "ocf_ttm", "capex_ttm", "owner_earnings_ttm",
                                         "equity", "long_term_debt", "cash"}
    assert saved["financial_basis"]["as_of"] == analysis["meta"]["as_of"]
    assert saved["evidence_summary"]["summary"]["total"] == 9

    hypotheses = saved["hypotheses"]
    assert [h["id"] for h in hypotheses] == [1, 2, 3]
    assert all(h["state"] in {"met", "partial", "not_met", "unknown"} for h in hypotheses)


def test_auto_disproof_conditions_cover_three_hypotheses():
    entry = journal.create_entry(_analysis())
    conditions = {c["id"]: c for c in entry["disproof_conditions"]}
    expected = {"OPM_DECLINE", "ROIC_BELOW_12PCT", "ROE_BELOW_15PCT", "NEGATIVE_EQUITY",
                "FCF_CONVERSION_BELOW_0_6", "NEGATIVE_OWNER_EARNINGS", "DEBT_PAYBACK_OVER_5",
                "SHARE_DILUTION_OVER_2PCT", "SAFETY_MARGIN_BELOW_ZERO", "OE_YIELD_BELOW_RISK_FREE"}
    assert set(conditions) == expected
    assert {c["hypothesis"] for c in conditions.values()} == {1, 2, 3, None}
    for condition in conditions.values():
        assert condition["state"] in {"triggered", "clear", "unknown"}
        assert condition["operator"] in {"<", "<=", ">", ">="}
        assert condition["description"]

    # 예: 장기부채 상환연수 조건은 게이트 계산값을 그대로 쓴다
    debt = conditions["DEBT_PAYBACK_OVER_5"]
    assert debt["threshold"] == pytest.approx(5.0)
    assert debt["value"] == pytest.approx(21e9 / (15e9 * (1.05 ** 7 + 1.05 ** 8 + 1.05 ** 9) / 3),
                                          rel=1e-3)


def test_condition_state_reflects_current_numbers():
    years = F.years(10)
    years[-1]["equity"] = -1e9                    # 자기자본 음수
    entry = journal.create_entry(_analysis(F.company_bundle(years)))
    conditions = {c["id"]: c for c in entry["disproof_conditions"]}
    assert conditions["NEGATIVE_EQUITY"]["state"] == "triggered"
    assert conditions["ROIC_BELOW_12PCT"]["state"] == "clear"


def test_custom_disproof_accepts_string_and_list():
    entry = journal.create_entry(_analysis(), custom_disproof="전기차 부문 적자 전환")
    custom = [c for c in entry["disproof_conditions"] if c["source"] == "custom"]
    assert len(custom) == 1
    assert custom[0]["label"] == "전기차 부문 적자 전환"
    assert custom[0]["state"] == "manual"

    entry2 = journal.create_entry(_analysis(), custom_disproof=["원자재 마진 압박", "환율 급변"])
    custom2 = [c for c in entry2["disproof_conditions"] if c["source"] == "custom"]
    assert [c["id"] for c in custom2] == ["CUSTOM_1", "CUSTOM_2"]


def test_corrupt_journal_file_is_treated_as_empty_and_not_overwritten(journal_file):
    journal_file.write_text("{broken json", encoding="utf-8")
    assert journal.entries() == []
    entry = journal.create_entry(_analysis())
    assert journal.get_entry(entry["entry_id"])["ticker"] == "TEST"
    assert json.loads(journal_file.read_text(encoding="utf-8"))["entries"]


def test_journal_path_env_override(journal_file, monkeypatch, tmp_path):
    other = tmp_path / "nested" / "other.json"
    monkeypatch.setenv("SCREENER_JOURNAL_PATH", str(other))
    journal.create_entry(_analysis())
    assert other.exists()
    assert journal.journal_path() == other


# ---------------------------------------------------------------------------
# 자동 대조(drift_check)
# ---------------------------------------------------------------------------
def test_drift_is_intact_when_nothing_changed():
    analysis = _analysis()
    entry = journal.create_entry(analysis)
    drift = journal.drift_check(entry, analysis)
    assert drift["status"] == "intact"
    assert drift["triggered_conditions"] == []
    assert drift["new_filings"] == []
    assert drift["deltas"]["total_score"] == pytest.approx(0.0)


def test_drift_becomes_disproved_when_a_condition_newly_triggers():
    entry = journal.create_entry(_analysis())
    # 현재: 영업이익이 급감해 ROIC 가 12% 아래로 떨어진 회사
    worse = F.years(10)
    for row in worse:
        row["operating_income"] = 1e9
        row["net_income"] = 0.5e9
    drift = journal.drift_check(entry, _analysis(F.company_bundle(worse)))
    assert drift["status"] == "disproved"
    assert "ROIC_BELOW_12PCT" in drift["newly_triggered"]
    triggered = {c["id"]: c for c in drift["triggered_conditions"]}
    assert triggered["ROIC_BELOW_12PCT"]["new"] is True
    assert triggered["ROIC_BELOW_12PCT"]["current_value"] < 0.12


def test_drift_warns_on_new_filing_even_without_disproof():
    entry = journal.create_entry(_analysis(F.company_bundle(_years_with_filed(10))))
    drift = journal.drift_check(entry, _analysis(F.company_bundle(_years_with_filed(11))))
    assert drift["status"] == "warning"
    assert drift["new_filings"]
    assert any("새 공시" in note for note in drift["notes"])


def test_drift_keeps_conditions_triggered_at_booking_out_of_disproved():
    years = F.years(10)
    years[-1]["equity"] = -1e9
    analysis = _analysis(F.company_bundle(years))
    entry = journal.create_entry(analysis)
    drift = journal.drift_check(entry, analysis)
    assert drift["status"] == "intact"
    assert "NEGATIVE_EQUITY" in drift["already_triggered_at_booking"]
    assert drift["newly_triggered"] == []


def test_unknown_drift_carries_reason():
    drift = journal.unknown_drift("UPSTREAM_FAILED: SEC 503")
    assert drift["status"] == "unknown"
    assert "UPSTREAM_FAILED" in drift["reason"]


# ---------------------------------------------------------------------------
# 서비스 · API
# ---------------------------------------------------------------------------
def test_service_list_and_get_round_trip(monkeypatch, journal_file):
    client = _client(monkeypatch, F.company_bundle(_years_with_filed(10)))
    created = client.post("/api/journal", json={"ticker": "TEST", "note": "첫 판정"}).json()
    assert created["ticker"] == "TEST"
    assert created["drift_check"]["status"] == "intact"

    listed = client.get("/api/journal").json()
    assert listed["count"] == 1
    assert listed["drift_summary"]["intact"] == 1
    assert listed["entries"][0]["entry_id"] == created["entry_id"]

    one = client.get(f"/api/journal/{created['entry_id']}").json()
    assert one["entry_id"] == created["entry_id"]
    assert one["drift_check"]["status"] == "intact"
    assert one["disproof_conditions"]


def test_post_journal_returns_201_and_writes_file(monkeypatch, journal_file):
    client = _client(monkeypatch, F.company_bundle())
    response = client.post("/api/journal", json={"ticker": "TEST"})
    assert response.status_code == 201
    assert journal_file.exists()
    body = response.json()
    assert body["schema_version"] == "journal-1.0.0"
    assert body["entry_id"].startswith("jrn_")
    assert body["financial_basis"]["formula_version"]


def test_get_unknown_entry_returns_404(monkeypatch, journal_file):
    client = _client(monkeypatch, F.company_bundle())
    response = client.get("/api/journal/jrn_nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOURNAL_ENTRY_NOT_FOUND"


def test_post_journal_unknown_ticker_returns_404(monkeypatch, journal_file):
    client = _client(monkeypatch, F.company_bundle())
    monkeypatch.setattr(service.edgar, "resolve_ticker",
                        lambda ticker, refresh=False: (None, {"api_status": "cached"}))
    response = client.post("/api/journal", json={"ticker": "ZZZZ"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TICKER_NOT_FOUND"


def test_post_journal_requires_ticker(monkeypatch, journal_file):
    client = _client(monkeypatch, F.company_bundle())
    response = client.post("/api/journal", json={"note": "티커 없음"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_list_journal_filters_by_ticker(monkeypatch, journal_file):
    client = _client(monkeypatch, F.company_bundle())
    client.post("/api/journal", json={"ticker": "TEST"})
    assert client.get("/api/journal?ticker=TEST").json()["count"] == 1
    assert client.get("/api/journal?ticker=AAPL").json()["count"] == 0


def test_list_journal_survives_failed_current_analysis(monkeypatch, journal_file):
    client = _client(monkeypatch, F.company_bundle())
    client.post("/api/journal", json={"ticker": "TEST"})
    # 이후 원천이 실패해도 저장된 판정은 남고, 대조만 unknown 이 된다.
    def broken(ticker, refresh=False, **kwargs):
        raise service.ServiceError("UPSTREAM_FAILED", 502, "SEC companyfacts 조회 실패")
    monkeypatch.setattr(service.data, "build_company_data", broken)
    response = client.get("/api/journal?refresh=true")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["entries"][0]["drift_check"]["status"] == "unknown"
    assert "UPSTREAM_FAILED" in body["entries"][0]["drift_check"]["reason"]


def test_journal_analysis_uses_as_of_snapshot(monkeypatch, journal_file):
    bundle = F.company_bundle(_years_with_filed(6))
    bundle["as_of_requested"] = "2022-04-30"
    client = _client(monkeypatch, bundle)
    created = client.post("/api/journal", json={"ticker": "TEST", "as_of": "2022-04-30"}).json()
    assert created["financial_basis"]["filed_cutoff"] == "2022-04-30"


def test_hold_is_not_reported_as_intact_without_evidence():
    analysis = _analysis()
    entry = journal.create_entry(analysis)
    analysis["verdict"]["label"] = "HOLD"
    analysis["verdict"]["total_score"] = None
    drift = journal.drift_check(entry, analysis)
    assert drift["status"] == "unknown"
    assert drift["current_label"] == "HOLD"
