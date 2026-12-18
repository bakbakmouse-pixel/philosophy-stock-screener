"""v3.3 배포·UI 계약 테스트 — CORS 환경변수, GET / 대시보드, 환경변수 기본값.

네트워크를 쓰지 않는다(대시보드 HTML·CORS 프리플라이트·설정 헬퍼만 확인).
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api_v3.app import INDEX_FILE, STATIC_DIR, create_app
from screener_v3 import config

BANNER = "가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


# ---------------------------------------------------------------------------
# 1. 실시간 웹 대시보드 (GET /)
# ---------------------------------------------------------------------------
def test_root_serves_dashboard_html(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    # 5단계 화면 개편(0단계 AM-01·AM-09): 전역 고정 배너를 없애고 면책 원문을
    # 도움말 > 계산 규칙으로 옮겼다. 문구 자체는 그대로 보존한다.
    assert BANNER in body
    # PC 좌측 고정 메뉴 + 모바일 접는 메뉴(같은 항목·순서)와 sticky 상단 헤더
    assert 'id="nav-group-discover"' in body and 'id="menu-toggle"' in body
    assert "position: sticky" in body
    assert 'id="fixed-banner"' not in body


def test_dashboard_points_at_real_api_endpoints_only(client):
    body = client.get("/").text
    for endpoint in ("/api/screen", "/api/analyze/", "/api/journal", "/api/sources/", "/api/watch/check"):
        assert endpoint in body, endpoint
    # 가짜 데이터·난수 생성 없이 서버 응답만 그린다
    assert "Math.random" not in body
    assert "localStorage" not in body
    # 단일 파일 UI (외부 번들·CDN 스크립트 없음)
    assert "<script src=" not in body
    assert "cdn." not in body


def test_dashboard_static_files_exist():
    assert STATIC_DIR.is_dir()
    assert INDEX_FILE.is_file()
    assert INDEX_FILE.name == "index.html"


def test_api_root_moved_to_api_info(client):
    body = client.get("/api").json()
    assert body["service"].startswith("investment-screen")
    assert body["ui"] == "/"
    assert body["schema_version"] == config.SCHEMA_VERSION
    assert "/api/screen" in body["endpoints"]
    assert body["cors"]["allow_credentials"] is False


# ---------------------------------------------------------------------------
# 2. CORS — 기본값은 로컬 개발 주소만(자격증명 없음), 지정 시 허용 목록
#    (v3.3.1 보안 보강: 기본 `*` 를 로컬 origin 으로 바꿨다)
# ---------------------------------------------------------------------------
def test_cors_default_allows_local_origin_only(client):
    local = client.options(
        "/api/analyze/HD",
        headers={
            "Origin": "http://127.0.0.1:8000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert local.status_code == 200
    assert local.headers["access-control-allow-origin"] == "http://127.0.0.1:8000"
    assert "access-control-allow-credentials" not in local.headers
    allow_methods = local.headers["access-control-allow-methods"]
    for method in ("GET", "POST", "OPTIONS"):
        assert method in allow_methods
    assert "content-type" in local.headers["access-control-allow-headers"].lower()

    # 외부 origin 은 기본값에서 허용되지 않는다(프리플라이트 400)
    external = client.options(
        "/api/analyze/HD",
        headers={"Origin": "https://muse.example", "Access-Control-Request-Method": "GET"},
    )
    assert external.status_code == 400
    assert "access-control-allow-origin" not in external.headers


def test_cors_simple_request_gets_headers(client):
    response = client.get("/api/universe", headers={"Origin": "http://localhost:8000"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:8000"
    assert response.headers["vary"] == "Origin"


# ---------------------------------------------------------------------------
def test_cors_explicit_origin_list_from_env(monkeypatch):
    monkeypatch.setenv(config.CORS_ORIGINS_ENV, "https://muse.example, https://app.example")
    restricted = TestClient(create_app())

    allowed = restricted.get("/api/universe", headers={"Origin": "https://app.example"})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "https://app.example"
    assert allowed.headers["vary"] == "Origin"

    other = restricted.get("/api/universe", headers={"Origin": "https://evil.example"})
    assert other.status_code == 200
    assert "access-control-allow-origin" not in other.headers


def test_cors_settings_helper(monkeypatch):
    monkeypatch.delenv(config.CORS_ORIGINS_ENV, raising=False)
    monkeypatch.delenv(config.PORT_ENV, raising=False)
    local = config.cors_settings()
    assert local["allow_origins"] == ["http://127.0.0.1:8000", "http://localhost:8000"]
    assert local["allow_origins"] == config.local_cors_origins()
    assert "*" not in local["allow_origins"]
    assert local["allow_credentials"] is False
    assert list(local["allow_methods"]) == ["GET", "POST", "OPTIONS"]
    assert "Content-Type" in local["allow_headers"]

    monkeypatch.setenv(config.CORS_ORIGINS_ENV, " https://muse.example ,, https://a.example ")
    listed = config.cors_settings()
    assert listed["allow_origins"] == ["https://muse.example", "https://a.example"]
    assert listed["allow_credentials"] is False

    monkeypatch.setenv(config.CORS_ORIGINS_ENV, "   ")
    assert config.cors_settings()["allow_origins"] == config.local_cors_origins()


# ---------------------------------------------------------------------------
# 3. 환경변수 기본값 (docs/deploy_v3.md 명세)
# ---------------------------------------------------------------------------
def test_cache_dir_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv(config.CACHE_DIR_ENV, str(tmp_path))
    assert config.cache_root() == tmp_path
    monkeypatch.setenv(config.CACHE_DIR_ENV, "   ")
    assert config.cache_root() == Path(config.ROOT) / "data" / "v3" / "cache"


def test_server_port_env(monkeypatch):
    monkeypatch.setenv(config.PORT_ENV, "9123")
    assert config.server_port() == 9123
    monkeypatch.setenv(config.PORT_ENV, "not-a-port")
    assert config.server_port() == config.DEFAULT_PORT
    monkeypatch.setenv(config.PORT_ENV, "70000")
    assert config.server_port() == config.DEFAULT_PORT
    monkeypatch.delenv(config.PORT_ENV, raising=False)
    assert config.server_port() == 8000


def test_journal_path_env_still_honored(monkeypatch, tmp_path):
    from screener_v3 import journal

    target = tmp_path / "journal.json"
    monkeypatch.setenv(config.JOURNAL_PATH_ENV, str(target))
    assert journal.journal_path() == target


def test_deploy_doc_covers_four_questions():
    doc = (Path(config.ROOT) / "docs" / "deploy_v3.md").read_text(encoding="utf-8")
    for text in ("서버 구동", config.CORS_ORIGINS_ENV, config.CACHE_DIR_ENV, config.JOURNAL_PATH_ENV,
                 config.SEC_UA_ENV, "PORT", "/api/screen", "/api/analyze/{ticker}", "/api/journal",
                 "/api/watch/check", "/api/sources/{ticker}"):
        assert text in doc, text


def test_deploy_doc_explains_cors_default_and_restriction():
    """뮤즈 #155 · v3.3.1: CORS 기본값이 로컬 주소인 이유와 공개 배포 전 제한 방법이 문서에 있어야 한다."""
    doc = (Path(config.ROOT) / "docs" / "deploy_v3.md").read_text(encoding="utf-8")
    # 4-1: 기본값이 로컬 주소인 이유
    assert "### 4-1. 왜 기본값이 로컬 주소인가" in doc
    assert "http://127.0.0.1:" in doc and "http://localhost:" in doc
    assert config.DEFAULT_CORS_ORIGINS in doc or "http://127.0.0.1:<PORT>" in doc
    assert "브라우저" in doc and "쿠키" in doc
    # 4-2: 운영 환경 제한 방법
    assert "### 4-2. 공개 배포 전 운영 환경에서의 제한 방법" in doc
    assert 'SCREENER_CORS_ORIGINS="https://muse.example,https://screener.example"' in doc
    assert config.WRITE_TOKEN_ENV in doc
    assert "읽기 전용" in doc
    assert "재기동" in doc


