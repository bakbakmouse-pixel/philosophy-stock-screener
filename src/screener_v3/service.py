"""서비스 계층 — API 와 CLI(배치) 가 함께 쓰는 analyze / screen / health.

에러는 HTTP 상태와 고정 코드로 표현한다(뮤즈 #107-8):
    404 TICKER_NOT_FOUND · 422 INSUFFICIENT_DATA · 502 UPSTREAM_FAILED · 400 INVALID_PARAMETER
"""
from __future__ import annotations

import concurrent.futures as futures
import datetime as dt
import hashlib
import json
from typing import Any, Iterable

from . import cache, config, data, edgar, freshness, journal, market, math_engine, sources, watch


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


def _validate_as_of(as_of: str | None) -> str | None:
    """as_of(YYYY-MM-DD) 형식·범위 검사. 문제가 있으면 ServiceError(400)."""
    if as_of is None or not str(as_of).strip():
        return None
    value = str(as_of).strip()
    if len(value) != 10 or value[4] != "-" or value[7] != "-":
        raise ServiceError("INVALID_PARAMETER", 400,
                           f"as_of 는 YYYY-MM-DD 형식이어야 합니다: {as_of!r}",
                           {"as_of": value, "expected": "YYYY-MM-DD"})
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        raise ServiceError("INVALID_PARAMETER", 400,
                           f"as_of 는 YYYY-MM-DD 형식이어야 합니다: {as_of!r}",
                           {"as_of": value, "expected": "YYYY-MM-DD"}) from None
    today = dt.datetime.now(dt.timezone.utc).date()
    if parsed > today:
        raise ServiceError("INVALID_PARAMETER", 400,
                           "as_of 는 오늘 이후 날짜일 수 없습니다(미래 재현 금지).",
                           {"as_of": value, "today": today.isoformat()})
    if parsed.isoformat() < config.AS_OF_MIN_DATE:
        raise ServiceError("INVALID_PARAMETER", 400,
                           f"as_of 는 {config.AS_OF_MIN_DATE} 이후여야 합니다.",
                           {"as_of": value, "min": config.AS_OF_MIN_DATE})
    return parsed.isoformat()


def _with_compute_state(analysis: dict[str, Any], *, hit: bool, age: float | None,
                        ttl: int, kind: str, recompute_failed: bool = False,
                        error: str | None = None,
                        now: dt.datetime | None = None) -> dict[str, Any]:
    """캐시 응답 표시를 붙인다 — **원래 generated_at 은 그대로 둔다**(새로 계산한 것으로 꾸미지 않는다).

    4단계: 캐시 적중은 ``cached``·``cache``·``freshness.compute`` 로만 구분하고,
    TTL 경과 후 재계산까지 실패하면 그 사실(``recompute_failed``)을 남겨 ``계산 결과 오래됨``
    배지를 그리게 한다. 점수·판정 필드는 손대지 않는다.
    4단계 보수: 캐시에 들어 있던 **옛 stale/TTL 판정을 그대로 쓰지 않는다.**
    가격 거래 시각·공시 시각·계산 시각은 그대로 두고, TTL 만료·거래일 기준 최신성은
    이번 요청 시점(``now``)으로 다시 계산한다(``freshness.retime``).
    """
    stamp = now or freshness.now_dt()
    expired = bool(age is not None and ttl > 0 and age > ttl)
    cache_info = {"kind": "analyze_cache" if kind == "analyze" else "screen_cache",
                  "hit": hit, "age_seconds": round(age, 1) if age is not None else None,
                  "ttl_seconds": ttl, "expired": expired,
                  "recompute_failed": recompute_failed}
    if error:
        cache_info["recompute_error"] = error
    block = freshness.retime(analysis.get("freshness"), now=stamp)
    compute = freshness.compute_freshness(analysis.get("generated_at"), now=stamp,
                                          ttl_seconds=ttl, kind=kind, cache=cache_info)
    block["compute"] = compute
    block.setdefault("schema", freshness.FRESHNESS_SCHEMA)
    return {**analysis, "cached": hit, "cache": cache_info, "freshness": block}


