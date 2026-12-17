"""4단계 Dot 지적 4건 회귀 테스트.

Dot 이 `a6e86c4` 기준으로 지적한 네 가지를 고정 입력으로 확인한다.

  1. 거래소 달력 — 실제 휴장·조기폐장(13:00 ET), '직전 종가'라는 문구만으로 휴장 처리 금지,
     실제 09:30 체결 시세와 일별 봉(종가) 구분, 달력이 답하지 못하면 미확인
  2. 캐시 — 원본 세 시각은 그대로, stale/TTL 판정만 요청 시점(now) 기준으로 재계산
  3. 스캔 — 모든 종목 실패 시 폴백은 **같은 종목군·같은 파라미터** 캐시만
  4. 재현 스크립트 — ZIP + 기본 옵션에서 풀어 둔 입력을 지우지 않음

입력은 전부 **가상 고정 입력**(TEST_FIXTURE)이며 실제 시세·공시가 아니다.
"""
from __future__ import annotations

import copy
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import v3_factories as F
import test_stage4_freshness as T4
from screener_v3 import config, data, edgar, freshness, market, math_engine, service
from screener_v3 import cache as cache_module

UTC = dt.timezone.utc
ET = ZoneInfo("America/New_York")

# 공식 NYSE Group 일정(2023-11-10 보도자료, 2024·2025·2026 휴장·조기폐장).
# 2025-01-09 는 연간 일정표가 아니라 별도 보도자료(2024-12-30)로 발표된 임시 휴장이라 따로 둔다.
OFFICIAL_HOLIDAYS = {
    2024: ["2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27",
           "2024-06-19", "2024-07-04", "2024-09-02", "2024-11-28", "2024-12-25"],
    2025: ["2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
           "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25"],
    2026: ["2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
           "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25"],
}
OFFICIAL_EARLY_CLOSES = {
    "2024-07-03", "2024-11-29", "2024-12-24",
    "2025-07-03", "2025-11-28", "2025-12-24",
    "2026-11-27", "2026-12-24",
}
AD_HOC_CLOSURES = {"2025-01-09"}      # 카터 전 대통령 국가추도일


# ---------------------------------------------------------------------------
# 고정 입력
# ---------------------------------------------------------------------------
def fixed_bundle(*, price_as_of: str | None, observed_at: str,
                 exchange: str | None = None, is_daily_close: bool | None = None,
                 bar_interval: str | None = None, basis: str | None = None,
                 note: str = "TEST_FIXTURE — 가상 시세(실제 시세 아님)",
                 sec_api_status: str = "cached",
                 sec_fetched_at: str = "2026-12-17T00:00:00+00:00",
                 price: float | None = 100.0) -> dict:
    bundle = F.company_bundle()
    bundle["ticker"] = "TEST"
    bundle["status"]["market_price"].update({
        "api_status": "ok" if price is not None else "error",
        "observed_at": observed_at, "as_of": price_as_of, "quote_date": None,
        "is_delayed": True, "note": note, "exchange": exchange,
        "is_daily_close": is_daily_close, "bar_interval": bar_interval, "basis": basis,
    })
    bundle["status"]["sec_companyfacts"].update({
        "api_status": sec_api_status, "observed_at": observed_at,
        "fetched_at": sec_fetched_at, "error": None})
    bundle["status"]["risk_free_10y"].update({
        "api_status": "ok", "observed_at": observed_at,
        "as_of": "2026-12-16", "quote_date": "2026-12-16", "is_delayed": True})
    bundle["market"].update({"price": price, "price_as_of": price_as_of,
                             "price_is_delayed": True})
    return bundle


def block_for(bundle: dict, *, now: dt.datetime) -> dict:
    generated = (now - dt.timedelta(minutes=5)).astimezone(UTC).isoformat(timespec="seconds")
    return freshness.build_freshness(bundle, generated, now=now,
                                     meta_is_delayed=True, filings=[])


def et(*args: int) -> dt.datetime:
    return dt.datetime(*args, tzinfo=ET)


