"""서비스 계층 — API 와 CLI(배치) 가 함께 쓰는 analyze / screen / health.

에러는 HTTP 상태와 고정 코드로 표현한다(뮤즈 #107-8):
    404 TICKER_NOT_FOUND · 422 INSUFFICIENT_DATA · 502 UPSTREAM_FAILED · 400 INVALID_PARAMETER
"""
from __future__ import annotations

import concurrent.futures as futures
import datetime as dt
import json
from typing import Any, Iterable

from . import cache, config, data, edgar, market, math_engine


class ServiceError(Exception):
    """API 로 그대로 전달되는 서비스 오류."""

    def __init__(self, code: str, http_status: int, message: str,
                 detail: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.message = message
        self.detail = detail or {}

    def as_body(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "detail": self.detail}}


SORT_KEYS = {
    "score": lambda row: row.get("total_score"),
    "total_score": lambda row: row.get("total_score"),
    "quality": lambda row: row.get("quality_score"),
    "safety_margin": lambda row: row.get("safety_margin"),
    "roic": lambda row: row.get("roic_mean"),
    "roe": lambda row: row.get("roe_mean"),
    "owner_earnings_yield": lambda row: row.get("owner_earnings_yield"),
    "ticker": lambda row: row.get("ticker"),
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# 단일 종목 분석
# ---------------------------------------------------------------------------
def analyze_ticker(ticker: str, *, refresh: bool = False) -> dict[str, Any]:
    symbol = (ticker or "").strip().upper().replace(".", "-")
    if not symbol or len(symbol) > 12 or not all(ch.isalnum() or ch in "-" for ch in symbol):
        raise ServiceError("INVALID_PARAMETER", 400, f"유효하지 않은 티커 형식: {ticker!r}")

    info, universe_status = edgar.resolve_ticker(symbol)
    if info is None:
        raise ServiceError(
            "TICKER_NOT_FOUND", 404, f"SEC 티커 목록에 없는 티커입니다: {symbol}",
            {"ticker": symbol, "source": "SEC EDGAR company_tickers.json",
             "api_status": universe_status.get("api_status")},
        )

    cache_key = f"analyze_{symbol}"
    if not refresh:
        cached = cache.analyze_cache.get(cache_key, config.TTL_ANALYZE)
        if cached is not None and cached.get("formula_version") == config.FORMULA_VERSION:
            return cached

    company = data.build_company_data(symbol, refresh=refresh)
    sec_status = (company.get("status") or {}).get("sec_companyfacts") or {}
    if not (company.get("financials") or {}).get("years"):
        api_status = sec_status.get("api_status")
        if api_status in ("error", "stale_cache", None):
            raise ServiceError(
                "UPSTREAM_FAILED", 502,
                f"SEC companyfacts 조회에 실패했습니다: {symbol}",
                {"ticker": symbol, "api_status": api_status, "error": sec_status.get("error")},
            )
        raise ServiceError(
            "INSUFFICIENT_DATA", 422,
            f"{symbol} 의 10-K 재무 시계열을 확보하지 못했습니다.",
            {"ticker": symbol, "null_fields": company.get("null_fields")},
        )

    analysis = math_engine.analyze(company)
    if len((analysis.get("financials") or {}).get("years") or []) < 3:
        # 3개 미만이면 평균·추세·CAGR 판정이 성립하지 않는다.
        raise ServiceError(
            "INSUFFICIENT_DATA", 422,
            f"{symbol} 의 회계연도 데이터가 3개 미만이라 스크리닝할 수 없습니다.",
            {"ticker": symbol,
             "annual_years": len((analysis.get("financials") or {}).get("years") or [])},
        )

    cache.analyze_cache.set(cache_key, analysis)
    return analysis


# ---------------------------------------------------------------------------
# 유니버스 스캔
# ---------------------------------------------------------------------------
def _row_from_analysis(analysis: dict[str, Any]) -> dict[str, Any]:
    metrics = analysis.get("metrics") or {}
    verdict = analysis.get("verdict") or {}
    meta = analysis.get("meta") or {}
    return {
        "ticker": analysis.get("ticker"),
        "company_name": analysis.get("company_name"),
        "label": verdict.get("label"),
        "total_score": verdict.get("total_score"),
        "quality_score": verdict.get("quality_score"),
        "valuation_score": verdict.get("valuation_score"),
        "safety_margin": verdict.get("safety_margin"),
        "roic_mean": metrics.get("roic_mean"),
        "roe_mean": metrics.get("roe_mean"),
        "opm_mean": metrics.get("opm_mean"),
        "gpa_mean": metrics.get("gpa_mean"),
        "owner_earnings_yield": metrics.get("owner_earnings_yield"),
        "ev_over_ebit": metrics.get("ev_over_ebit"),
        "price": metrics.get("price"),
        "market_cap": metrics.get("market_cap"),
        "as_of": meta.get("as_of"),
        "balance_sheet_as_of": meta.get("balance_sheet_as_of"),
        "balance_sheet_form": meta.get("balance_sheet_form"),
        "api_status": meta.get("api_status"),
        "reason_codes": verdict.get("reason_codes", []),
        "warnings": verdict.get("warnings", []),
    }


def _sort_rows(rows: list[dict[str, Any]], sort: str) -> list[dict[str, Any]]:
    key = SORT_KEYS[sort]

    def sort_key(row: dict[str, Any]):
        value = key(row)
        if sort == "ticker":
            return (0, str(value or ""))
        # null 은 항상 뒤로
        return (0, -value) if isinstance(value, (int, float)) else (1, 0)

    return sorted(rows, key=sort_key)


def screen_universe(
    *,
    limit: int = 20,
    sort: str = "score",
    refresh: bool = False,
    tickers: Iterable[str] | None = None,
    max_workers: int = 4,
) -> dict[str, Any]:
    if sort not in SORT_KEYS:
        raise ServiceError("INVALID_PARAMETER", 400,
                           f"지원하지 않는 sort 값: {sort}",
                           {"allowed": sorted(SORT_KEYS)})
    if limit < 1 or limit > 100:
        raise ServiceError("INVALID_PARAMETER", 400, "limit 은 1~100 사이여야 합니다.",
                           {"limit": limit})

    universe = [t.upper() for t in (tickers or config.UNIVERSE_PRESET)]
    cache_key = "screen_latest"
    if not refresh:
        cached = cache.screen_cache.get(cache_key, config.TTL_SCREEN)
        if (cached is not None and cached.get("universe") == universe
                and cached.get("formula_version") == config.FORMULA_VERSION):
            rows = cached.get("rows") or []
            return {**cached, "cached": True,
                    "items": _sort_rows(rows, sort)[:limit]}

    rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    def work(symbol: str) -> tuple[str, dict[str, Any] | None, dict[str, Any] | None]:
        try:
            return symbol, analyze_ticker(symbol, refresh=refresh), None
        except ServiceError as exc:
            return symbol, None, {"ticker": symbol, "code": exc.code,
                                  "message": exc.message, "detail": exc.detail}
        except Exception as exc:  # noqa: BLE001
            return symbol, None, {"ticker": symbol, "code": "UPSTREAM_FAILED",
                                  "message": f"{type(exc).__name__}: {exc}", "detail": {}}

    with futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        for symbol, analysis, failure in pool.map(work, universe):
            if analysis is not None:
                rows.append(_row_from_analysis(analysis))
            else:
                failures.append(failure)

    generated_at = _now_iso()
    payload = {
        "generated_at": generated_at,
        "formula_version": config.FORMULA_VERSION,
        "universe": universe,
        "scanned": len(rows),
        "failed": failures,
        "rows": rows,
        "as_of_note": ("손익·현금흐름·다년 비율은 각 기업 최근 회계연도 말(10-K) 기준, "
                       "재무상태표(EV·부채·자기자본)는 최신 분기(10-Q) 잔액 기준, "
                       "가격은 조회 시점의 마지막 체결가 · 모든 비율은 소수(0.15 = 15%)"),
        "disclaimer": config.SCREEN_DISCLAIMER,
    }
    cache.screen_cache.set(cache_key, payload)
    _write_last_batch(payload, sort)

    return {**payload, "cached": False, "items": _sort_rows(rows, sort)[:limit]}


def _write_last_batch(payload: dict[str, Any], sort: str) -> None:
    try:
        config.CACHE_ROOT.mkdir(parents=True, exist_ok=True)
        config.LAST_BATCH_FILE.write_text(json.dumps({
            "last_batch_scan_at": payload["generated_at"],
            "scanned": payload["scanned"],
            "failed": len(payload["failed"]),
            "sort": sort,
            "universe_size": len(payload["universe"]),
        }, ensure_ascii=False), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# 상태
# ---------------------------------------------------------------------------
def health() -> dict[str, Any]:
    index, universe_status = edgar.load_ticker_index()
    last_batch = None
    if config.LAST_BATCH_FILE.exists():
        try:
            last_batch = json.loads(config.LAST_BATCH_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            last_batch = None

    screen_age = cache.screen_cache.age_seconds("screen_latest")
    analyze_files = list(config.ANALYZE_CACHE_DIR.glob("*.json")) if config.ANALYZE_CACHE_DIR.exists() else []
    facts_files = list(config.FACTS_CACHE_DIR.glob("CIK*.json")) if config.FACTS_CACHE_DIR.exists() else []

    return {
        "status": "ok" if index else "degraded",
        "server_time": _now_iso(),
        "schema_version": config.SCHEMA_VERSION,
        "formula_version": config.FORMULA_VERSION,
        "rule_version": config.RULE_VERSION,
        "universe_preset_size": len(config.UNIVERSE_PRESET),
        "universe_index_size": len(index),
        "universe_source": universe_status.get("source") if index else None,
        "universe_api_status": universe_status.get("api_status") if index else "error",
        "last_batch_scan_at": (last_batch or {}).get("last_batch_scan_at"),
        "last_batch": last_batch,
        "screen_cache_age_seconds": round(screen_age, 1) if screen_age is not None else None,
        "analyze_cache_entries": len(analyze_files),
        "companyfacts_cache_entries": len(facts_files),
        "price_cache": list(market._cache.keys()),  # noqa: SLF001 - 상태 확인용
        "data_sources": {
            "financials": "SEC EDGAR XBRL companyfacts (무료 공개 API)",
            "price": "Yahoo Finance chart API v8 (공개 엔드포인트)",
            "risk_free": "Yahoo ^TNX + US Treasury daily yield CSV (교차 확인)",
        },
        "limits": {
            "sec_requests_per_second": config.SEC_MAX_REQUESTS_PER_SECOND,
            "analyze_ttl_seconds": config.TTL_ANALYZE,
            "screen_ttl_seconds": config.TTL_SCREEN,
        },
    }