# ---------------------------------------------------------------------------
# 단일 종목 분석
# ---------------------------------------------------------------------------
def analyze_ticker(ticker: str, *, refresh: bool = False,
                   as_of: str | None = None) -> dict[str, Any]:
    """티커 하나의 분석. ``as_of`` 를 주면 그 시점에 공시돼 있던 데이터만 쓴다.

    반환값은 순수한 분석 본문이다. 화면용 경량 ``sources_summary``(계약 §16-3)는 API 계층이
    ``attach_sources_summary`` 로 덧붙인다(스캔처럼 종목이 많은 경로는 공시 목록을 건드리지 않는다).
    """
    symbol = (ticker or "").strip().upper().replace(".", "-")
    if not symbol or len(symbol) > 12 or not all(ch.isalnum() or ch in "-" for ch in symbol):
        raise ServiceError("INVALID_PARAMETER", 400, f"유효하지 않은 티커 형식: {ticker!r}")
    as_of = _validate_as_of(as_of)

    info, universe_status = edgar.resolve_ticker(symbol)
    if info is None:
        raise ServiceError(
            "TICKER_NOT_FOUND", 404, f"SEC 티커 목록에 없는 티커입니다: {symbol}",
            {"ticker": symbol, "source": "SEC EDGAR company_tickers.json",
             "api_status": universe_status.get("api_status")},
        )

    cache_key = f"analyze_{symbol}" if not as_of else f"analyze_{symbol}__as_of_{as_of}"
    if not refresh:
        cached = cache.analyze_cache.get(cache_key, config.TTL_ANALYZE)
        if (cached is not None and cached.get("formula_version") == config.FORMULA_VERSION
                and cached.get("schema_version") == config.SCHEMA_VERSION):
            # 캐시 적중: 원래 generated_at 유지 + `캐시` 표시(TTL 은 기존 TTL_ANALYZE).
            return _with_compute_state(
                cached, hit=True, age=freshness.age_seconds(cached.get("generated_at")),
                ttl=config.TTL_ANALYZE, kind="analyze")

    try:
        analysis = _compute_analysis(symbol, refresh=refresh, as_of=as_of)
    except ServiceError as exc:
        # TTL 경과 후 **재계산 실패** — 예전 결과가 있으면 `계산 결과 오래됨`으로 표시해 돌려준다.
        if exc.code == "UPSTREAM_FAILED":
            getter = getattr(cache.analyze_cache, "get_any", None)
            stale, age = getter(cache_key) if getter else (None, None)
            if (stale is not None
                    and stale.get("formula_version") == config.FORMULA_VERSION
                    and stale.get("schema_version") == config.SCHEMA_VERSION):
                return _with_compute_state(
                    stale, hit=True, age=age, ttl=config.TTL_ANALYZE, kind="analyze",
                    recompute_failed=True, error=f"{exc.code}: {exc.message}")
        raise
    cache.analyze_cache.set(cache_key, analysis)
    return analysis


def attach_sources_summary(analysis: dict[str, Any], *, as_of: str | None = None) -> dict[str, Any]:
    """분석 응답에 경량 ``sources_summary`` 를 붙인다(실패해도 분석 응답은 그대로).

    최신 10-K/10-Q 접수번호·SEC URL 은 공시 목록(submissions, 6시간 캐시)으로 채우고,
    인용 건수는 ``/api/sources`` 로 발췌를 이미 만들어 둔 경우에만 채운다(아니면 ``null``).
    """
    symbol, cik = analysis.get("ticker"), analysis.get("cik")
    if not symbol or not cik:
        return analysis
    requested = as_of or ((analysis.get("meta") or {}).get("as_of_mode") or {}).get("requested")
    try:
        summary = sources.summary_for(symbol, int(cik), as_of=requested)
    except Exception as exc:  # noqa: BLE001 - 공시 요약 실패가 분석을 막지 않는다
        summary = {"sources_endpoint": f"/api/sources/{symbol}", "as_of": requested,
                   "latest_10k": None, "latest_10q": None, "citation_count": None,
                   "verified_count": None, "not_evaluable_count": None,
                   "citations_status": "error", "submissions_api_status": "error",
                   "submissions_fetched_at": None, "submissions_observed_at": None,
                   "submissions_ttl_seconds": config.TTL_SUBMISSIONS,
                   "note": f"공시 요약 생성 실패: {type(exc).__name__}: {exc}"}
    return {**analysis, "sources_summary": summary,
            "freshness": _with_submissions_freshness(analysis.get("freshness"), summary)}


