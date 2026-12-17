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
def _finite_float(value: Any) -> float | None:
    """숫자로 읽히는 유한값만 돌려준다(그 외 None)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _unix_stamp(value: Any) -> int | None:
    """양의 정수 UNIX 시각만 돌려준다(0·음수·비숫자는 시각 없음)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        stamp = int(value)
    except (TypeError, ValueError):
        return None
    return stamp if stamp > 0 else None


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

    # 가격과 시각은 **같은 출처의 짝**으로만 쓴다. 한쪽이 없으면 다른 쪽 값을 빌려 짝을 맞추지 않는다.
    #   (1) regularMarketPrice + regularMarketTime  → 그 쌍(체결 시세)
    #   (2) regularMarketPrice 만                   → 가격만 쓰고 시각은 미확인(None), 일봉 시각 차용 금지
    #   (3) regularMarketPrice 없음 → 마지막 일봉 종가 + **그 일봉의 timestamp**만(regularMarketTime 차용 금지)
    # 일별 봉(timestamp=세션 시작 09:30 ET)을 "09:30 체결"로 읽히게 두지 않는다.
    # 굳이 시각을 보고 추측하지 않고, 어떤 입력을 썼는지(is_daily_close·bar_interval)를 남긴다.
    quote_price = _finite_float(meta.get("regularMarketPrice"))
    quote_time = _unix_stamp(meta.get("regularMarketTime"))
    if quote_price is not None:
        price = quote_price
        market_time = quote_time          # 시각이 없으면 None 그대로(미확인)
        from_daily_bar = False
    elif last_close is not None:
        price = last_close
        market_time = last_close_ts       # 그 일봉의 시각만 쓴다
        from_daily_bar = True
    else:
        price = None
        market_time = None
        from_daily_bar = False
    as_of = (dt.datetime.fromtimestamp(market_time, UTC).isoformat(timespec="seconds")
             if market_time else None)
    return {
        "price": price,
        "last_close": last_close,
        "currency": meta.get("currency"),
        "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
        "market_time": as_of,
        "regular_market_price": quote_price,
        "previous_close": meta.get("chartPreviousClose"),
        "is_daily_close": bool(from_daily_bar),
        "bar_interval": (config.YAHOO_QUOTE_INTERVAL if from_daily_bar else None),
    }


