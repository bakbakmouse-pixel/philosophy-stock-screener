"""v3.3.1 보안 보강 테스트 — 로컬 바인딩·CORS 기본값·쓰기 토큰·EDGAR_IDENTITY 상태·Journal 오류 UI.

네트워크를 쓰지 않는다(가상 번들 + 임시 Journal 경로 + 설정 헬퍼).
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import v3_factories as F
from api_v3.app import INDEX_FILE, app, create_app
from screener_v3 import cache as cache_module
from screener_v3 import config, math_engine, service

WRITE_TOKEN = "test-write-token-0123456789"


# ---------------------------------------------------------------------------
# 준비물 — 가상 번들·임시 Journal (test_v3_journal.py 와 같은 방식)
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
def clean_security_env(tmp_path, monkeypatch):
    """토큰·CORS·HOST 를 테스트마다 비운다(개발 셸의 환경변수에 영향받지 않게)."""
    monkeypatch.setenv(config.JOURNAL_PATH_ENV, str(tmp_path / "journal.json"))
    monkeypatch.delenv(config.WRITE_TOKEN_ENV, raising=False)
    monkeypatch.delenv(config.CORS_ORIGINS_ENV, raising=False)
    monkeypatch.delenv(config.HOST_ENV, raising=False)
    monkeypatch.delenv(config.SEC_UA_ENV, raising=False)


@pytest.fixture()
def stub_analysis(monkeypatch):
    bundle = F.company_bundle()
    monkeypatch.setattr(cache_module, "analyze_cache", _MemoryCache())
    monkeypatch.setattr(cache_module, "screen_cache", _MemoryCache())
    monkeypatch.setattr(service, "cache", cache_module)
    monkeypatch.setattr(service.edgar, "resolve_ticker",
                        lambda ticker, refresh=False: ({"cik": 999999, "title": "Test Fixture Inc."},
                                                       {"api_status": "cached"}))
    monkeypatch.setattr(service.data, "build_company_data",
                        lambda ticker, refresh=False, **kwargs: bundle)
    return math_engine.analyze(bundle)


# ---------------------------------------------------------------------------
# (1) 로컬 바인딩 · 로컬 CORS 기본값
# ---------------------------------------------------------------------------
def test_server_host_defaults_to_loopback(monkeypatch):
    assert config.DEFAULT_HOST == "127.0.0.1"
    monkeypatch.delenv(config.HOST_ENV, raising=False)
    assert config.server_host() == "127.0.0.1"
    monkeypatch.setenv(config.HOST_ENV, "   ")
    assert config.server_host() == "127.0.0.1"
    # 외부 바인딩은 명시했을 때만
    monkeypatch.setenv(config.HOST_ENV, "0.0.0.0")
    assert config.server_host() == "0.0.0.0"


def test_start_script_binds_local_and_sets_no_token_by_default():
    script = (Path(config.ROOT) / "scripts" / "start_server.sh").read_text(encoding="utf-8")
    assert 'HOST="${HOST:-127.0.0.1}"' in script
    assert "0.0.0.0" not in script.split("exec ")[0].replace("HOST=0.0.0.0 bash", "")
    assert config.WRITE_TOKEN_ENV in script
    assert "읽기 전용" in script
    # PORT 유효성 검증(뮤즈 v3.3 지적 4)
    assert "[ \"$PORT\" -lt 1 ]" in script and "exit 2" in script


def test_cors_default_is_local_origins_not_wildcard(monkeypatch):
    monkeypatch.delenv(config.CORS_ORIGINS_ENV, raising=False)
    origins = config.cors_origins()
    assert origins == ["http://127.0.0.1:8000", "http://localhost:8000"]
    assert "*" not in origins
    settings = config.cors_settings()
    assert settings["allow_origins"] == origins
    assert settings["allow_credentials"] is False


def test_cors_default_follows_port(monkeypatch):
    monkeypatch.delenv(config.CORS_ORIGINS_ENV, raising=False)
    monkeypatch.setenv(config.PORT_ENV, "8766")
    assert config.cors_origins() == ["http://127.0.0.1:8766", "http://localhost:8766"]
    assert config.cors_settings()["allow_origins"] == config.cors_origins()


def test_cors_wildcard_only_when_explicitly_requested(monkeypatch):
    monkeypatch.setenv(config.CORS_ORIGINS_ENV, "*")
    assert config.cors_settings()["allow_origins"] == ["*"]
    client = TestClient(create_app())
    response = client.get("/api/universe", headers={"Origin": "https://muse.example"})
    assert response.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in response.headers


def test_cors_default_blocks_external_preflight():
    client = TestClient(create_app())
    external = client.options("/api/analyze/HD",
                              headers={"Origin": "https://evil.example",
                                       "Access-Control-Request-Method": "GET"})
    assert external.status_code == 400
    assert "access-control-allow-origin" not in external.headers
    local = client.options("/api/analyze/HD",
                           headers={"Origin": "http://localhost:8000",
                                    "Access-Control-Request-Method": "GET"})
    assert local.status_code == 200
    assert local.headers["access-control-allow-origin"] == "http://localhost:8000"


# ---------------------------------------------------------------------------
# (2) 쓰기 토큰 인증 — 미설정이면 읽기 전용(403), 불일치 401, 일치 201
# ---------------------------------------------------------------------------
def test_write_token_helper(monkeypatch):
    assert config.write_token() is None
    assert config.write_protection()["mode"] == "read_only"
    assert config.write_protection()["token_configured"] is False
    monkeypatch.setenv(config.WRITE_TOKEN_ENV, "   ")
    assert config.write_token() is None
    monkeypatch.setenv(config.WRITE_TOKEN_ENV, " s3cret-token ")
    assert config.write_token() == "s3cret-token"
    protection = config.write_protection()
    assert protection["mode"] == "token" and protection["token_configured"] is True
    assert "POST /api/journal" in protection["protected_endpoints"]


def test_journal_post_rejected_read_only(stub_analysis):
    """무인증 POST — 기본(토큰 미설정) 서버는 읽기 전용으로 거부한다."""
    client = TestClient(app)
    response = client.post("/api/journal", json={"ticker": "TEST", "note": "무인증"})
    assert response.status_code == 403
    body = response.json()["error"]
    assert body["code"] == "WRITE_READ_ONLY"
    assert "읽기 전용" in body["message"]
    assert body["detail"]["env"] == config.WRITE_TOKEN_ENV
    assert body["detail"]["mode"] == "read_only"
    # 읽기 API 는 그대로 동작한다
    assert client.get("/api/journal").status_code == 200


def test_journal_post_requires_matching_token(stub_analysis, monkeypatch):
    monkeypatch.setenv(config.WRITE_TOKEN_ENV, WRITE_TOKEN)
    client = TestClient(app)

    missing = client.post("/api/journal", json={"ticker": "TEST"})
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "WRITE_AUTH_REQUIRED"
    assert missing.headers["www-authenticate"] == "Bearer"

    wrong = client.post("/api/journal", json={"ticker": "TEST"},
                        headers={"Authorization": "Bearer nope"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "WRITE_AUTH_REQUIRED"

    bearer = client.post("/api/journal", json={"ticker": "TEST", "note": "Bearer"},
                         headers={"Authorization": f"Bearer {WRITE_TOKEN}"})
    assert bearer.status_code == 201
    assert bearer.json()["entry_id"].startswith("jrn_")

    alternate_header = client.post("/api/journal", json={"ticker": "TEST", "note": "X 헤더"},
                                   headers={"X-Screener-Write-Token": WRITE_TOKEN})
    assert alternate_header.status_code == 201


def test_journal_post_with_token_still_validates_body(stub_analysis, monkeypatch):
    """인증을 통과해도 본문 규격 검사(400)는 그대로다 — 기존 계약 유지."""
    monkeypatch.setenv(config.WRITE_TOKEN_ENV, WRITE_TOKEN)
    client = TestClient(app, headers={"Authorization": f"Bearer {WRITE_TOKEN}"})
    response = client.post("/api/journal", json={"note": "티커 없음"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


# ---------------------------------------------------------------------------
# (3) EDGAR_IDENTITY 상태 표기
# ---------------------------------------------------------------------------
def test_edgar_identity_status_missing_default_dummy_configured(monkeypatch):
    monkeypatch.delenv(config.SEC_UA_ENV, raising=False)
    missing = config.sec_identity_status()
    assert missing["status"] == "default"
    assert missing["using_default"] is True
    assert missing["configured"] is False
    assert "identity" not in missing
    assert config.WRITE_TOKEN_ENV != "" and "실제 연락" in missing["warning"]

    monkeypatch.setenv(config.SEC_UA_ENV, "<이름> <이메일>")
    assert config.sec_identity_status()["status"] == "dummy"

    monkeypatch.setenv(config.SEC_UA_ENV, "Research Bot someone@example.com")
    assert config.sec_identity_status()["status"] == "dummy"

    monkeypatch.setenv(config.SEC_UA_ENV, "Junseo Screener junseo@junseo.dev")
    good = config.sec_identity_status()
    assert good["status"] == "configured"
    assert good["configured"] is True
    assert "identity" not in good
    assert config.sec_identity() not in repr(good)
    assert good["warning"] is None


def test_security_warnings_cover_read_only_wildcard_and_external_bind(monkeypatch):
    warnings = config.security_warnings()
    assert any(config.WRITE_TOKEN_ENV in w for w in warnings)      # 읽기 전용
    assert any(config.SEC_UA_ENV in w for w in warnings)           # 기본 식별자

    monkeypatch.setenv(config.WRITE_TOKEN_ENV, WRITE_TOKEN)
    monkeypatch.setenv(config.SEC_UA_ENV, "Ops ops@example.org")   # example.org → dummy
    monkeypatch.setenv(config.CORS_ORIGINS_ENV, "*")
    monkeypatch.setenv(config.HOST_ENV, "0.0.0.0")
    warnings = config.security_warnings()
    assert not any("읽기 전용" in w for w in warnings)
    assert any(config.CORS_ORIGINS_ENV in w for w in warnings)
    assert any("루프백 밖" in w for w in warnings)


def test_health_reports_security_state(monkeypatch):
    monkeypatch.setattr(service.edgar, "load_ticker_index", lambda: ({}, {"api_status": "cached"}))
    health = service.health()
    security = health["security"]
    assert security["bind"]["default"] == "127.0.0.1"
    assert security["bind"]["applied"] == "127.0.0.1"
    assert security["write_protection"]["mode"] == "read_only"
    assert security["edgar_identity"]["status"] == "default"
    assert security["warnings"]
    # 기존 health 필드는 그대로
    assert health["schema_version"] == config.SCHEMA_VERSION
    assert health["formula_version"] == config.FORMULA_VERSION
    assert "journal" in health and "watch" in health


def test_api_info_reports_security_and_cors(monkeypatch):
    monkeypatch.setenv(config.WRITE_TOKEN_ENV, WRITE_TOKEN)
    client = TestClient(create_app())
    body = client.get("/api").json()
    assert body["cors"]["allow_origins"] == ["http://127.0.0.1:8000", "http://localhost:8000"]
    assert body["cors"]["allow_credentials"] is False
    assert body["security"]["write_protection"]["mode"] == "token"
    assert body["security"]["bind"]["applied"] == "127.0.0.1"
    assert body["security"]["edgar_identity"]["status"] == "default"


# ---------------------------------------------------------------------------
# (4) Journal 오류 UI — 토큰 입력란·원인 표시
# ---------------------------------------------------------------------------
def test_dashboard_has_write_token_field_and_error_guidance():
    body = INDEX_FILE.read_text(encoding="utf-8")
    assert 'id="journal-token"' in body
    assert 'type="password"' in body
    assert 'id="journal-write-mode"' in body
    assert "Authorization\" : \"Bearer " in body or 'headers["Authorization"] = "Bearer ' in body
    # 원인별 안내 문구(인증 필요 / 읽기 전용 / 서버 오류)
    assert "인증 필요" in body
    assert "읽기 전용" in body and "WRITE_READ_ONLY" in body
    assert "서버 오류" in body and "SCREENER_JOURNAL_PATH" in body
    assert "WRITE_AUTH_REQUIRED" in body
    # 토큰은 브라우저 저장소에 남기지 않고, 외부 스크립트도 쓰지 않는다
    assert "localStorage" not in body and "sessionStorage" not in body
    assert "<script src=" not in body and "cdn." not in body


def test_dashboard_still_serves_full_html_with_banner():
    client = TestClient(create_app())
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설" in response.text


# ---------------------------------------------------------------------------
# 문서 — 4대 보안 기본값이 deploy_v3.md 에 적혀 있어야 한다
# ---------------------------------------------------------------------------
def test_deploy_doc_documents_security_defaults():
    doc = (Path(config.ROOT) / "docs" / "deploy_v3.md").read_text(encoding="utf-8")
    assert "## 4-3" in doc or "### 4-3" in doc
    for text in (config.WRITE_TOKEN_ENV, "WRITE_READ_ONLY", "WRITE_AUTH_REQUIRED",
                 "Authorization: Bearer", "127.0.0.1", "X-Screener-Write-Token",
                 "읽기 전용"):
        assert text in doc, text
    assert "HOST" in doc