def iso(value: dt.datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# 1. 거래소 달력
# ---------------------------------------------------------------------------
def test_calendar_matches_official_nyse_schedule_2024_2026():
    """고정 버전 달력(XNYS)이 공식 NYSE 일정과 같은 휴장·조기폐장을 준다."""
    official = {day for days in OFFICIAL_HOLIDAYS.values() for day in days}
    library_holidays, library_early, business_days = set(), set(), set()
    for year in (2024, 2025, 2026):
        day = dt.date(year, 1, 1)
        while day.year == year:
            info = freshness.session_info(day)
            if day.weekday() < 5:
                if info["status"] == freshness.CALENDAR_HOLIDAY:
                    library_holidays.add(day.isoformat())
                else:
                    business_days.add(day.isoformat())
            if info["status"] == freshness.CALENDAR_SESSION and info["early_close"]:
                library_early.add(day.isoformat())
                assert info["close_et"] == dt.time(13, 0)
            day += dt.timedelta(days=1)
    assert official - library_holidays == set()          # 공식 휴장을 하나도 빠뜨리지 않음
    assert library_holidays - official == AD_HOC_CLOSURES  # 추가 휴장은 실제 임시 휴장뿐
    assert library_early == OFFICIAL_EARLY_CLOSES          # 조기폐장 13:00 ET
    assert official.issubset(business_days | library_holidays)


def test_1224_early_close_is_complete_at_1300_et():
    """조기폐장일(12/24)은 13:00 ET 부터 완료 거래일 — 12/24 종가는 stale 이 아니다."""
    price = iso(et(2024, 12, 24, 13, 0))
    block = block_for(fixed_bundle(price_as_of=price, observed_at=iso(et(2024, 12, 24, 13, 30))),
                      now=et(2024, 12, 24, 13, 30))["price"]
    assert block["expected_trade_date"] == "2024-12-24"
    assert block["expected_session_close_et"] == "13:00"
    assert block["expected_early_close"] is True
    assert block["stale"] is False and block["state"] == "ok"
    # 13:00 이전에 12/23 종가만 있던 상황은 '완료 전'이라 stale 이 아니다(장중).
    intraday = block_for(fixed_bundle(price_as_of=iso(et(2024, 12, 23, 16, 0)),
                                      observed_at=iso(et(2024, 12, 24, 12, 0))),
                         now=et(2024, 12, 24, 12, 0))["price"]
    assert intraday["expected_trade_date"] == "2024-12-23"
    assert intraday["stale"] is False
    # 조기폐장 마감(13:00) 뒤에도 12/23 종가만 오면 지연(stale)이다.
    delayed = block_for(fixed_bundle(price_as_of=iso(et(2024, 12, 23, 16, 0)),
                                     observed_at=iso(et(2024, 12, 24, 14, 0))),
                        now=et(2024, 12, 24, 14, 0))["price"]
    assert delayed["expected_trade_date"] == "2024-12-24"
    assert delayed["stale"] is True and "가격 오래됨" in [b["text"] for b in delayed["badges"]]


def test_1225_holiday_keeps_1224_close_as_normal():
    """휴장일(12/25)에는 직전 완료 거래일(12/24 조기폐장) 종가가 정상이다."""
    block = block_for(fixed_bundle(price_as_of=iso(et(2024, 12, 24, 13, 0)),
                                   observed_at=iso(et(2024, 12, 25, 12, 0))),
                      now=et(2024, 12, 25, 12, 0))["price"]
    assert block["expected_trade_date"] == "2024-12-24"
    assert block["stale"] is False and block["state"] == "ok"
    # 휴장 다음 거래일(12/26) 마감 뒤에도 12/24 종가면 데이터 누락(stale).
    after = block_for(fixed_bundle(price_as_of=iso(et(2024, 12, 24, 13, 0)),
                                   observed_at=iso(et(2024, 12, 26, 17, 0))),
                      now=et(2024, 12, 26, 17, 0))["price"]
    assert after["expected_trade_date"] == "2024-12-26"
    assert after["stale"] is True
    assert "데이터 누락" in (after["stale_reason"] or "")


def test_missing_price_on_normal_weekday_is_stale_not_holiday():
    """평일 정상 거래일인데 최신 종가가 빠진 경우는 휴장이 아니라 stale(데이터 누락)이다."""
    bundle = fixed_bundle(price_as_of=iso(et(2024, 12, 20, 16, 0)),
                          observed_at=iso(et(2024, 12, 23, 18, 0)),
                          note="휴장 — 직전 거래일 종가")     # 문구에 속지 않아야 한다
    block = block_for(bundle, now=et(2024, 12, 23, 18, 0))["price"]
    assert freshness.session_info(dt.date(2024, 12, 23))["status"] == freshness.CALENDAR_SESSION
    assert block["expected_trade_date"] == "2024-12-23"
    assert block["trade_date"] == "2024-12-20"
    assert block["stale"] is True and block["state"] == "stale"
    assert [b["text"] for b in block["badges"]] == ["가격 오래됨"]
    assert "데이터 누락" in (block["stale_reason"] or "")


def test_0930_quote_and_daily_close_are_distinguished():
    """같은 09:30 ET 값이라도 일별 봉(종가)과 실제 체결 시세를 입력이 밝힌 대로 구분한다."""
    stamp = "2024-12-20T14:30:00+00:00"      # 09:30 ET
    now = et(2024, 12, 20, 17, 0)
    quote = block_for(fixed_bundle(price_as_of=stamp, observed_at=iso(now),
                                   is_daily_close=False, basis="latest_quote"), now=now)["price"]
    daily = block_for(fixed_bundle(price_as_of=stamp, observed_at=iso(now),
                                   is_daily_close=True, bar_interval="1d",
                                   basis="historical_close_on_or_before_as_of"), now=now)["price"]
    assert quote["time_basis"] == "quote_time" and quote["is_daily_close"] is False
    assert quote["bar_interval"] is None
    assert quote["trade_display"] == "가격 2024-12-20 09:30 ET (지연/종가)"
    assert daily["time_basis"] == "daily_bar_close" and daily["is_daily_close"] is True
    assert daily["bar_interval"] == "1d"
    assert daily["trade_display"] == "가격 2024-12-20 종가 ET (지연)"
    # 09:30 이라는 시각만으로 종가라고 단정하지 않는다(입력에 표시가 없으면 체결 시세로 둔다).
    plain = block_for(fixed_bundle(price_as_of=stamp, observed_at=iso(now),
                                   is_daily_close=None, basis="latest_quote"), now=now)["price"]
    assert plain["time_basis"] == "quote_time"
    assert plain["trade_display"] == "가격 2024-12-20 09:30 ET (지연/종가)"


def test_unknown_trading_day_is_unverified_not_guessed():
    """달력 범위 밖 날짜·미지원 거래소는 정상/오래됨을 단정하지 않고 미확인으로 둔다."""
    outside = block_for(fixed_bundle(price_as_of="2031-01-02T21:00:00+00:00",
                                     observed_at="2031-01-03T00:00:00+00:00"),
                        now=dt.datetime(2031, 1, 3, tzinfo=UTC))["price"]
    assert outside["expected_trade_date"] is None
    assert outside["unverified"] is True and outside["stale"] is False
    assert outside["state"] == "unverified"
    assert [b["text"] for b in outside["badges"]] == ["거래일 미확인"]
    assert "달력 일정 범위" in (outside["unverified_reason"] or "")

    foreign = block_for(fixed_bundle(price_as_of="2024-12-20T16:30:00+00:00",
                                     observed_at="2024-12-20T18:00:00+00:00",
                                     exchange="London Stock Exchange"),
                        now=et(2024, 12, 20, 18, 0))["price"]
    assert foreign["calendar_key"] is None
    assert foreign["unverified"] is True and foreign["stale"] is False
    assert "unsupported_exchange" in (foreign["calendar_basis"] or "")


# ---------------------------------------------------------------------------
# 2. 캐시 — 세 시각 보존 + 요청 시점 재판정
# ---------------------------------------------------------------------------
class _MemoryCache:
    def __init__(self) -> None:
        self.store: dict[str, dict] = {}

    def get(self, key: str, ttl: int):
        payload = self.store.get(key)
        return {**payload, "cached": True} if payload else None

    def set(self, key: str, payload: dict) -> None:
        self.store[key] = copy.deepcopy(payload)

    def get_any(self, key: str):
        payload = self.store.get(key)
        if payload is None:
            return None, None
        return {**copy.deepcopy(payload), "cached": True}, 7200.0

    def age_seconds(self, key: str):
        return 1.0 if key in self.store else None


def _patch_engine(monkeypatch, bundle: dict):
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
                        lambda ticker, refresh=False, **kw: copy.deepcopy(bundle))
    monkeypatch.setattr(service.sources, "summary_for",
                        lambda ticker, cik, as_of=None, **kw: {
                            "sources_endpoint": f"/api/sources/{ticker}", "as_of": as_of,
                            "latest_10k": None, "latest_10q": None, "citation_count": None,
                            "verified_count": None, "not_evaluable_count": None,
                            "citations_status": "not_generated",
                            "submissions_api_status": "cached",
                            "submissions_fetched_at": "2024-12-20T21:05:00+00:00",
                            "submissions_observed_at": "2024-12-20T21:05:00+00:00",
                            "submissions_ttl_seconds": config.TTL_SUBMISSIONS,
                            "note": "TEST_FIXTURE"})
    return analyze_cache, screen_cache


