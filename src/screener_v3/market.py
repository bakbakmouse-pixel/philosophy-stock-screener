"""시세·무위험수익률 조회 — Yahoo Finance 공개 chart 엔드포인트 + 미 재무부 공개 CSV.

무료 공개 데이터만 쓴다(API 키·결제 없음). 값이 없으면 ``None`` + 사유.
10년물은 두 원천(Yahoo ``^TNX``, 미 재무부 일별 국채금리 CSV)을 교차 확인하고,
두 값이 5bp 넘게 벌어지면 ``cross_check.agrees = false`` 로 남긴다.
"""
from __future__ import annotations

import datetime as dt
import gzip
import json
import threading
import time
import urllib.request
from typing import Any

from . import config

KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc


def now_iso() -> str:
    return dt.datetime.now(UTC).isoformat(timespec="seconds")


class MarketError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# 메모리 TTL 캐시 (시세는 짧게)
# ---------------------------------------------------------------------------
_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def _cache_get(key: str, ttl: int) -> dict[str, Any] | None:
    with _cache_lock:
        hit = _cache.get(key)
        if hit and (time.time() - hit[0]) < ttl:
            return hit[1]
    return None


def _cache_set(key: str, value: dict[str, Any]) -> None:
    with _cache_lock:
        _cache[key] = (time.time(), value)


def _http_get(url: str, timeout: int = 25, attempts: int = 3) -> bytes:
    headers = {
        "User-Agent": config.MARKET_USER_AGENT,
        "Accept": "application/json, text/csv, */*",
        "Accept-Encoding": "gzip, deflate",
    }
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return raw
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise MarketError(f"{type(last).__name__}: {last}")


# ---------------------------------------------------------------------------
# 시세
# ---------------------------------------------------------------------------
def _parse_yahoo_chart(payload: dict[str, Any]) -> dict[str, Any]:
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise MarketError(f"yahoo chart error: {chart['error']}")
    results = chart.get("result") or []
    if not results:
        raise MarketError("yahoo chart: empty result")
    res = results[0]
    meta = res.get("meta") or {}
    quotes = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quotes.get("close") or []
    timestamps = res.get("timestamp") or []

    last_close = None
    last_close_ts = None
    for ts, close in zip(reversed(timestamps), reversed(closes)):
        if close is not None:
            last_close = float(close)
            last_close_ts = int(ts)
            break

    price = meta.get("regularMarketPrice")
    price = float(price) if price is not None else last_close
    market_time = meta.get("regularMarketTime") or last_close_ts
    as_of = (dt.datetime.fromtimestamp(market_time, UTC).isoformat(timespec="seconds")
             if market_time else None)
    return {
        "price": price,
        "last_close": last_close,
        "currency": meta.get("currency"),
        "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
        "market_time": as_of,
        "regular_market_price": float(meta["regularMarketPrice"]) if meta.get("regularMarketPrice") is not None else None,
        "previous_close": meta.get("chartPreviousClose"),
    }