def _with_submissions_freshness(block: dict[str, Any] | None,
                                summary: dict[str, Any]) -> dict[str, Any]:
    """분석 응답의 ``freshness.filings`` 에 submissions(6시간 TTL) 캐시 상태를 더한다.

    companyfacts(7일)와 submissions(6시간)는 TTL 이 다르므로 **따로** 표시한다.
    오래됨(``공시 캐시 오래됨``)은 TTL 경과 후 재조회 실패(``stale_cache``)에만 붙는다.
    """
    merged = dict(block or {})
    filings = dict(merged.get("filings") or {})
    status = {"api_status": summary.get("submissions_api_status"),
              "observed_at": summary.get("submissions_observed_at"),
              "fetched_at": summary.get("submissions_fetched_at")}
    filings["submissions"] = freshness.filing_cache_freshness(
        status, config.TTL_SUBMISSIONS, label="submissions")
    items = list(filings.get("items") or [])
    for slot in ("latest_10k", "latest_10q"):
        filing = summary.get(slot) or {}
        if not filing.get("accession"):
            continue
        items.append({
            "form": filing.get("form"),
            "accn": filing.get("accession"),
            "period_end": filing.get("report_date"),
            "filed": filing.get("filing_date"),
            "period_display": filing.get("period_display")
                              or freshness.period_display(filing.get("report_date")),
            "filed_display": filing.get("filed_display")
                             or freshness.filed_display(filing.get("filing_date")),
            "source_display": freshness.filing_text(filing.get("report_date"),
                                                    filing.get("filing_date"),
                                                    filing.get("form"),
                                                    filing.get("accession")),
            "slot": slot,
        })
    filings["items"] = items
    merged["filings"] = filings
    return merged


def _compute_analysis(symbol: str, *, refresh: bool,
                      as_of: str | None) -> dict[str, Any]:
    """원천 조회 → 판정까지 계산(캐시 저장 전 단계)."""
    company = data.build_company_data(symbol, refresh=refresh, as_of=as_of)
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
            (f"{symbol} 의 10-K 재무 시계열을 확보하지 못했습니다." if not as_of else
             f"{symbol} 은 as_of={as_of} 시점에 공시된 10-K 재무 시계열이 없습니다."),
            {"ticker": symbol, "as_of": as_of, "null_fields": company.get("null_fields")},
        )

    analysis = math_engine.analyze(company)
    if len((analysis.get("financials") or {}).get("years") or []) < 3:
        # 3개 미만이면 평균·추세·CAGR 판정이 성립하지 않는다.
        raise ServiceError(
            "INSUFFICIENT_DATA", 422,
            f"{symbol} 의 회계연도 데이터가 3개 미만이라 스크리닝할 수 없습니다.",
            {"ticker": symbol, "as_of": as_of,
             "annual_years": len((analysis.get("financials") or {}).get("years") or [])},
        )
    return analysis


# ---------------------------------------------------------------------------
# 유니버스 스캔
# ---------------------------------------------------------------------------
def _compact_lineage(entries: Any, limit: int = 4) -> list[dict[str, Any]]:
    """스캔 행에 싣는 축약 출처 — 최신 기간 순 상위 몇 건만(전체는 `/api/analyze`)."""
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)][:limit]