def test_cache_keeps_source_times_and_rejudges_freshness_after_close(monkeypatch):
    """같은 캐시 객체를 장 마감 전·후에 읽으면 세 시각은 같고 stale 판정만 달라진다."""
    # 금 12/20 15:00 ET(마감 전)에 12/20 장중 체결 시세로 계산 → 12/19 종가 기준(완료 거래일 12/19)
    price_as_of = "2024-12-20T19:30:00+00:00"       # 14:30 ET 체결
    bundle = fixed_bundle(price_as_of=price_as_of, observed_at="2024-12-20T20:00:00+00:00",
                          is_daily_close=False, basis="latest_quote",
                          sec_fetched_at="2024-12-20T20:00:00+00:00")
    analyze_cache, _ = _patch_engine(monkeypatch, bundle)

    before = dt.datetime(2024, 12, 20, 20, 0, tzinfo=UTC)      # 15:00 ET, 마감 전
    monkeypatch.setattr(freshness, "now_dt", lambda: before)
    first = service.analyze_ticker("TEST", refresh=True)
    assert first.get("cached") is not True
    assert first["freshness"]["price"]["expected_trade_date"] == "2024-12-19"
    assert first["freshness"]["price"]["state"] == "ok"

    after = dt.datetime(2024, 12, 23, 22, 0, tzinfo=UTC)       # 월 12/23 17:00 ET, 마감 후
    monkeypatch.setattr(freshness, "now_dt", lambda: after)
    second = service.analyze_ticker("TEST", refresh=False)

    assert second["cached"] is True
    # 원본 세 시각은 그대로다.
    assert second["generated_at"] == first["generated_at"]
    assert (second["freshness"]["price"]["price_as_of"]
            == first["freshness"]["price"]["price_as_of"] == price_as_of)
    assert (second["freshness"]["price"]["trade_date"]
            == first["freshness"]["price"]["trade_date"] == "2024-12-20")
    assert (second["freshness"]["filings"]["companyfacts"]["fetched_at"]
            == first["freshness"]["filings"]["companyfacts"]["fetched_at"])
    # 판정만 요청 시점 기준으로 달라진다(금 12/20 종가가 이제 완료 거래일 12/23 보다 이전).
    assert second["freshness"]["price"]["expected_trade_date"] == "2024-12-23"
    assert second["freshness"]["price"]["state"] == "stale"
    assert [b["text"] for b in second["freshness"]["price"]["badges"]] == ["가격 오래됨"]
    # 점수·판정은 캐시 그대로다.
    assert second["verdict"] == first["verdict"]
    # 저장된 캐시 원본은 옛 판정 그대로 두었다(재판정은 응답에서만).
    stored = analyze_cache.store["analyze_TEST"]["freshness"]["price"]
    assert stored["state"] == "ok" and stored["stale"] is False


