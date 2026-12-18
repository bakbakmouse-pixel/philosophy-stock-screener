from collections import Counter

import pytest
from fastapi.testclient import TestClient

from api_v3.app import create_app
from screener_v3 import cache, config, service


@pytest.fixture
def scanner(monkeypatch, tmp_path):
    calls = []
    failing = set()
    monkeypatch.setattr(cache, "screen_cache", cache.DiskCache(tmp_path / "screen"))
    monkeypatch.setattr(service, "_write_last_batch", lambda *args: None)

    def analyze(ticker, **kwargs):
        calls.append(ticker)
        if ticker in failing:
            raise service.ServiceError("UPSTREAM_FAILED", 502, "fixture")
        label = "PASS" if ticker == config.UNIVERSE_EXPANSION[-1] else "HOLD"
        return {"ticker": ticker, "company_name": ticker, "generated_at": "2026-12-18T04:55:00+00:00",
                "verdict": {"label": label, "hold_category": "evidence" if label == "HOLD" else None}}
    monkeypatch.setattr(service, "analyze_ticker", analyze)
    return TestClient(create_app()), calls, failing


def test_universe_partition():
    base, added = config.UNIVERSE_PRESET, config.UNIVERSE_EXPANSION
    assert len(set(base)) == len(set(added)) == 50
    assert not set(base) & set(added)
    assert config.UNIVERSE_EXPANDED == base + added


def test_default_and_expanded_scan_are_separate_even_with_same_limit(scanner):
    client, calls, failing = scanner
    failing.add(config.UNIVERSE_EXPANSION[0])
    base = client.get("/api/screen?limit=20&sort=ticker").json()
    assert base["universe_key"] == "base"
    assert len(base["items"]) == 20 and base["scanned"] == 50
    assert Counter(calls) == Counter(config.UNIVERSE_PRESET)
    calls.clear()
    ext = client.get("/api/screen?universe=expanded&limit=20&sort=ticker").json()
    assert ext["universe_key"] == "expanded"
    assert ext["scanned"] == 99 and len(ext["items"]) == 20
    assert ext["additional_tickers"] == list(config.UNIVERSE_EXPANSION)
    assert [r["ticker"] for r in ext["failed"]] == list(failing)
    assert Counter(calls) == Counter(config.UNIVERSE_EXPANDED)
    assert base["cache_key"] != ext["cache_key"]
    calls.clear()
    full = client.get("/api/screen?universe=expanded&limit=100&sort=ticker").json()
    assert not calls and len(full["items"]) == 99
    assert Counter(row["label"] for row in full["items"]) == {"PASS": 1, "HOLD": 98}
    assert Counter(row["hold_category"] for row in full["items"]) == {None: 1, "evidence": 98}
    # A successful expanded scan does not masquerade as the default preset.
    assert client.get("/api/screen?limit=100").json()["scanned"] == 50


def test_expanded_all_failed_never_reuses_base(scanner):
    client, _, failing = scanner
    assert client.get("/api/screen").json()["scanned"] == 50
    failing.update(config.UNIVERSE_EXPANDED)
    ext = client.get("/api/screen?universe=expanded&limit=100").json()
    assert ext["scanned"] == 0 and ext["items"] == []
    assert len(ext["failed"]) == 100
    assert client.get("/api/screen?universe=unknown").status_code == 400