def _row_from_analysis(analysis: dict[str, Any]) -> dict[str, Any]:
    metrics = analysis.get("metrics") or {}
    verdict = analysis.get("verdict") or {}
    meta = analysis.get("meta") or {}
    lineage = analysis.get("source_lineage") or {}
    valuation_lineage = (analysis.get("valuation") or {}).get("source_lineage") or {}

    def pick(key: str) -> list[dict[str, Any]]:
        return _compact_lineage(lineage.get(key) or valuation_lineage.get(key))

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
        "market_cap_reason": (analysis.get("valuation") or {}).get("market_cap_reason"),
        "missing_core_inputs": verdict.get("missing_core_inputs", []),
        "core_input_coverage": (verdict.get("core_inputs") or {}).get("coverage"),
        "as_of": meta.get("as_of"),
        "balance_sheet_as_of": meta.get("balance_sheet_as_of"),
        "balance_sheet_form": meta.get("balance_sheet_form"),
        "api_status": meta.get("api_status"),
        # 4단계: 순위표 행에도 세 시각(가격 거래 시각·공시·계산)과 항목별 배지를 싣는다.
        "generated_at": analysis.get("generated_at"),
        "price_as_of": (analysis.get("market") or {}).get("price_as_of"),
        "price_is_delayed": (analysis.get("market") or {}).get("price_is_delayed"),
        "filed_latest": ((analysis.get("freshness") or {}).get("filings") or {}).get("items") or [],
        "freshness": freshness.compact(analysis.get("freshness")),
        # 행의 stale/TTL 판정을 읽는 시점에 다시 계산할 수 있게 원본 시각·상태만 따로 보관한다.
        "freshness_inputs": freshness.extract_inputs(analysis.get("freshness")),
        "reason_codes": verdict.get("reason_codes", []),
        # 2단계: HOLD 를 근거 부족 / 가정 민감도로 나눠 보여 준다.
        "hold_category": verdict.get("hold_category"),
        "hold_category_label": verdict.get("hold_category_label"),
        "hold_reasons": verdict.get("hold_reasons"),
        "warnings": verdict.get("warnings", []),
        "source_lineage": {
            "total_score": pick("total_score"),
            "quality_score": pick("quality_score"),
            "valuation_score": pick("valuation_score"),
            "safety_margin": pick("safety_margin"),
            "roic_mean": pick("roic_mean"),
            "owner_earnings_yield": pick("owner_earnings_yield"),
            "price": pick("price"),
        },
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


def _normalized_universe(tickers: Iterable[str] | None) -> list[str]:
    """종목군 정규화 — 대문자·공백 제거·중복 제거, **순서는 입력 그대로**."""
    out: list[str] = []
    seen: set[str] = set()
    for ticker in tickers or ():
        symbol = str(ticker).strip().upper()
        if symbol and symbol not in seen:
            seen.add(symbol)
            out.append(symbol)
    return out


def _screen_cache_key(universe: list[str], *,
                      as_of: str | None = None) -> str:
    """종목군·파라미터별 캐시 키 — 다른 종목군의 결과를 절대 섞지 않는다.

    기본 프리셋은 기존 키(``screen_latest``)를 그대로 쓸고, 그 밖의 종목군은
    정규화된 티커 순서의 SHA1 앞 16자리를 붙인다(``as_of`` 도 키에 포함).
    """
    preset = _normalized_universe(config.UNIVERSE_PRESET)
    universe = _normalized_universe(universe)
    if universe == preset:
        base = "screen_latest"
    else:
        digest = hashlib.sha1("|".join(universe).encode("utf-8")).hexdigest()[:16]  # noqa: S324 - 키 식별용
        base = f"screen_{digest}"
    return base if not as_of else f"{base}__as_of_{as_of}"