def fetch_price(symbol: str, *, refresh: bool = False,
                as_of: str | None = None) -> dict[str, Any]:
    """마지막 체결가(또는 종가). 실패 시 price=None.

    ``as_of``(YYYY-MM-DD)를 주면 **그 날짜(휴장일이면 직전 거래일)의 종가**를 쓴다.
    과거 판정을 재현할 때 오늘 시세를 섞지 않기 위해서다(가격 시간축 고정).
    """
    if as_of:
        return fetch_price_on(symbol, as_of, refresh=refresh)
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
            "is_daily_close": None, "bar_interval": None,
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
    else:
        # 원천이 체결 시각을 주지 않은 경우 — 조회 시각으로도, 일봉 시각으로도 대체하지 않는다.
        delay_note = ("원천이 체결 시각(regularMarketTime)을 주지 않음 — "
                      "가격만 확인, 가격 시각 미확인(조회 시각으로 대체하지 않음)")
    result = {
        "symbol": symbol,
        "price": round(parsed["price"], 4) if parsed["price"] is not None else None,
        "last_close": round(parsed["last_close"], 4) if parsed["last_close"] is not None else None,
        "previous_close": parsed.get("previous_close"),
        "currency": parsed["currency"],
        "exchange": parsed["exchange"],
        "as_of": as_of,
        # 이 결과가 일별 봉 종가인지, 실제 체결 시세(지연 호가)인지 입력이 밝힌다.
        "is_daily_close": bool(parsed.get("is_daily_close")),
        "bar_interval": parsed.get("bar_interval"),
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


def fetch_price_on(symbol: str, as_of: str, *, refresh: bool = False) -> dict[str, Any]:
    """`as_of` 날짜의 종가(그 날 휴장이면 직전 거래일 종가). 과거 재현 전용.

    Yahoo chart 를 ``period1/period2`` 구간으로 요청해 일별 종가를 받고,
    **as_of 이후 날짜는 버린다**(미래 시세 누수 방지). 받은 종가의 날짜를
    ``as_of`` 와 분리해 ``basis`` 에 남긴다.
    """
    symbol = symbol.upper()
    key = f"price_on:{symbol}:{as_of}"
    if not refresh:
        hit = _cache_get(key, config.TTL_PRICE)
        if hit is not None:
            return {**hit, "api_status": "cached"}

    end = dt.date.fromisoformat(as_of)
    start = end - dt.timedelta(days=config.YAHOO_HISTORY_LOOKBACK_DAYS)
    period1 = int(dt.datetime.combine(start, dt.time(0, 0), UTC).timestamp())
    period2 = int(dt.datetime.combine(end + dt.timedelta(days=1), dt.time(0, 0), UTC).timestamp())
    url = config.YAHOO_HISTORY_URL.format(
        symbol=urllib.request.quote(symbol, safe="^"), period1=period1, period2=period2)
    observed_at = now_iso()

    def failed(error: str) -> dict[str, Any]:
        result = {
            "symbol": symbol, "price": None, "currency": None, "as_of": None,
            "api_status": "error", "is_delayed": False, "delay_note": None,
            "quote_date": None, "basis": "historical_close_unavailable",
            "is_daily_close": True, "bar_interval": config.YAHOO_HISTORY_INTERVAL,
            "requested_as_of": as_of,
            "source": "Yahoo Finance chart API v8 (period1/period2)", "source_url": url,
            "observed_at": observed_at, "error": error,
        }
        _cache_set(key, result)
        return result

    try:
        payload = json.loads(_http_get(url).decode("utf-8", "replace"))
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
        picked: tuple[int, float] | None = None
        for ts, close in zip(timestamps, closes):
            if close is None:
                continue
            day = dt.datetime.fromtimestamp(int(ts), UTC).date()
            if day > end:
                continue          # as_of 이후 시세는 쓰지 않는다
            if picked is None or int(ts) > picked[0]:
                picked = (int(ts), float(close))
        if picked is None:
            return failed(f"no close on or before {as_of} in requested window")
        stamp, close = picked
        quote_date = dt.datetime.fromtimestamp(stamp, UTC).date().isoformat()
        result = {
            "symbol": symbol,
            "price": round(close, 4),
            "last_close": round(close, 4),
            "previous_close": meta.get("chartPreviousClose"),
            "currency": meta.get("currency"),
            "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
            "as_of": dt.datetime.fromtimestamp(stamp, UTC).isoformat(timespec="seconds"),
            "quote_date": quote_date,
            "api_status": "ok",
            "is_delayed": True,
            "delay_note": (f"as_of {as_of} 시점 종가" if quote_date == as_of
                           else f"as_of {as_of} 는 휴장일 — 직전 거래일 {quote_date} 종가"),
            "basis": "historical_close_on_or_before_as_of",
            "is_daily_close": True,
            "bar_interval": config.YAHOO_HISTORY_INTERVAL,
            "requested_as_of": as_of,
            "source": "Yahoo Finance chart API v8 (period1/period2 일별 종가)",
            "source_url": url,
            "observed_at": observed_at,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001
        return failed(str(exc))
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
def _treasury_csv_10y(refresh: bool = False, as_of: str | None = None) -> dict[str, Any]:
    """미 재무부 일별 국채금리(공개 CSV)의 10년물 값.

    ``as_of`` 가 있으면 **그 날짜 이전(당일 포함) 마지막 고시값**을 쓴다(과거 재현).
    """
    key = f"treasury:10y:{as_of or 'latest'}"
    if not refresh:
        hit = _cache_get(key, config.TTL_TREASURY)
        if hit is not None:
            return hit
    observed_at = now_iso()
    cutoff = as_of
    anchor = dt.date.fromisoformat(as_of) if as_of else dt.datetime.now(UTC).date()
    urls = [config.TREASURY_YIELD_CSV_URL.format(year=anchor.year)]
    if cutoff:
        # 연초·휴장이면 전년도 마지막 고시를 봐야 하므로 한 해 더 받아 둔다.
        urls.append(config.TREASURY_YIELD_CSV_URL.format(year=anchor.year - 1))
    elif dt.datetime.now(UTC).month == 1:
        urls.append(config.TREASURY_YIELD_CSV_URL.format(year=anchor.year - 1))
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
                if cutoff and date.isoformat() > cutoff:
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


def fetch_risk_free(*, refresh: bool = False, as_of: str | None = None) -> dict[str, Any]:
    """10년물 무위험수익률. Yahoo ^TNX(공시 단위 %)를 **소수 비율**로 변환해 돌려준다.

    ``as_of`` 를 주면 그 날짜의 10년물(금리 CSV 는 당일 포함 이전 고시, ^TNX 는 종가)을 쓴다.
    """
    key = f"riskfree:10y:{as_of or 'latest'}"
    if not refresh:
        hit = _cache_get(key, config.TTL_PRICE)
        if hit is not None:
            return {**hit, "api_status": "cached"}

    quote = fetch_price(config.RISK_FREE_SYMBOL, refresh=refresh, as_of=as_of)
    treasury = _treasury_csv_10y(refresh=refresh, as_of=as_of)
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
        "quote_date": quote.get("quote_date") or treasury.get("date"),
        "requested_as_of": as_of,
        "is_historical": bool(as_of),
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
