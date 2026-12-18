"""FastAPI 실시간 서버 — 뮤즈 서버/화면이 호출하는 v3 스크리너 API + 실시간 웹 대시보드.

실행
----
    export PYTHONPATH=src
    uvicorn api_v3.app:app --host 127.0.0.1 --port 8000   # 기본은 로컬 전용
    # 또는 (환경변수·포트 기본값 자동 적용)
    bash scripts/start_server.sh

보안 기본값
----------
* 바인딩 기본값은 ``127.0.0.1`` — 외부 노출은 ``HOST`` 를 명시했을 때만.
* CORS 기본 허용 origin 은 로컬 개발 주소뿐 — 외부 origin 은 ``SCREENER_CORS_ORIGINS`` 명시.
* 쓰기 API(``POST /api/journal``)는 ``SCREENER_WRITE_TOKEN`` 토큰이 일치할 때만 동작하고,
  미설정이면 서버는 읽기 전용(``403 WRITE_READ_ONLY``)이다.

엔드포인트
----------
* ``GET /``                                실시간 웹 대시보드(단일 파일 UI, ``src/api_v3/static/index.html``)
* ``GET /api``                              서비스 정보(버전·엔드포인트 목록)
* ``GET /api/health``                       서버 상태·유니버스 수·Journal 항목 수
* ``GET /api/analyze/{ticker}``             임의 티커 실시간 조회·계산 (``?as_of=YYYY-MM-DD`` 재현)
* ``GET /api/screen?limit=20&sort=score``   프리셋 유니버스 스캔 후 Top N 정렬
* ``GET /api/universe``                     프리셋 유니버스 목록
* ``POST /api/journal``                     판정 스냅샷·반증 조건 고정 저장
* ``GET /api/journal``                      저장 목록 + 현재 분석 대조(drift_check)
* ``GET /api/journal/{entry_id}``           항목 하나 + 대조 결과
* ``GET /api/sources/{ticker}``             SEC 공시 원문(10-K/10-Q) 발췌 인용 (``?as_of=`` 지원)
* ``GET /api/watch/check``                  Journal 종목(또는 요청 티커) 조건 발화 확인(경량)

CORS 는 ``SCREENER_CORS_ORIGINS``(쉼표 구분, 미설정 시 로컬 개발 주소)로 제어한다. 계약은
``docs/api_v3_contract.md``, 배포·환경변수 명세는 ``docs/deploy_v3.md`` 참고.
모든 비율은 소수(0.15 = 15%), 결측은 ``null``.
"""
from __future__ import annotations

import hmac
import json
import logging
import sys
from pathlib import Path
from threading import BoundedSemaphore
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

if __package__ in (None, ""):  # python src/api_v3/app.py 로 직접 실행할 때
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from screener_v3 import cache, config, filing_audit, service  # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"
CASE_CARDS_FILE = Path(config.ROOT) / "out" / "case_cards.json"

logger = logging.getLogger("api_v3")


def log_security_settings() -> list[str]:
    """기동 로그에 보안 기본값·경고를 남긴다(운영자가 로그만 보고도 알 수 있게)."""
    bind = config.server_host()
    cors = config.cors_settings()["allow_origins"]
    protection = config.write_protection()
    logger.info("[security] bind=%s (기본 %s, HOST 로 변경) cors_allow_origins=%s write_mode=%s",
                bind, config.DEFAULT_HOST, cors, protection["mode"])
    warnings = config.security_warnings()
    for warning in warnings:
        logger.warning("[security] %s", warning)
    return warnings


class JournalCreateRequest(BaseModel):
    """POST /api/journal 본문."""

    ticker: str = Field(..., description="판정을 고정할 티커 (예: HD)")
    note: str | None = Field(None, description="판정 사유·메모(선택)")
    custom_disproof: str | list[str] | None = Field(
        None, description="사용자가 직접 적는 반증 조건(문자열 또는 문자열 배열, 선택)")
    as_of: str | None = Field(
        None, description="과거 시점 스냅샷을 고정하려면 YYYY-MM-DD (선택)")
    refresh: bool = Field(False, description="true면 TTL 캐시를 무시하고 원천을 다시 조회")