def _screen_cache_compatible(payload: dict[str, Any] | None, *, universe: list[str],
                             cache_key: str, as_of: str | None = None) -> bool:
    """저장된 스캔 결과를 이번 요청에 써도 되는지 — 종목군·파라미터·수식 버전 검증."""
    if not payload:
        return False
    if payload.get("universe") != universe:
        return False
    if payload.get("formula_version") != config.FORMULA_VERSION:
        return False
    if payload.get("schema_version") not in (None, config.SCHEMA_VERSION):
        return False
    if payload.get("cache_key") not in (None, cache_key):
        return False
    if (payload.get("as_of") or None) != (as_of or None):
        return False
    return True


def _retime_rows(rows: Iterable[dict[str, Any]], now: dt.datetime) -> list[dict[str, Any]]:
    """캐시된 행의 freshness(가격 stale·TTL)를 **지금 시점** 기준으로 다시 판정한다(원본 시각 불변)."""
    return [{**row, "freshness": freshness.row_freshness(row, now)} for row in rows or []]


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

    universe = _normalized_universe(tickers or config.UNIVERSE_PRESET)
    as_of = None                      # 스캔은 as_of 재현을 받지 않는다(호환 검증용으로만 둔다)
    cache_key = _screen_cache_key(universe, as_of=as_of)
    stamp = freshness.now_dt()
    if not refresh:
        cached = cache.screen_cache.get(cache_key, config.TTL_SCREEN)
        if _screen_cache_compatible(cached, universe=universe, cache_key=cache_key, as_of=as_of):
            rows = _retime_rows(cached.get("rows") or [], stamp)
            # 30분 캐시 적중 — 원래 generated_at 유지 + `캐시` 표시
            return _with_compute_state(
                {**cached, "rows": rows, "items": _sort_rows(rows, sort)[:limit]},
                hit=True, age=freshness.age_seconds(cached.get("generated_at")),
                ttl=config.TTL_SCREEN, kind="screen", now=stamp)
    # TTL 경과 후 재스캔이 전부 실패했을 때 돌려줄 **예전 결과**를 덥어쓰기 전에 보관한다.
    getter = getattr(cache.screen_cache, "get_any", None)
    previous, previous_age = getter(cache_key) if getter else (None, None)
    if not _screen_cache_compatible(previous, universe=universe, cache_key=cache_key, as_of=as_of):
        previous, previous_age = None, None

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
        "schema_version": config.SCHEMA_VERSION,
        "cache_key": cache_key,
        "as_of": as_of,
        "universe": universe,
        "scanned": len(rows),
        "failed": failures,
        "rows": rows,
        "as_of_note": ("손익·현금흐름·다년 비율은 각 기업 최근 회계연도 말(10-K) 기준, "
                       "재무상태표(EV·부채·자기자본)는 최신 분기(10-Q) 잔액 기준, "
                       "가격은 조회 시점의 마지막 체결가 · 모든 비율은 소수(0.15 = 15%)"),
        "disclaimer": config.SCREEN_DISCLAIMER,
        "freshness": {"schema": freshness.FRESHNESS_SCHEMA,
                      "compute": freshness.compute_freshness(generated_at, ttl_seconds=config.TTL_SCREEN,
                                                             kind="screen")},
    }
    if not rows and previous and previous.get("rows"):
        # 30분 TTL 경과 후 재스캔이 **전부 실패** → 같은 종목군·같은 파라미터의 예전 결과만
        # `계산 결과 오래됨`으로 돌려준다(다른 종목군 캐시·빈 결과를 새 스캔처럼 쓰지 않는다).
        previous_rows = _retime_rows(previous.get("rows") or [], stamp)
        return _with_compute_state(
            {**previous, "failed": failures, "rows": previous_rows,
             "items": _sort_rows(previous_rows, sort)[:limit]},
            hit=True, age=previous_age, ttl=config.TTL_SCREEN, kind="screen",
            recompute_failed=True, error=f"ROWS_FAILED: 재스캔 {len(failures)}건 실패", now=stamp)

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
# 투자 Journal — 판정 고정 저장 · 자동 대조
# ---------------------------------------------------------------------------
def create_journal_entry(
    ticker: str,
    *,
    note: str | None = None,
    custom_disproof: Any = None,
    refresh: bool = False,
    as_of: str | None = None,
) -> dict[str, Any]:
    """현재(또는 as_of 시점) 분석 스냅샷과 반증 조건을 Journal 에 저장한다.

    ``as_of`` 로 과거 스냅샷을 고정했다면 응답의 ``drift_check`` 는 **최신 분석과 대조한 결과**다
    (그래야 "그때 판정 → 지금 무엇이 달라졌나"가 바로 보인다).
    """
    analysis = analyze_ticker(ticker, refresh=refresh, as_of=as_of)
    entry = journal.create_entry(analysis, note=note or None, custom_disproof=custom_disproof)
    if not as_of:
        return {**entry, "drift_check": journal.drift_check(entry, analysis)}
    return {**entry, "drift_check": _drift_for(entry, refresh=False)}


