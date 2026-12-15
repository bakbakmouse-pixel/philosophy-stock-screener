"""FastAPI 실시간 서버 — 뮤즈 서버/화면이 호출하는 v3 스크리너 API.

실행
----
    export PYTHONPATH=src
    uvicorn api_v3.app:app --host 0.0.0.0 --port 8000
    # 또는
    python -m api_v3.app

엔드포인트
----------
* ``GET /api/health``                      서버 상태·유니버스 수·마지막 배치 스캔 시각
* ``GET /api/analyze/{ticker}``            임의 티커 실시간 조회·계산 (TTL 캐시, ``?refresh=true``)
* ``GET /api/screen?limit=20&sort=score``  프리셋 유니버스 스캔 후 Top N 정렬
* ``GET /api/universe``                    프리셋 유니버스 목록

계약은 ``docs/api_v3_contract.md`` 참고. 모든 비율은 소수(0.15 = 15%), 결측은 ``null``.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

if __package__ in (None, ""):  # python src/api_v3/app.py 로 직접 실행할 때
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from screener_v3 import config, service  # noqa: E402

app = FastAPI(
    title="버핏 철학 v3 실시간 스크리너 API",
    version=config.SCHEMA_VERSION,
    description=(
        "SEC EDGAR XBRL(10-K/10-Q) + Yahoo/미 재무부 공개 시세·금리로 다년 시계열을 계산하는 "
        "버핏 철학 스크리너. 모든 수치는 실제 원천에서 조회하며, 없는 값은 null 입니다."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.exception_handler(service.ServiceError)
async def _service_error_handler(_: Request, exc: service.ServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.http_status, content=exc.as_body())


@app.exception_handler(RequestValidationError)
async def _validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={"error": {"code": "INVALID_PARAMETER",
                           "message": "요청 파라미터가 올바르지 않습니다.",
                           "detail": {"errors": exc.errors()}}},
    )


@app.exception_handler(Exception)
async def _unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL_ERROR", "message": str(exc), "detail": {}}},
    )


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {
        "service": "investment-screen v3 realtime screener",
        "schema_version": config.SCHEMA_VERSION,
        "docs": "/docs",
        "endpoints": ["/api/health", "/api/analyze/{ticker}", "/api/screen", "/api/universe"],
    }


@app.get("/api/health")
def api_health() -> dict:
    """서버 상태, 캐시된 유니버스 수, 마지막 배치 스캔 시각."""
    return service.health()


@app.get("/api/universe")
def api_universe() -> dict:
    return {
        "count": len(config.UNIVERSE_PRESET),
        "tickers": list(config.UNIVERSE_PRESET),
        "note": "기본 프리셋(미국 대형 우량주). /api/analyze/{ticker} 는 프리셋 밖 티커도 조회한다.",
    }


@app.get("/api/analyze/{ticker}")
def api_analyze(
    ticker: str,
    refresh: bool = Query(False, description="true면 TTL 캐시를 무시하고 원천을 다시 조회"),
) -> dict:
    """임의 티커 실시간 조회·계산 결과."""
    return service.analyze_ticker(ticker, refresh=refresh)


@app.get("/api/screen")
def api_screen(
    limit: int = Query(20, ge=1, le=100, description="반환할 상위 종목 수"),
    sort: str = Query("score", description="score|quality|safety_margin|roic|roe|owner_earnings_yield|ticker"),
    refresh: bool = Query(False, description="true면 스캔 캐시를 무시하고 재스캔"),
) -> dict:
    """프리셋 유니버스를 스캔·점수화해 Top N 반환."""
    return service.screen_universe(limit=limit, sort=sort, refresh=refresh)


def main() -> None:  # pragma: no cover - 실행 편의
    import uvicorn

    uvicorn.run("api_v3.app:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":  # pragma: no cover
    main()