def test_retime_keeps_price_filed_and_generated_times_unchanged():
    """재판정 후에도 가격 거래 시각·공시 제출일/기간·계산 시각 세 가지가 그대로다."""
    t1 = et(2024, 12, 20, 17, 0)
    bundle = fixed_bundle(price_as_of=iso(et(2024, 12, 20, 16, 0)),
                          observed_at=iso(t1), is_daily_close=False, basis="latest_quote")
    block = freshness.build_freshness(
        bundle, iso(t1), now=t1, meta_is_delayed=True,
        filings=[{"form": "10-Q", "filed": "2024-11-20", "period_end": "2024-09-30",
                  "accession": "0000000000-24-000001"}])
    later = freshness.retime(block, now=et(2024, 12, 23, 17, 0))

    assert later["price"]["price_as_of"] == block["price"]["price_as_of"]
    assert later["price"]["trade_date"] == block["price"]["trade_date"] == "2024-12-20"
    assert later["filings"]["items"] == block["filings"]["items"]
    assert later["filings"]["items"][0]["filed"] == "2024-11-20"
    assert later["filings"]["items"][0]["period_end"] == "2024-09-30"
    assert later["compute"]["generated_at"] == block["compute"]["generated_at"] == iso(t1)
    # 달라지는 것은 요청 시점 기준 판정뿐이다.
    assert block["price"]["state"] == "ok"
    assert later["price"]["state"] == "stale"
    assert later["price"]["expected_trade_date"] == "2024-12-23"