def _drift_for(entry: dict[str, Any], *, refresh: bool = False) -> dict[str, Any]:
    """저장 항목 하나를 현재 분석과 대조한다(실패는 unknown 으로 남긴다)."""
    try:
        analysis = analyze_ticker(entry.get("ticker"), refresh=refresh)
    except ServiceError as exc:
        return journal.unknown_drift(f"{exc.code}: {exc.message}")
    except Exception as exc:  # noqa: BLE001
        return journal.unknown_drift(f"{type(exc).__name__}: {exc}")
    return journal.drift_check(entry, analysis)


def list_journal(*, refresh: bool = False, ticker: str | None = None) -> dict[str, Any]:
    """저장 목록 + 항목별 현재 대조 결과(``drift_check``)."""
    symbol = (ticker or "").strip().upper() or None
    items = [e for e in journal.entries()
             if symbol is None or str(e.get("ticker")).upper() == symbol]
    items.sort(key=lambda e: (e.get("created_at") or "", e.get("entry_id") or ""), reverse=True)
    rows = [{**entry, "drift_check": _drift_for(entry, refresh=refresh)} for entry in items]
    counts = {status: sum(1 for row in rows if row["drift_check"].get("status") == status)
              for status in (journal.DRIFT_INTACT, journal.DRIFT_WARNING,
                             journal.DRIFT_DISPROVED, "unknown")}
    return {
        "generated_at": _now_iso(),
        "journal_path": journal.display_path(),
        "journal_schema": journal.JOURNAL_SCHEMA,
        "count": len(rows),
        "filter": {"ticker": symbol},
        "drift_summary": counts,
        "drift_status_enum": [journal.DRIFT_INTACT, journal.DRIFT_WARNING,
                              journal.DRIFT_DISPROVED, "unknown"],
        "entries": rows,
    }


def get_journal_entry(entry_id: str, *, refresh: bool = False) -> dict[str, Any]:
    entry = journal.get_entry(entry_id)
    if entry is None:
        raise ServiceError("JOURNAL_ENTRY_NOT_FOUND", 404,
                           f"Journal 에 없는 entry_id 입니다: {entry_id}",
                           {"entry_id": entry_id, "journal_path": journal.display_path()})
    return {**entry, "drift_check": _drift_for(entry, refresh=refresh)}


# ---------------------------------------------------------------------------
# Source 원문 인용 (§16)
# ---------------------------------------------------------------------------
def _symbol(ticker: str) -> str:
    symbol = (ticker or "").strip().upper().replace(".", "-")
    if not symbol or len(symbol) > 12 or not all(ch.isalnum() or ch in "-" for ch in symbol):
        raise ServiceError("INVALID_PARAMETER", 400, f"유효하지 않은 티커 형식: {ticker!r}")
    return symbol