def fetch_price(symbol: str, *, refresh: bool = False) -> dict[str, Any]:
    """마지막 체결가(또는 종가). 실패 시 price=None."""
    symbol = symbol.upper()
    key = f"price:{symbol}"
    if not refresh:
        hit = _cache_get(key, config.TTL_PRICE)
        if hit is not None:
            return {**hit, "api_status": "cached"}

    url = config.YAHOO_CHART_URL.format(
        symbol=urllib.request.quote(symbol, safe="^"),
        range=config.YAHOO_QUOTE_RANGE, interval=config.YAHOO_QUOTE_INTERVAL,
    )
    observed_at = now_iso()
    try:
        payload = json.loads(_http_get(url).decode("utf-8", "replace"))
        parsed = _parse_yahoo_chart(payload)
    except Exception as exc:  # noqa: BLE001
        result = {
            "symbol": symbol, "price": None, "currency": None, "as_of": None,
            "api_status": "error", "is_delayed": False, "delay_note": None,
            "source": "Yahoo Finance chart API v8", "source_url": url,
            "observed_at": observed_at, "error": str(exc),
        }
        _cache_set(key, result)
        return result

    as_of = parsed["market_time"]
    is_delayed = True
    delay_note = "장 마감 후 종가 또는 지연 시세"
    if as_of:
        age = (dt.datetime.now(UTC) - dt.datetime.fromisoformat(as_of)).total_seconds()
        if age <= config.DELAY_THRESHOLD_SEC:
            is_delayed = False
            delay_note = "Yahoo 공개 엔드포인트 · 거래소 정책에 따라 최대 15분 지연될 수 있음"
        else:
            delay_note = f"마지막 체결 {_human_age(age)} 전 — 실시간 호가 아님"
    result = {
        "symbol": symbol,
        "price": round(parsed["price"], 4) if parsed["price"] is not None else None,
        "last_close": round(parsed["last_close"], 4) if parsed["last_close"] is not None else None,
        "previous_close": parsed.get("previous_close"),
        "currency": parsed["currency"],
        "exchange": parsed["exchange"],
        "as_of": as_of,
        "api_status": "ok",
        "is_delayed": is_delayed,
        "delay_note": delay_note,
        "source": "Yahoo Finance chart API v8 (query1.finance.yahoo.com)",
        "source_url": url,
        "observed_at": observed_at,
        "error": None,
    }
    _cache_set(key, result)
    return result


def fetch_splits(symbol: str, *, refresh: bool = False) -> dict[str, Any]:
    """Yahoo 분할 이벤트(최근 10년). 주식수 시계열을 현재 기준으로 환산할 때 쓴다."""
    symbol = symbol.upper()
    key = f"splits:{symbol}"
    if not refresh:
        hit = _cache_get(key, config.TTL_SPLITS)
        if hit is not None:
            return hit
    url = config.YAHOO_SPLITS_URL.format(symbol=urllib.request.quote(symbol, safe="^"))
    observed_at = now_iso()
    try:
        payload = json.loads(_http_get(url).decode("utf-8", "replace"))
        res = ((payload.get("chart") or {}).get("result") or [{}])[0]
        raw = ((res.get("events") or {}).get("splits") or {})
        splits = []
        for item in raw.values():
            numerator, denominator = item.get("numerator"), item.get("denominator")
            if not numerator or not denominator:
                continue
            stamp = item.get("date")
            if stamp is None:
                continue
            splits.append({
                "date": dt.datetime.fromtimestamp(int(stamp), UTC).date().isoformat(),
                "numerator": float(numerator),
                "denominator": float(denominator),
                "ratio": float(numerator) / float(denominator),
                "label": item.get("splitRatio"),
            })
        splits.sort(key=lambda s: s["date"])
        result = {"splits": splits, "api_status": "ok",
                  "source": "Yahoo Finance chart API v8 (events=splits)", "source_url": url,
                  "observed_at": observed_at, "error": None}
    except Exception as exc:  # noqa: BLE001
        result = {"splits": [], "api_status": "error",
                  "source": "Yahoo Finance chart API v8 (events=splits)", "source_url": url,
                  "observed_at": observed_at, "error": str(exc)}
    _cache_set(key, result)
    return result


def _human_age(seconds: float) -> str:
    if seconds < 3600:
        return f"{int(seconds // 60)}분"
    if seconds < 86400:
        return f"{seconds / 3600:.1f}시간"
    return f"{seconds / 86400:.1f}일"


