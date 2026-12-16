"""v3 FastAPI 계약 테스트 — TestClient 로 엔드포인트·에러 규격·정렬을 검증한다.

네트워크를 쓰지 않도록 데이터 계층을 monkeypatch 한다(실제 기업 데이터 아님).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import v3_factories as F
from api_v3.app import app
from screener_v3 import cache as cache_module
from screener_v3 import math_engine, service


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


@pytest.fixture()
def client(monkeypatch):
    analyze_cache, screen_cache = _MemoryCache(), _MemoryCache()
    monkeypatch.setattr(cache_module, "analyze_cache", analyze_cache)
    monkeypatch.setattr(cache_module, "screen_cache", screen_cache)
    monkeypatch.setattr(service, "cache", cache_module)
    monkeypatch.setattr(service.edgar, "resolve_ticker",
                        lambda ticker, refresh=False: ({"cik": 999999, "title": "Test Fixture Inc."},
                                                       {"api_status": "cached"}))
    monkeypatch.setattr(service.edgar, "load_ticker_index",
                        lambda refresh=False: ({"TEST": {"cik": 999999, "title": "Test Fixture Inc."}},
                                               {"api_status": "cached", "source": "test"}))
    monkeypatch.setattr(service.data, "build_company_data",
                        lambda ticker, refresh=False, **kwargs: F.company_bundle())
    return TestClient(app)


def test_health_reports_universe_and_cache(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["universe_preset_size"] == len(service.config.UNIVERSE_PRESET)
    assert "last_batch_scan_at" in body
    assert body["limits"]["sec_requests_per_second"] <= 8


def test_analyze_contract_shape(client):
    response = client.get("/api/analyze/TEST")
    assert response.status_code == 200
    body = response.json()
    assert body["ticker"] == "TEST"
    assert body["units"]["ratio"] == "decimal"
    assert body["meta"]["api_status"] in {"ok", "partial"}
    assert body["meta"]["as_of"] == body["financials"]["years"][-1]["period_end"]
    assert body["financials"]["ttm"]["basis_type"] in {"TTM_PLUS_10K", "10K_ONLY"}
    assert isinstance(body["financials"]["ttm"]["ttm_quarters"], list)
    assert body["financials"]["shares_basis"]["tag"]
    assert body["gate"]["status"] in {"PASS", "FAIL"}
    assert 0 <= body["moat"]["total_score"] <= 100
    assert body["scores"]["total_score"] == body["verdict"]["total_score"]
    assert body["verdict"]["label"] in {"PASS", "WATCH", "HOLD", "FAIL"}
    for component in body["moat"]["components"].values():
        assert set(("raw_value", "score", "max_score", "weight")) <= set(component)


def test_analyze_second_call_is_cached(client):
    first = client.get("/api/analyze/TEST").json()
    second = client.get("/api/analyze/TEST").json()
    assert second.get("cached") is True
    assert first["generated_at"] == second["generated_at"]
    refreshed = client.get("/api/analyze/TEST?refresh=true").json()
    assert refreshed.get("cached") is not True


def test_unknown_ticker_returns_404_code(client, monkeypatch):
    monkeypatch.setattr(service.edgar, "resolve_ticker",
                        lambda ticker, refresh=False: (None, {"api_status": "cached"}))
    response = client.get("/api/analyze/ZZZZ")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "TICKER_NOT_FOUND"
    assert "ZZZZ" in body["error"]["message"]


def test_insufficient_data_returns_422(client, monkeypatch):
    empty = F.company_bundle([])
    empty["status"]["sec_companyfacts"]["api_status"] = "ok"
    monkeypatch.setattr(service.data, "build_company_data",
                        lambda ticker, refresh=False, **kwargs: empty)
    response = client.get("/api/analyze/TEST")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INSUFFICIENT_DATA"


def test_upstream_failure_returns_502(client, monkeypatch):
    failed = F.company_bundle([])
    failed["status"]["sec_companyfacts"] = {"api_status": "error", "error": "HTTP 503",
                                            "source": "SEC EDGAR", "source_url": None,
                                            "observed_at": None, "is_delayed": False}
    monkeypatch.setattr(service.data, "build_company_data",
                        lambda ticker, refresh=False, **kwargs: failed)
    response = client.get("/api/analyze/TEST")
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "UPSTREAM_FAILED"
    assert body["error"]["detail"]["api_status"] == "error"


def test_invalid_parameter_uses_error_envelope(client):
    response = client.get("/api/screen?limit=0")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_screen_sorts_and_limits(client, monkeypatch):
    bundles = {}
    for idx, ticker in enumerate(["AAA", "BBB", "CCC"]):
        years = F.years(10)
        # 수익성이 갈수록 좋아지는 서로 다른 가상 기업
        for row in years:
            row["operating_income"] = (10e9 + idx * 20e9)
            row["net_income"] = (5e9 + idx * 15e9)
        bundle = F.company_bundle(years)
        bundle["ticker"] = ticker
        bundles[ticker] = bundle
    monkeypatch.setattr(service.data, "build_company_data",
                        lambda ticker, refresh=False, **kwargs: bundles[ticker])
    monkeypatch.setattr(service, "analyze_ticker",
                        lambda ticker, refresh=False: math_engine.analyze(bundles[ticker]))
    monkeypatch.setattr(service.config, "UNIVERSE_PRESET", ("AAA", "BBB", "CCC"))
    response = client.get("/api/screen?limit=2&sort=score")
    assert response.status_code == 200
    body = response.json()
    assert body["scanned"] == 3
    assert len(body["items"]) == 2
    scores = [item["total_score"] for item in body["items"]]
    assert scores == sorted(scores, reverse=True)
    assert {"ticker", "label", "as_of", "api_status", "reason_codes"} <= set(body["items"][0])


def test_universe_endpoint(client):
    body = client.get("/api/universe").json()
    assert body["count"] == len(service.config.UNIVERSE_PRESET)
    assert "AAPL" in body["tickers"]


def test_screen_ranks_hsy_like_hold_after_complete_candidate(client, monkeypatch):
    complete = F.company_bundle()
    complete["ticker"] = "FULL"
    held = F.company_bundle()
    held["ticker"] = "GAP"
    held["market"]["market_cap"] = None
    held["market"]["shares_used"] = None
    bundles = {"GAP": held, "FULL": complete}
    monkeypatch.setattr(service.config, "UNIVERSE_PRESET", tuple(bundles))
    monkeypatch.setattr(service, "analyze_ticker",
                        lambda ticker, **kw: math_engine.analyze(bundles[ticker]))
    rows = client.get("/api/screen?limit=2&sort=score").json()["items"]
    assert [r["ticker"] for r in rows] == ["FULL", "GAP"]
    assert rows[1]["label"] == "HOLD"
    assert rows[1]["total_score"] is None
    assert rows[1]["quality_score"] is not None