def test_screen_rows_are_rejudged_at_request_time(monkeypatch):
    """스캔 캐시 행도 원본 시각은 그대로 두고 가격 stale 만 요청 시점 기준으로 다시 판정한다."""
    bundle = fixed_bundle(price_as_of="2024-12-20T19:30:00+00:00",
                          observed_at="2024-12-20T20:00:00+00:00",
                          is_daily_close=False, basis="latest_quote",
                          sec_fetched_at="2024-12-20T20:00:00+00:00")
    _patch_engine(monkeypatch, bundle)

    monkeypatch.setattr(freshness, "now_dt", lambda: dt.datetime(2024, 12, 20, 20, 0, tzinfo=UTC))
    first = service.screen_universe(tickers=["TEST"], limit=5, sort="score")
    row_before = first["items"][0]["freshness"]["price"]
    assert row_before["state"] == "ok"

    monkeypatch.setattr(freshness, "now_dt", lambda: dt.datetime(2024, 12, 23, 22, 0, tzinfo=UTC))
    second = service.screen_universe(tickers=["TEST"], limit=5, sort="score")
    row_after = second["items"][0]["freshness"]["price"]
    assert second["cached"] is True
    assert row_after["trade_display"] == row_before["trade_display"]     # 원본 시각 그대로
    assert row_after["expected_trade_date"] == "2024-12-23"
    assert row_after["state"] == "stale"
    assert first["rows"][0]["freshness"]["price"]["is_daily_close"] is False


# ---------------------------------------------------------------------------
# 3. 스캔 폴백 — 같은 종목군·같은 파라미터만
# ---------------------------------------------------------------------------
class _KeyedCache:
    """TTL 이 지나 get 은 실패하고 get_any 만 동작하는 디스크 캐시 대역(키별)."""

    def __init__(self, payloads: dict[str, dict]) -> None:
        self.payloads = payloads
        self.written: dict[str, dict] = {}

    def get(self, key, ttl):
        return None

    def get_any(self, key):
        payload = self.payloads.get(key)
        if payload is None:
            return None, None
        return {**copy.deepcopy(payload), "cached": True}, 7200.0

    def set(self, key, payload):
        self.written[key] = copy.deepcopy(payload)

    def age_seconds(self, key):
        return 7200.0 if key in self.payloads else None


def _payload(universe: list[str], rows: list[dict], *, key: str,
             as_of: str | None = None) -> dict:
    return {"generated_at": "2024-12-18T00:00:00+00:00",
            "formula_version": config.FORMULA_VERSION,
            "schema_version": config.SCHEMA_VERSION,
            "cache_key": key, "as_of": as_of, "universe": universe,
            "scanned": len(rows), "failed": [], "rows": rows,
            "as_of_note": "TEST_FIXTURE", "disclaimer": "TEST_FIXTURE"}


def _row(ticker: str) -> dict:
    return {"ticker": ticker, "label": "HOLD", "total_score": None, "quality_score": 80.0,
            "valuation_score": None, "safety_margin": None, "reason_codes": ["OE_UNVERIFIED"],
            "price": 100.0, "market_cap": 1e11, "freshness": {"price": {"state": "ok"}},
            "freshness_inputs": None}