def _resolve(symbol: str) -> dict[str, Any]:
    info, universe_status = edgar.resolve_ticker(symbol)
    if info is None:
        raise ServiceError(
            "TICKER_NOT_FOUND", 404, f"SEC 티커 목록에 없는 티커입니다: {symbol}",
            {"ticker": symbol, "source": "SEC EDGAR company_tickers.json",
             "api_status": universe_status.get("api_status")},
        )
    return info


def sources_for(ticker: str, *, as_of: str | None = None, refresh: bool = False) -> dict[str, Any]:
    """``GET /api/sources/{ticker}`` — SEC 공시 원문 발췌(§16).

    공시 목록 자체를 받지 못하면 502 ``UPSTREAM_FAILED``, 받았지만 일부 섹션·문서를 못 찾으면
    200 + ``api_status: "partial"`` + ``status: "NOT_EVALUABLE"`` 인용(가짜 발췌 없음).
    """
    symbol = _symbol(ticker)
    as_of = _validate_as_of(as_of)
    info = _resolve(symbol)
    cik = edgar.filing_cik_at(symbol, info["cik"], as_of)
    envelope = sources.build_sources(symbol, cik, info.get("title") if cik == info["cik"] else None,
                                     as_of=as_of, refresh=refresh)
    submissions_status = envelope["submissions"] or {}
    if envelope["api_status"] == "error" and not envelope["citations"]:
        raise ServiceError(
            "UPSTREAM_FAILED", 502,
            f"SEC 공시 목록/원문을 확보하지 못했습니다: {symbol}",
            {"ticker": symbol, "as_of": as_of,
             "api_status": submissions_status.get("api_status"),
             "error": submissions_status.get("error"),
             "null_fields": envelope.get("null_fields")},
        )
    return envelope


# ---------------------------------------------------------------------------
# 조건 발화 워치 (§17)
# ---------------------------------------------------------------------------
def watch_check(*, tickers: Any = None, price_threshold: Any = None,
                force_drift: bool = False) -> dict[str, Any]:
    """``GET /api/watch/check`` — Journal 종목(또는 요청 티커)의 조건 발화 확인(§17)."""
    requested: list[str] | None = None
    if tickers is not None:
        raw = tickers if isinstance(tickers, (list, tuple)) else str(tickers).split(",")
        requested = [_symbol(str(t)) for t in raw if str(t).strip()]
    try:
        return watch.check_watch(tickers=requested, price_threshold=price_threshold,
                                 force_drift=force_drift)
    except ValueError as exc:  # 임계치 검증 실패
        raise ServiceError("INVALID_PARAMETER", 400, str(exc),
                           {"price_threshold": price_threshold,
                            "expected": "0 < price_threshold <= 1 (0.05 = ±5%)"}) from None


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
        "journal": {"path": journal.display_path(),
                    "entries": len(journal.entries()),
                    "schema_version": journal.JOURNAL_SCHEMA},
        "sources": {
            "filings_cached": (len(list(config.SOURCES_FILINGS_DIR.glob("*.citations.json")))
                               if config.SOURCES_FILINGS_DIR.exists() else 0),
            "extract_version": config.SOURCE_EXTRACT_VERSION,
        },
        "watch": {
            "endpoint": "/api/watch/check",
            "price_threshold_default": config.WATCH_PRICE_THRESHOLD,
            "trigger_codes": list(config.WATCH_TRIGGER_CODES),
            "journal_targets": len({str(e.get("ticker")).upper() for e in journal.entries()}),
        },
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
        # v3.3.1 보안 상태 — UI·운영자가 health 응답만 보고 보호 모드와 경고를 알 수 있다.
        "security": {
            "bind": {"env": config.HOST_ENV, "default": config.DEFAULT_HOST,
                     "applied": config.server_host()},
            "cors_allow_origins": config.cors_settings()["allow_origins"],
            "write_protection": config.write_protection(),
            "edgar_identity": config.sec_identity_status(),
            "warnings": config.security_warnings(),
        },
    }