def create_app() -> FastAPI:
    """CORS 설정을 환경변수에서 읽어 FastAPI 앱을 만든다(테스트가 다시 만들 수 있게 분리)."""
    application = FastAPI(
        title="버핏 철학 v3 실시간 스크리너 API",
        version=config.SCHEMA_VERSION,
        description=(
            "SEC EDGAR XBRL(10-K/10-Q) + Yahoo/미 재무부 공개 시세·금리로 다년 시계열을 계산하는 "
            "버핏 철학 스크리너. 모든 수치는 실제 원천에서 조회하며, 없는 값은 null 입니다. "
            "?as_of=YYYY-MM-DD 로 그 시점에 공시돼 있던 데이터만으로 판정을 재현할 수 있고, "
            "/api/journal 로 판정과 반증 조건을 고정 저장한 뒤 최신 분석과 자동 대조합니다."
            " GET / 는 같은 API 를 호출하는 실시간 웹 대시보드입니다."
        ),
    )

    # CORS: SCREENER_CORS_ORIGINS (쉼표 구분, 기본 로컬 개발 주소) — * 일 때 allow_credentials=False
    application.add_middleware(CORSMiddleware, **config.cors_settings())
    log_security_settings()

    def require_write_access(
        request: Request,
        authorization: str | None = Header(None, description="Bearer <SCREENER_WRITE_TOKEN>"),
        x_screener_write_token: str | None = Header(None, description="SCREENER_WRITE_TOKEN 값"),
    ) -> None:
        """쓰기 API 보호 — 토큰 미설정이면 읽기 전용(403), 불일치·누락이면 401."""
        expected = config.write_token()
        if expected is None:
            raise service.ServiceError(
                "WRITE_READ_ONLY", 403,
                (f"이 서버는 읽기 전용입니다: {config.WRITE_TOKEN_ENV} 가 설정되지 않아 "
                 "상태를 바꾸는 요청(Journal 저장)을 거부합니다."),
                {"env": config.WRITE_TOKEN_ENV, "mode": "read_only",
                 "protected_endpoints": ["POST /api/journal"],
                 "how_to_enable": f"서버 기동 전에 {config.WRITE_TOKEN_ENV}=<토큰> 을 설정하고 "
                                   "Authorization: Bearer <토큰> 헤더로 요청하세요."},
            )
        supplied = ""
        header = (authorization or "").strip()
        if header.lower().startswith("bearer "):
            supplied = header[7:].strip()
        if not supplied:
            supplied = (x_screener_write_token or "").strip()
        if not supplied or not hmac.compare_digest(supplied, expected):
            raise service.ServiceError(
                "WRITE_AUTH_REQUIRED", 401,
                "쓰기 권한 인증이 필요합니다: Authorization: Bearer <토큰> 헤더가 없거나 토큰이 일치하지 않습니다.",
                {"env": config.WRITE_TOKEN_ENV, "accepted_headers": ["Authorization: Bearer <token>",
                                                                      "X-Screener-Write-Token: <token>"],
                 "method": request.method, "path": request.url.path},
            )

    @application.exception_handler(service.ServiceError)
    async def _service_error_handler(_: Request, exc: service.ServiceError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.http_status == 401 else None
        return JSONResponse(status_code=exc.http_status, content=exc.as_body(), headers=headers)

    @application.exception_handler(RequestValidationError)
    async def _validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "INVALID_PARAMETER",
                               "message": "요청 파라미터가 올바르지 않습니다.",
                               "detail": {"errors": exc.errors()}}},
        )

    @application.exception_handler(Exception)
    async def _unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL_ERROR", "message": str(exc), "detail": {}}},
        )

    @application.get("/", include_in_schema=False)
    def root() -> FileResponse:
        """실시간 웹 대시보드 — 이 페이지가 아래 /api/* 를 그대로 호출한다(가짜 데이터 없음)."""
        return FileResponse(INDEX_FILE, media_type="text/html; charset=utf-8")

    @application.get("/api")
    def api_info() -> dict:
        """서비스 정보(이전 ``GET /`` 의 JSON)."""
        return {
            "service": "investment-screen v3 realtime screener",
            "schema_version": config.SCHEMA_VERSION,
            "ui": "/",
            "docs": "/docs",
            "endpoints": ["/api/health", "/api/analyze/{ticker}", "/api/screen", "/api/universe",
                          "/api/journal", "/api/sources/{ticker}", "/api/watch/check", "/api/case-cards"],
            "cors": {"env": config.CORS_ORIGINS_ENV,
                     "allow_origins": config.cors_settings()["allow_origins"],
                     "allow_credentials": False,
                     "allow_methods": list(config.CORS_ALLOW_METHODS),
                     "default_origins": config.local_cors_origins()},
            "security": {
                "bind": {"env": config.HOST_ENV, "default": config.DEFAULT_HOST,
                         "applied": config.server_host()},
                "write_protection": config.write_protection(),
                "edgar_identity": config.sec_identity_status(),
                "warnings": config.security_warnings(),
            },
        }

    @application.get("/api/health")
    def api_health() -> dict:
        """서버 상태, 캐시된 유니버스 수, 마지막 배치 스캔 시각, Journal 항목 수."""
        return service.health()

    @application.get("/api/universe")
    def api_universe() -> dict:
        return {
            "count": len(config.UNIVERSE_PRESET),
            "tickers": list(config.UNIVERSE_PRESET),
            "note": "기본 프리셋(미국 대형 우량주). /api/analyze/{ticker} 는 프리셋 밖 티커도 조회한다.",
        }

    @application.get("/api/analyze/{ticker}")
    def api_analyze(
        ticker: str,
        refresh: bool = Query(False, description="true면 TTL 캐시를 무시하고 원천을 다시 조회"),
        as_of: str | None = Query(
            None, description="YYYY-MM-DD — 그 시점에 공시돼 있던 데이터(filed <= as_of)와 그날 종가로 재현"),
    ) -> dict:
        """임의 티커 실시간 조회·계산 결과 (as_of 시점 재현 + 경량 `sources_summary` 포함)."""
        analysis = service.analyze_ticker(ticker, refresh=refresh, as_of=as_of)
        return service.attach_sources_summary(analysis, as_of=as_of)

    audit_slot = BoundedSemaphore(1)

    @application.get("/api/filing-audit/{ticker}")
    def api_filing_audit(request: Request, ticker: str, generated_at: str = Query(..., max_length=48),
                         as_of: str | None = Query(None, max_length=10)) -> JSONResponse:
        """Compare only the analysis already loaded in this local browser."""
        local = {"127.0.0.1", "::1", "localhost"}
        if (not request.client or request.client.host not in local
                or request.url.hostname not in local or config.server_host() not in local
                or request.headers.get("sec-fetch-site") not in {None, "same-origin", "none"}):
            raise service.ServiceError("AUDIT_LOCAL_ONLY", 403, "원공시 대조는 로컬 실행에서만 지원합니다.")
        if not ticker or len(ticker) > 12 or not all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for c in ticker):
            raise service.ServiceError("INVALID_PARAMETER", 400, "유효하지 않은 티커입니다.")
        cutoff = service._validate_as_of(as_of)
        key = f"analyze_{ticker}" if not cutoff else f"analyze_{ticker}__as_of_{cutoff}"
        analysis, _ = cache.analyze_cache.get_any(key)
        if (not analysis or analysis.get("ticker") != ticker or analysis.get("generated_at") != generated_at
                or analysis.get("formula_version") != config.FORMULA_VERSION
                or analysis.get("schema_version") != config.SCHEMA_VERSION):
            raise service.ServiceError("AUDIT_RELOAD_ANALYSIS", 409, "분석 결과가 바뀌었습니다. 기업 분석을 다시 열어 주세요.")
        if not audit_slot.acquire(blocking=False):
            raise service.ServiceError("AUDIT_BUSY", 429, "다른 공시를 대조 중입니다. 잠시 후 다시 눌러 주세요.")
        try:
            return JSONResponse({"ticker": ticker, "as_of": cutoff, "generated_at": generated_at,
                                 "results": filing_audit.compare(analysis, cutoff)},
                                headers={"Cache-Control": "no-store"})
        finally:
            audit_slot.release()

    @application.get("/api/screen")
    def api_screen(
        limit: int = Query(20, ge=1, le=100, description="반환할 상위 종목 수"),
        sort: str = Query("score", description="score|quality|safety_margin|roic|roe|owner_earnings_yield|ticker"),
        universe: Literal["base", "expanded"] = Query("base", description="base=기본 50, expanded=확장 100"),
        refresh: bool = Query(False, description="true면 스캔 캐시를 무시하고 재스캔"),
    ) -> dict:
        """프리셋 유니버스를 스캔·점수화해 Top N 반환."""
        options = {"tickers": config.UNIVERSE_EXPANDED} if universe == "expanded" else {}
        result = service.screen_universe(limit=limit, sort=sort, refresh=refresh, **options)
        return {**result, "universe_key": universe,
                "additional_tickers": config.UNIVERSE_EXPANSION if universe == "expanded" else ()}

    @application.post("/api/journal", status_code=201, dependencies=[Depends(require_write_access)])
    def api_journal_create(payload: JournalCreateRequest) -> dict[str, Any]:
        """현재(또는 as_of 시점) 판정 스냅샷과 반증 조건을 Journal 에 고정 저장한다.

        쓰기 보호: ``SCREENER_WRITE_TOKEN`` 미설정이면 403 ``WRITE_READ_ONLY``,
        토큰이 있는데 헤더가 없거나 다르면 401 ``WRITE_AUTH_REQUIRED``.
        """
        return service.create_journal_entry(
            payload.ticker, note=payload.note, custom_disproof=payload.custom_disproof,
            refresh=payload.refresh, as_of=payload.as_of)

    @application.get("/api/journal")
    def api_journal_list(
        ticker: str | None = Query(None, description="이 티커의 항목만"),
        refresh: bool = Query(False, description="true면 대조용 현재 분석을 캐시 없이 다시 계산"),
    ) -> dict:
        """저장된 판정 목록 + 각 항목의 현재 분석 대조 결과(drift_check)."""
        return service.list_journal(refresh=refresh, ticker=ticker)

    @application.get("/api/journal/{entry_id}")
    def api_journal_entry(
        entry_id: str,
        refresh: bool = Query(False, description="true면 대조용 현재 분석을 캐시 없이 다시 계산"),
    ) -> dict:
        """Journal 항목 하나 + 현재 분석 대조 결과."""
        return service.get_journal_entry(entry_id, refresh=refresh)

    @application.get("/api/case-cards")
    def api_case_cards() -> dict:
        """2024년 HD·LOW 동결 사례 카드 — 단일 데이터 원본 ``out/case_cards.json`` 원문 그대로.

        화면(판단 기록 > 과거 사례 2024 HD·LOW) 전용 읽기 API 다. 점수·판정·DCF 계산에는 쓰이지 않는다.
        파일이 없으면 404 ``CASE_CARDS_NOT_FOUND`` 를 돌려주고 가짜 데이터를 만들지 않는다.
        """
        if not CASE_CARDS_FILE.is_file():
            raise service.ServiceError(
                "CASE_CARDS_NOT_FOUND", 404,
                "사례 카드 데이터 파일(out/case_cards.json)이 없습니다.",
                {"path": CASE_CARDS_FILE.name},
            )
        return json.loads(CASE_CARDS_FILE.read_text(encoding="utf-8"))

    @application.get("/api/sources/{ticker}")
    def api_sources(
        ticker: str,
        as_of: str | None = Query(
            None, description="YYYY-MM-DD — filingDate <= as_of 인 10-K/10-Q 원문만 인용"),
        refresh: bool = Query(False, description="true면 공시 목록·원문 인용 캐시를 무시하고 다시 만든다"),
    ) -> dict:
        """SEC EDGAR 공시 원문(10-K/10-Q)에서 잘라낸 발췌 인용 — 웹 요약이 아니다(계약 §16)."""
        return service.sources_for(ticker, as_of=as_of, refresh=refresh)

    @application.get("/api/watch/check")
    def api_watch_check(
        tickers: str | None = Query(
            None, description="쉼표로 구분한 티커 목록(없으면 Journal 저장 종목 전체)"),
        price_threshold: float | None = Query(
            None, gt=0, le=1, description="가격 변동 임계치 비율 (0.05 = ±5%, 기본 0.05)"),
        force_drift: bool = Query(
            False, description="true면 새 공시·가격 변동이 없어도 전 종목 drift_check 대조 수행"),
    ) -> dict:
        """조건 발화 워치 — 새 공시/가격 변동/판정 악화가 감지된 종목만 REANALYZE 로 모은다(계약 §17)."""
        return service.watch_check(tickers=tickers, price_threshold=price_threshold,
                                   force_drift=force_drift)

    return application


app = create_app()


def main() -> None:  # pragma: no cover - 실행 편의
    import uvicorn

    uvicorn.run("api_v3.app:app", host=config.server_host(), port=config.server_port(), reload=False)


if __name__ == "__main__":  # pragma: no cover
    main()