def test_scan_fallback_never_returns_other_universe_cache(monkeypatch):
    """KO 스캔 캐시가 있어도 AAPL 스캔이 전부 실패하면 KO 결과를 돌려주지 않는다."""
    ko_key = service._screen_cache_key(["KO"])
    aapl_key = service._screen_cache_key(["AAPL"])
    assert ko_key != aapl_key
    fake = _KeyedCache({ko_key: _payload(["KO"], [_row("KO")], key=ko_key)})
    monkeypatch.setattr(cache_module, "screen_cache", fake)
    monkeypatch.setattr(service, "cache", cache_module)
    monkeypatch.setattr(cache_module, "analyze_cache", _MemoryCache())

    def failing(ticker, **kwargs):
        raise service.ServiceError("UPSTREAM_FAILED", 502, "TEST_FIXTURE 원천 실패")

    monkeypatch.setattr(service, "analyze_ticker", failing)
    result = service.screen_universe(limit=5, sort="score", tickers=["AAPL"])

    assert [row["ticker"] for row in result["items"]] != ["KO"]
    assert result["items"] == []                       # 다른 종목군 캐시로 채우지 않는다
    assert result["cached"] is False
    assert result["universe"] == ["AAPL"]
    assert fake.payloads[ko_key]["universe"] == ["KO"]  # KO 캐시는 그대로 남는다


def test_scan_fallback_returns_only_same_universe_cache(monkeypatch):
    """같은 종목군·같은 파라미터의 캐시가 있을 때만 오래됨으로 돌려준다."""
    aapl_key = service._screen_cache_key(["AAPL"])
    fake = _KeyedCache({aapl_key: _payload(["AAPL"], [_row("AAPL")], key=aapl_key)})
    monkeypatch.setattr(cache_module, "screen_cache", fake)
    monkeypatch.setattr(service, "cache", cache_module)

    def failing(ticker, **kwargs):
        raise service.ServiceError("UPSTREAM_FAILED", 502, "TEST_FIXTURE 원천 실패")

    monkeypatch.setattr(service, "analyze_ticker", failing)
    result = service.screen_universe(limit=5, sort="score", tickers=["AAPL"])
    assert [row["ticker"] for row in result["items"]] == ["AAPL"]
    assert result["cached"] is True
    assert result["freshness"]["compute"]["cache_label"] == "캐시(재계산 실패)"
    # 순서만 다른 같은 종목군은 같은 키다(정규화).
    assert service._screen_cache_key(["aapl", "AAPL"]) == service._screen_cache_key(["AAPL"])