# ---------------------------------------------------------------------------
# 미 10년물 국채금리
# ---------------------------------------------------------------------------
def _treasury_csv_10y(refresh: bool = False) -> dict[str, Any]:
    """미 재무부 일별 국채금리(공개 CSV)의 최신 10년물 값."""
    key = "treasury:10y"
    if not refresh:
        hit = _cache_get(key, config.TTL_TREASURY)
        if hit is not None:
            return hit
    observed_at = now_iso()
    year = dt.datetime.now(UTC).year
    urls = [config.TREASURY_YIELD_CSV_URL.format(year=year)]
    if dt.datetime.now(UTC).month == 1:
        urls.append(config.TREASURY_YIELD_CSV_URL.format(year=year - 1))
    last_error = None
    for url in urls:
        try:
            text = _http_get(url).decode("utf-8", "replace")
            rows = [line.split(",") for line in text.strip().splitlines() if line.strip()]
            if not rows:
                continue
            header = [h.strip().strip('"') for h in rows[0]]
            if "10 Yr" not in header:
                continue
            idx = header.index("10 Yr")
            dated: list[tuple[dt.date, float]] = []
            for row in rows[1:]:
                try:
                    date = dt.datetime.strptime(row[0].strip().strip('"'), "%m/%d/%Y").date()
                    value = float(row[idx])
                except (ValueError, IndexError):
                    continue
                dated.append((date, value))
            if not dated:
                continue
            latest_date, latest_quoted = max(dated)
            result = {
                "value": latest_quoted / 100.0,   # 계약 단위: 비율은 소수(0.0486)
                "date": latest_date.isoformat(),
                "api_status": "ok",
                "source": "US Treasury daily treasury yield curve rates (CSV)",
                "source_url": url,
                "observed_at": observed_at,
                "error": None,
            }
            _cache_set(key, result)
            return result
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    result = {"value": None, "date": None, "api_status": "error",
              "source": "US Treasury daily treasury yield curve rates (CSV)",
              "source_url": urls[0], "observed_at": observed_at, "error": str(last_error)}
    _cache_set(key, result)
    return result


def fetch_risk_free(*, refresh: bool = False) -> dict[str, Any]:
    """10년물 무위험수익률. Yahoo ^TNX(공시 단위 %)를 **소수 비율**로 변환해 돌려준다."""
    key = "riskfree:10y"
    if not refresh:
        hit = _cache_get(key, config.TTL_PRICE)
        if hit is not None:
            return {**hit, "api_status": "cached"}

    quote = fetch_price(config.RISK_FREE_SYMBOL, refresh=refresh)
    treasury = _treasury_csv_10y(refresh=refresh)
    observed_at = now_iso()

    yahoo_quoted = quote.get("price")          # % 단위 (예: 4.859)
    treasury_value = treasury.get("value")     # 이미 소수 (0.0486)
    yahoo_value = yahoo_quoted / 100.0 if yahoo_quoted is not None else None
    value = yahoo_value if yahoo_value is not None else treasury_value
    warnings: list[str] = []
    cross_check: dict[str, Any] = {
        "source": treasury.get("source"),
        "source_url": treasury.get("source_url"),
        "date": treasury.get("date"),
        "value": treasury_value,
        "agrees": None,
        "diff_bp": None,
    }
    if yahoo_value is not None and treasury_value is not None:
        diff_bp = abs(yahoo_value - treasury_value) * 10000.0
        cross_check["diff_bp"] = round(diff_bp, 2)
        cross_check["agrees"] = diff_bp <= 5.0
        if diff_bp > 5.0:
            warnings.append(
                f"10년물 두 원천 불일치: Yahoo {yahoo_value * 100:.3f}% vs "
                f"재무부 {treasury_value * 100:.3f}%")

    basis = ("Yahoo ^TNX (Cboe 10년물 금리 지수, 원천 단위 %→소수 변환)" if yahoo_value is not None
             else ("US Treasury CSV (원천 단위 %→소수 변환)" if treasury_value is not None else None))
    result = {
        "symbol": config.RISK_FREE_SYMBOL,
        "value": round(value, 6) if value is not None else None,
        "value_basis": basis,
        "as_of": quote.get("as_of") if yahoo_value is not None else treasury.get("date"),
        "api_status": "ok" if value is not None else "error",
        "is_delayed": bool(quote.get("is_delayed")) if yahoo_value is not None else True,
        "source": "Yahoo Finance chart API v8 (^TNX) + US Treasury CSV",
        "source_url": quote.get("source_url"),
        "observed_at": observed_at,
        "cross_check": cross_check,
        "warnings": warnings,
        "error": quote.get("error") if value is None else None,
    }
    _cache_set(key, result)
    return result