def test_deploy_doc_lists_env_required_and_unset_behavior():
    """뮤즈 #156-1 · v3.3.1: 환경변수별 필수/선택 여부와 미설정 시 동작이 적혀 있어야 한다."""
    doc = (Path(config.ROOT) / "docs" / "deploy_v3.md").read_text(encoding="utf-8")
    assert "미설정 시 동작" in doc
    assert "필수 항목은 없다" in doc
    for name in ("PYTHONPATH", "EDGAR_IDENTITY", "SCREENER_JOURNAL_PATH",
                 "SCREENER_CACHE_DIR", "SCREENER_CORS_ORIGINS", "PORT", "HOST",
                 config.WRITE_TOKEN_ENV):
        assert name in doc, name
    # 실패 동작이 명시된 곳
    assert "ModuleNotFoundError" in doc                 # PYTHONPATH 미설정 → 기동 실패
    assert "500 INTERNAL_ERROR" in doc                  # Journal 경로 쓰기 불가
    assert "조용히 건너뛴다" in doc                       # 캐시 쓰기 실패
    assert "DEFAULT_SEC_IDENTITY" in doc                # SEC 식별자 기본값


def test_deploy_doc_has_ui_api_verification_order():
    """뮤즈 #156-2: GET / UI 가 실제 API 에 붙었는지 확인하는 순서가 있어야 한다."""
    doc = (Path(config.ROOT) / "docs" / "deploy_v3.md").read_text(encoding="utf-8")
    assert "## 7. `GET /` 통합 UI ↔ 실제 API 연결 검증 순서" in doc
    assert "run_v3_3_live_check.sh" in doc
    assert "run_v3_3_ui_render_check.js" in doc
    for step in ("text/html", "scanned: 50", "api/analyze/HD", "api/sources/HD",
                 "POST /api/journal", "api/watch/check?force_drift=true", "Network"):
        assert step in doc, step


@pytest.mark.parametrize("env_name, expected", [
    (config.CORS_ORIGINS_ENV, ["http://127.0.0.1:8000", "http://localhost:8000"]),
    (config.CACHE_DIR_ENV, None),
])
def test_documented_defaults_match_code(monkeypatch, env_name, expected):
    """문서에 적은 기본값이 코드 기본값과 어긋나지 않는지(문서-코드 동기)."""
    monkeypatch.delenv(env_name, raising=False)
    monkeypatch.delenv(config.PORT_ENV, raising=False)
    if env_name == config.CORS_ORIGINS_ENV:
        assert config.cors_origins() == expected
    else:
        assert config.cache_root() == Path(config.ROOT) / "data" / "v3" / "cache"