# ---------------------------------------------------------------------------
# 4. 재현 스크립트 — ZIP + 기본 옵션에서 입력 보존
# ---------------------------------------------------------------------------
def _scripts_module():
    import importlib.util
    import sys
    path = Path(__file__).resolve().parents[1] / "scripts" / "stage4_frozen.py"
    spec = importlib.util.spec_from_file_location("stage4_frozen_under_test", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_replay_default_workdir_is_separate_from_extracted_bundle(tmp_path):
    module = _scripts_module()
    work = module.resolve_workdir(tmp_path, None)
    assert work != tmp_path
    assert work == tmp_path / "work"
    assert module.resolve_workdir(tmp_path, tmp_path / "custom") == tmp_path / "custom"


def test_prepare_workdir_refuses_to_delete_the_bundle(tmp_path):
    module = _scripts_module()
    bundle = tmp_path / "stage3-frozen-inputs-test"
    bundle.mkdir()
    with pytest.raises(SystemExit):
        module.prepare_workdir(bundle, bundle)            # 번들 자신을 실행 디렉터리로 쓰면 거부
    assert bundle.exists()                                # 입력이 지워지지 않았다
    with pytest.raises(SystemExit):
        module.prepare_workdir(bundle, tmp_path)          # 번들을 품은 상위 폴더도 거부


def test_gap_check_replay_script_end_to_end_is_documented():
    """ZIP + 기본 옵션으로 실제 실행 — 풀어 둔 입력이 지워지지 않고 끝까지 돈다(서브프로세스)."""
    import json
    import subprocess
    import sys
    import zipfile

    root = Path(__file__).resolve().parents[1]
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        bundle_dir = tmp / "stage3-frozen-inputs-test"
        (bundle_dir / "cache/screener/companyfacts").mkdir(parents=True)
        (bundle_dir / "cache/screener/companyfacts/CIK999999.json").write_text("{}", encoding="utf-8")
        (bundle_dir / "out").mkdir(parents=True)
        (bundle_dir / "http").mkdir(parents=True)
        (bundle_dir / "cache/screener/company_tickers.json").write_text("{}", encoding="utf-8")
        (bundle_dir / "http/index.json").write_text(json.dumps({"entries": []}), encoding="utf-8")
        (bundle_dir / "out/frozen_25.json").write_text(
            json.dumps({"as_of": "2024-12-20", "top25": [{"ticker": "TESTX"}]}), encoding="utf-8")
        archive = tmp / "bundle.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for path in sorted(bundle_dir.rglob("*")):
                if path.is_file():
                    zf.write(path, str(path.relative_to(bundle_dir.parent)))
        out = tmp / "after.json"
        completed = subprocess.run(
            [sys.executable, str(root / "scripts/stage4_replay_compare.py"),
             "--bundle", str(archive), "--src", str(root / "src"), "--out", str(out)],
            cwd=str(root), capture_output=True, text=True, timeout=240)
    assert completed.returncode == 0, completed.stderr[-2000:]
    # 기본 옵션(ZIP)에서 번들을 풀어 둔 폴더를 지우지 않고 끝까지 돌았다.
    assert "고정 입력 보존: True" in completed.stdout
    assert "Traceback" not in completed.stderr


# ---------------------------------------------------------------------------
# 5. Yahoo 가격·시각 짝짓기 — 한쪽만 온 값을 다른 쪽으로 메우지 않는다
# ---------------------------------------------------------------------------
BAR_TS = int(dt.datetime(2024, 12, 20, 14, 30, tzinfo=UTC).timestamp())     # 09:30 ET 일별 봉
QUOTE_TS = int(dt.datetime(2024, 12, 23, 15, 0, tzinfo=UTC).timestamp())    # 10:00 ET 체결


def _chart_payload(*, price: float | None, quote_time: int | None,
                   closes: tuple[float, ...] = (120.0, 118.0)) -> dict:
    """Yahoo chart v8 응답 모양의 고정 입력 — 가상 시세(실제 시세 아님)."""
    meta: dict = {"currency": "USD", "fullExchangeName": "NYSE", "chartPreviousClose": 117.5}
    if price is not None:
        meta["regularMarketPrice"] = price
    if quote_time is not None:
        meta["regularMarketTime"] = quote_time
    return {"chart": {"result": [{
        "meta": meta,
        "timestamp": [BAR_TS - 86400, BAR_TS],
        "indicators": {"quote": [{"close": list(closes)}]},
    }], "error": None}}


def _fetch_price_offline(monkeypatch, payload: dict) -> dict:
    """네트워크 없이 market.fetch_price 를 그 파서 경로 그대로 돌린다."""
    import json as json_module
    monkeypatch.setattr(market, "_http_get",
                        lambda url, timeout=25, attempts=3: json_module.dumps(payload).encode("utf-8"))
    return market.fetch_price("FIXTUREQ", refresh=True)


def _company_with_price(monkeypatch, price_result: dict) -> dict:
    """시세 결과를 data.build_company_data 에 그대로 넣어 하류 전달을 확인한다(공시는 고정 입력)."""
    payload = F.companyfacts_payload(fiscal_years=5, start_year=2021, with_10q=False)
    facts = edgar.CompanyFacts(ticker="TESTQ", cik=999999, entity_name="Test Fixture Inc.",
                               gaap=payload["facts"]["us-gaap"], companyfacts=payload,
                               status={"api_status": "ok", "source": "TEST_FIXTURE",
                                       "source_url": "test://cf", "error": None},
                               fetched_at="2024-12-20T00:00:00+00:00")
    monkeypatch.setattr(data.edgar, "load_company_facts",
                        lambda ticker, refresh=False, force_cache_only=False, as_of=None:
                        (facts, {"api_status": "ok"}))
    monkeypatch.setattr(data.market, "fetch_price",
                        lambda symbol, refresh=False, as_of=None: price_result)
    monkeypatch.setattr(data.market, "fetch_risk_free",
                        lambda refresh=False, as_of=None: {
                            "value": 0.0428, "api_status": "ok", "source": "TEST_FIXTURE",
                            "source_url": "test://rf", "as_of": "2024-12-20",
                            "quote_date": "2024-12-20", "requested_as_of": as_of,
                            "is_historical": bool(as_of), "is_delayed": True,
                            "cross_check": None, "warnings": [], "error": None})
    monkeypatch.setattr(data.market, "fetch_splits",
                        lambda symbol, refresh=False: {
                            "splits": [], "api_status": "ok", "source": "TEST_FIXTURE",
                            "source_url": "test://s", "observed_at": "2024-12-20T00:00:00+00:00",
                            "error": None})
    return data.build_company_data("TESTQ")


def test_yahoo_current_price_without_quote_time_keeps_price_and_marks_time_unknown(monkeypatch):
    """regularMarketPrice 만 온 경우 — 가격은 보존, 시각은 일봉 timestamp 를 빌리지 않고 미확인."""
    result = _fetch_price_offline(monkeypatch,
                                  _chart_payload(price=123.45, quote_time=None))
    assert result["api_status"] == "ok"
    assert result["price"] == 123.45                       # 현재가는 그대로
    assert result["as_of"] is None                         # 일봉 시각(2024-12-20 09:30 ET) 차용 금지
    assert result["is_daily_close"] is False and result["bar_interval"] is None
    assert "시각" in result["delay_note"]                  # '장 마감 후 종가'로 단정하지 않는다

    company = _company_with_price(monkeypatch, result)
    assert company["market"]["price"] == 123.45
    assert company["market"]["price_as_of"] is None        # data.py 가 조회 시각으로 대체하지 않음
    assert company["status"]["market_price"]["as_of"] is None

    now = dt.datetime(2024, 12, 20, 22, 0, tzinfo=UTC)
    block = freshness.build_freshness(company, result["observed_at"], now=now,
                                      meta_is_delayed=True, filings=[])["price"]
    assert block["state"] == "unverified" and block["unverified"] is True
    assert block["stale"] is False
    assert block["trade_display"] == "가격 시각 미확인"
    assert [b["text"] for b in block["badges"]] == ["가격 시각 미확인"]
    assert block["price_as_of"] is None and block["trade_date"] is None
    assert "조회 시각으로 대체하지 않음" in (block["unverified_reason"] or "")


def test_yahoo_daily_close_fallback_uses_only_its_own_bar_time(monkeypatch):
    """regularMarketPrice 가 없어 일봉 종가로 폴백 — regularMarketTime 이 있어도 섞지 않는다."""
    result = _fetch_price_offline(monkeypatch,
                                  _chart_payload(price=None, quote_time=QUOTE_TS))
    assert result["api_status"] == "ok"
    assert result["price"] == 118.0                        # 일봉 종가
    assert result["as_of"] == dt.datetime.fromtimestamp(BAR_TS, UTC).isoformat(timespec="seconds")
    assert result["as_of"] != dt.datetime.fromtimestamp(QUOTE_TS, UTC).isoformat(timespec="seconds")
    assert result["is_daily_close"] is True
    assert result["bar_interval"] == config.YAHOO_QUOTE_INTERVAL == "1d"

    company = _company_with_price(monkeypatch, result)
    assert company["market"]["price"] == 118.0
    assert company["market"]["price_as_of"] == result["as_of"]
    assert company["status"]["market_price"]["as_of"] == result["as_of"]
    assert company["status"]["market_price"]["is_daily_close"] is True

    now = dt.datetime(2024, 12, 20, 22, 0, tzinfo=UTC)
    block = freshness.build_freshness(company, result["observed_at"], now=now,
                                      meta_is_delayed=True, filings=[])["price"]
    assert block["state"] == "ok" and block["stale"] is False
    assert block["trade_date"] == "2024-12-20"
    assert block["time_basis"] == "daily_bar_close" and block["is_daily_close"] is True
    assert block["trade_display"] == "가격 2024-12-20 종가 ET (지연)"
    assert block["badges"] == []


# ---------------------------------------------------------------------------
# 판정 불변 — 이번 4건 수정이 점수·판정·DCF 를 건드리지 않았는지
# ---------------------------------------------------------------------------
def test_dot_fixes_do_not_change_scores():
    bundle = fixed_bundle(price_as_of="2024-12-20T21:00:00+00:00",
                          observed_at="2024-12-20T22:00:00+00:00",
                          is_daily_close=True, bar_interval="1d",
                          basis="historical_close_on_or_before_as_of")
    baseline = math_engine.analyze(copy.deepcopy(bundle))
    with_block = T4.analyse(copy.deepcopy(bundle), now="2024-12-20T22:00:00+00:00")
    for key in ("scores", "verdict", "metrics", "moat", "gate"):
        assert baseline[key] == with_block[key]
    assert baseline["valuation"]["dcf"] == with_block["valuation"]["dcf"]
