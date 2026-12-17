"""세 시각(가격 거래 시각 · 공시 기간/제출일 · 계산 시각) 구분 — 표시 문자열과 stale·미확인 판정.

뮤즈의 4단계 설계 표(`daff7554fe860057e46b1674fa8e29e82108f066`,
`docs/reviews/stage4_freshness_design.md`) §1~§3 만 구현한다.

원칙
----
* **새로 조회했다고 원본 날짜를 갱신하지 않는다.**
  ``price_as_of``(거래 시각) · ``filed``(제출일) · ``period_end``(대상 기간) ·
  ``generated_at``(계산 시각)은 각자의 원천 값 그대로 두고, 조회 시각 ``observed_at`` 만 새로 찍는다.
* **임의의 일수 문턱을 만들지 않는다.** 오래됨(stale) 판단은 ① 기존 코드 상수
  (``TTL_PRICE`` · ``TTL_TREASURY`` · ``TTL_ANALYZE`` · ``TTL_SCREEN`` · ``TTL_COMPANY_FACTS`` ·
  ``TTL_SUBMISSIONS``)와 ② 거래일(평일) 비교만 쓴다.
* **하나만 오래되면 그 항목에만** 배지를 붙인다. 화면 전체를 stale 로 칠하지 않는다.
* **시각이 없으면 미확인**으로 남긴다(``가격 시각 미확인``). 다른 시각으로 대체하지 않는다.
  오래됨(stale)과 미확인(unverified)은 다른 상태다.
* 판정·점수·DCF 계산은 이 모듈이 건드리지 않는다(표시 전용).

거래일·휴장일·조기폐장은 **고정 버전 오픈소스 달력**(``exchange_calendars`` 4.11.1 XNYS,
Apache-2.0)으로 판정한다. 공식 NYSE Group 2024~2026 휴장·조기폐장 일정과 대조했고
(``docs/reviews/stage4_calendar_audit.md``), 달력이 답하지 못하는 날짜(일정 범위 밖)나
지원하지 않는 거래소는 **미확인**으로 남긴다(정상/오래됨을 단정하지 않는다).
"""
from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

from . import config

FRESHNESS_SCHEMA = "stage4.1"

UTC = dt.timezone.utc
KST = dt.timezone(dt.timedelta(hours=9))
ET = ZoneInfo("America/New_York")

MARKET_CLOSE_ET = dt.time(16, 0)

STATE_OK = "ok"                 # 시각이 있고, 기존 TTL·거래일 기준으로 오래되지 않음
STATE_STALE = "stale"           # 오래됨 — 해당 항목에만 배지
STATE_UNVERIFIED = "unverified"  # 시각 자체가 없음(미확인) — 다른 시각으로 대체하지 않음
STATE_ERROR = "error"           # 원천 조회 실패

BADGE_STALE = "오래됨"
BADGE_UNVERIFIED = "미확인"

# ---------------------------------------------------------------------------
# 거래소 달력 (고정 버전 오픈소스 — exchange_calendars 4.11.1 XNYS, Apache-2.0)
# ---------------------------------------------------------------------------
CALENDAR_LIBRARY = "exchange_calendars"
CALENDAR_VERSION = "4.11.1"
CALENDAR_LICENSE = "Apache-2.0"
CALENDAR_MARKET = "XNYS"                      # NYSE/Nasdaq 등 미국 주식 거래소의 휴장·조기폐장 일정
CALENDAR_FIRST = "2009-01-01"                 # config.AS_OF_MIN_DATE 와 같은 하한
CALENDAR_LAST = "2030-12-31"
CALENDAR_SOURCE = (f"{CALENDAR_LIBRARY}=={CALENDAR_VERSION} {CALENDAR_MARKET} "
                   f"({CALENDAR_LICENSE}, 일정 범위 {CALENDAR_FIRST}~{CALENDAR_LAST})")
CALENDAR_NOTE = ("거래일·휴장일·조기폐장(13:00 ET)은 exchange_calendars 4.11.1 XNYS 일정으로 판정한다. "
                 "공식 NYSE Group 2024~2026 휴장·조기폐장 일정과 대조했다"
                 "(docs/reviews/stage4_calendar_audit.md). 일정 범위 밖 날짜나 지원하지 않는 거래소는 "
                 "정상/오래됨을 단정하지 않고 미확인으로 남긴다.")
CALENDAR_UNKNOWN = "unknown"
CALENDAR_SESSION = "session"
CALENDAR_HOLIDAY = "holiday"

# 미국 주식 거래소 이름 조각(야후 fullExchangeName: NasdaqGS·NYSE·NYSEArca·NYSEAmerican 등)
US_VENUE_TOKENS = ("NYSE", "NASDAQ", "AMEX", "ARCA", "BATS", "CBOE", "CHICAGO", "NATIONAL")

_schedule_cache: dict[str, Any] = {}


def _schedule() -> tuple[dict[dt.date, dict[str, Any]], dt.date, dt.date]:
    """XNYS 일정표(날짜 → 마감 시각 ET) — 처음 한 번만 만든다. 없으면 예외."""
    table = _schedule_cache.get("table")
    if table is not None:
        return table, _schedule_cache["first"], _schedule_cache["last"]
    import exchange_calendars as xc  # 지연 import — 달력이 필요할 때만
    calendar = xc.get_calendar(CALENDAR_MARKET, start=CALENDAR_FIRST, end=CALENDAR_LAST)
    table = {}
    for label, row in calendar.schedule.iterrows():
        close_et = row["close"].tz_convert(ET)
        table[label.date()] = {"close_et": close_et.time(),
                               "early_close": close_et.time() < MARKET_CLOSE_ET}
    _schedule_cache.update({"table": table,
                            "first": calendar.first_session.date(),
                            "last": calendar.last_session.date()})
    return table, _schedule_cache["first"], _schedule_cache["last"]


def calendar_available() -> bool:
    """달력 라이브러리를 지금 쓸 수 있는지(없으면 모든 거래일 판정이 미확인)."""
    try:
        _schedule()
        return True
    except Exception:  # noqa: BLE001 - 미설치·버전 불일치도 미확인으로
        return False


def session_info(day: dt.date) -> dict[str, Any]:
    """그 날짜의 거래소 상태 — ``session``(마감 시각 ET·조기폐장) / ``holiday`` / ``unknown``."""
    try:
        table, first, last = _schedule()
    except Exception as exc:  # noqa: BLE001
        return {"status": CALENDAR_UNKNOWN, "close_et": None, "early_close": None,
                "reason": f"거래소 달력 사용 불가({type(exc).__name__})"}
    if day < first or day > last:
        return {"status": CALENDAR_UNKNOWN, "close_et": None, "early_close": None,
                "reason": f"달력 일정 범위({first.isoformat()}~{last.isoformat()}) 밖"}
    row = table.get(day)
    if row is None:
        return {"status": CALENDAR_HOLIDAY, "close_et": None, "early_close": False,
                "reason": f"{day.isoformat()} 휴장일"}
    return {"status": CALENDAR_SESSION, "close_et": row["close_et"],
            "early_close": bool(row["early_close"]), "reason": None}


def calendar_for_exchange(exchange: Any) -> tuple[str | None, str]:
    """거래소 이름 → 달력 키. 지원하지 않는 거래소는 ``(None, 사유)`` 로 미확인 처리."""
    if exchange in (None, ""):
        # 시세 응답이 거래소를 주지 않는 경우(고정 입력·구 캐시)는 미국 상장으로 가정하고 그 사실을 남긴다.
        return CALENDAR_MARKET, "exchange_missing_assume_us"
    text = str(exchange).upper().replace(" ", "")
    if any(token in text for token in US_VENUE_TOKENS):
        return CALENDAR_MARKET, f"us_venue:{exchange}"
    return None, f"unsupported_exchange:{exchange}"


# ---------------------------------------------------------------------------
# 시각 파싱·표기
# ---------------------------------------------------------------------------
def parse_dt(value: Any) -> dt.datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, dt.datetime):
        stamp = value
    else:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            stamp = dt.datetime.fromisoformat(text)
        except ValueError:
            return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)


def now_dt() -> dt.datetime:
    return dt.datetime.now(UTC)


def now_iso() -> str:
    return now_dt().isoformat(timespec="seconds")


def to_kst(value: Any) -> dt.datetime | None:
    stamp = parse_dt(value)
    return stamp.astimezone(KST) if stamp else None


def to_et(value: Any) -> dt.datetime | None:
    stamp = parse_dt(value)
    return stamp.astimezone(ET) if stamp else None


def kst_text(value: Any, *, with_date: bool = True) -> str | None:
    """``12-18 00:30 KST`` (날짜 포함) — 시각이 없으면 ``None``(지어내지 않는다)."""
    stamp = to_kst(value)
    if stamp is None:
        return None
    return (stamp.strftime("%m-%d %H:%M") if with_date else stamp.strftime("%H:%M")) + " KST"


def et_text(value: Any) -> str | None:
    """``2026-12-16 16:00 ET`` — 시각이 없으면 ``None``."""
    stamp = to_et(value)
    if stamp is None:
        return None
    return stamp.strftime("%Y-%m-%d %H:%M") + " ET"


def date_text(value: Any) -> str | None:
    """날짜 표기(``YYYY-MM-DD``) — 날짜만 있으면 그대로, 시각이 있으면 **거래소(ET) 날짜**로."""
    if is_date_only(value):
        return str(value).strip()[:10]
    stamp = parse_dt(value)
    if stamp is not None:
        return stamp.astimezone(ET).date().isoformat()
    text = str(value or "").strip()
    return text[:10] if len(text) >= 10 and text[4:5] == "-" else None


def is_date_only(value: Any) -> bool:
    """날짜만 있는 값(``YYYY-MM-DD``)인지 — 있으면 ``00:00`` 같은 시각을 지어내지 않는다."""
    if value in (None, ""):
        return False
    text = str(value).strip()
    if "T" in text or " " in text:
        return False
    return len(text) == 10 and text[4:5] == "-" and text[7:8] == "-"


def filed_display(value: Any) -> str:
    """공시 제출일 표기 — 날짜만 있으면 ``제출 2026-11-20 (시각 미제공)``."""
    if value in (None, ""):
        return "제출 시각 미확인"
    if is_date_only(value):
        return f"제출 {str(value).strip()[:10]} (시각 미제공)"
    stamp = to_et(value)
    if stamp is None:
        return f"제출 {str(value).strip()} (시각 미제공)"
    return f"제출 {stamp.strftime('%Y-%m-%d %H:%M')} ET"


def period_display(value: Any) -> str:
    """공시 대상 기간 표기 — ``기간 2026-09-30`` (제출일과 합치지 않는다)."""
    text = date_text(value)
    return f"기간 {text}" if text else "기간 미확인"


def filing_text(period_end: Any = None, filed: Any = None, form: Any = None,
                accn: Any = None) -> str:
    """수치 옆 출처 한 줄 — 기간 · 제출 · 서식 · 접수번호를 **각각** 분리해 붙인다."""
    parts = []
    if period_end not in (None, ""):
        parts.append(period_display(period_end))
    if filed not in (None, ""):
        parts.append(filed_display(filed))
    if form not in (None, ""):
        parts.append(str(form))
    if accn not in (None, ""):
        parts.append("accn " + str(accn))
    return " · ".join(parts) if parts else "공시 출처 미확인"


def age_seconds(observed_at: Any, now: dt.datetime | None = None) -> float | None:
    stamp = parse_dt(observed_at)
    if stamp is None:
        return None
    return max(0.0, ((now or now_dt()) - stamp).total_seconds())


# ---------------------------------------------------------------------------
# 거래일 (평일 규칙 — 휴장일 달력 원천 미확인)
# ---------------------------------------------------------------------------
def most_recent_completed_trading_day(now: dt.datetime | None = None, *,
                                       calendar_key: str | None = CALENDAR_MARKET) -> dt.date | None:
    """가장 최근에 **완료된** 거래일. 휴장일은 건너뛰고, 조기폐장일은 13:00 ET 로 판정한다.

    달력이 답하지 못하면 ``None`` — 호출부가 **미확인**으로 남긴다(평일 규칙으로 대신하지 않는다).
    """
    if not calendar_key:
        return None
    stamp = (now or now_dt()).astimezone(ET)
    today = stamp.date()
    day = today
    for _ in range(40):                      # 연휴로 길게 비는 구간도 넉넉히
        info = session_info(day)
        if info["status"] == CALENDAR_UNKNOWN:
            return None
        if info["status"] == CALENDAR_SESSION:
            if day < today or stamp.time() >= info["close_et"]:
                return day
        day -= dt.timedelta(days=1)
    return None


def last_session_on_or_before(day: dt.date, *,
                              calendar_key: str | None = CALENDAR_MARKET) -> dt.date | None:
    """그 날짜(포함) 이전의 마지막 거래일. 달력을 못 쓰면 ``None``."""
    if not calendar_key:
        return None
    for _ in range(40):
        info = session_info(day)
        if info["status"] == CALENDAR_UNKNOWN:
            return None
        if info["status"] == CALENDAR_SESSION:
            return day
        day -= dt.timedelta(days=1)
    return None


def expected_trade_date(*, as_of: str | None = None, now: dt.datetime | None = None,
                        calendar_key: str | None = CALENDAR_MARKET) -> dt.date | None:
    """가격이 가리켜야 할 거래일. ``as_of`` 재현이면 그 날짜까지의 마지막 거래일."""
    if not calendar_key:
        return None
    if as_of:
        try:
            day = dt.date.fromisoformat(str(as_of)[:10])
        except ValueError:
            return most_recent_completed_trading_day(now, calendar_key=calendar_key)
        return last_session_on_or_before(day, calendar_key=calendar_key)
    return most_recent_completed_trading_day(now, calendar_key=calendar_key)


# ---------------------------------------------------------------------------
# 공통 캐시 상태
# ---------------------------------------------------------------------------
CACHE_FRESH = "신규"
CACHE_HIT = "캐시"
CACHE_EXPIRED = "캐시(오래됨)"
CACHE_FAILED = "실패"
CACHE_UNKNOWN = "시각 미확인"


def cache_block(api_status: Any, observed_at: Any, ttl_seconds: int,
                *, fetched_at: Any = None, now: dt.datetime | None = None) -> dict[str, Any]:
    """한 원천의 캐시 상태 — TTL 은 **기존 config 상수**를 그대로 받아 쓴다."""
    stamp_now = now or now_dt()
    age = age_seconds(observed_at, stamp_now)
    status = str(api_status or "")
    from_cache = status in ("cached", "stale_cache")
    # TTL 경과 판정은 **캐시 응답**에만 적용한다(방금 조회한 응답은 나이로 오래됐다 하지 않는다).
    expired = bool(from_cache and age is not None and ttl_seconds > 0 and age > ttl_seconds)
    if status == "error":
        label = CACHE_FAILED
    elif status == "stale_cache":
        label = CACHE_EXPIRED
    elif status == "cached":
        label = CACHE_EXPIRED if expired else CACHE_HIT
    elif status == "ok":
        label = CACHE_FRESH
    elif status == "skipped":
        label = "조회 안 함"
    else:
        label = CACHE_UNKNOWN
    return {
        "api_status": api_status,
        "observed_at": observed_at,
        "fetched_at": fetched_at,
        "observed_kst": kst_text(observed_at),
        "fetched_kst": kst_text(fetched_at),
        "age_seconds": round(age, 1) if age is not None else None,
        "ttl_seconds": ttl_seconds,
        "expired": bool(expired),
        "label": label,
        "is_cache": status in ("cached", "stale_cache"),
    }


def _state(stale: bool, unverified: bool, error: bool) -> str:
    if error:
        return STATE_ERROR
    if unverified:
        return STATE_UNVERIFIED
    if stale:
        return STATE_STALE
    return STATE_OK


def badges(state: str, *, stale_text: str = "오래됨",
           unverified_text: str = "미확인", error_text: str = "조회 실패") -> list[dict[str, str]]:
    """항목별 배지 — stale(주황) 과 미확인(회색)을 **다른 배지**로 돌려준다."""
    if state == STATE_STALE:
        return [{"kind": "stale", "text": stale_text}]
    if state == STATE_UNVERIFIED:
        return [{"kind": "unverified", "text": unverified_text}]
    if state == STATE_ERROR:
        return [{"kind": "error", "text": error_text}]
    return []


# ---------------------------------------------------------------------------
# 1) 가격 — 거래 시각(price_as_of)과 조회 시각(observed_at) 분리
# ---------------------------------------------------------------------------
def price_freshness(price_status: dict[str, Any] | None, *,
                    now: dt.datetime | None = None,
                    as_of: str | None = None) -> dict[str, Any]:
    """``status.market_price`` 블록 → 가격 항목 표시·stale·미확인.

    판정 규칙(4단계 보수)
      * 기대 거래일은 **거래소 달력**의 마지막 완료 거래일(조기폐장이면 13:00 ET).
      * 거래 시각이 그보다 이전일 때만 오래됨(stale).
      * 받은 가격이 '직전 종가'라는 문구만으로 휴장으로 넘기지 않는다 — 평일 데이터 누락은 stale.
      * 달력이 답하지 못하는 날짜·미지원 거래소는 정상/오래됨을 단정하지 않고 미확인.
    """
    status = price_status or {}
    stamp_now = now or now_dt()
    api_status = status.get("api_status")
    observed_at = status.get("observed_at")
    price_as_of = status.get("as_of") or status.get("quote_date")
    quote_date = date_text(status.get("quote_date") or price_as_of)
    cache = cache_block(api_status, observed_at, config.TTL_PRICE,
                        fetched_at=observed_at, now=stamp_now)

    trade = to_et(price_as_of)
    trade_date = trade.date() if trade else (dt.date.fromisoformat(quote_date) if quote_date else None)
    is_delayed = status.get("is_delayed")
    delay_label = "실시간" if is_delayed is False else "지연/종가"

    # 일별 봉(종가) 입력과 실제 체결 시각을 **입력이 밝힌 값**으로 구분한다.
    # (09:30 ET 라는 시각만 보고 종가로 단정하지 않는다 — 09:30 실제 체결도 있다.)
    explicit_daily = status.get("is_daily_close")
    if explicit_daily is None:
        daily_close = str(status.get("basis") or "") == "historical_close_on_or_before_as_of"
        daily_source = "basis"
    else:
        daily_close = bool(explicit_daily)
        daily_source = "is_daily_close"
    bar_interval = status.get("bar_interval") or ("1d" if daily_close else None)
    if trade is not None:
        if daily_close:
            trade_display = (f"가격 {trade.date().isoformat()} 종가 ET"
                             + (" (지연)" if is_delayed is not False else ""))
        else:
            trade_display = f"가격 {trade.strftime('%Y-%m-%d %H:%M')} ET ({delay_label})"
    elif quote_date:
        trade_display = f"가격 {quote_date} 종가 ET ({delay_label})"
    else:
        # 시각이 없으면 조회 시각으로 대체하지 않는다.
        trade_display = "가격 시각 미확인"

    exchange = status.get("exchange")
    calendar_key, calendar_basis = calendar_for_exchange(exchange)
    expected = expected_trade_date(as_of=as_of, now=stamp_now, calendar_key=calendar_key)
    expected_info = session_info(expected) if expected else {"close_et": None, "early_close": None}
    error = api_status == "error"
    stale = bool(trade_date is not None and expected is not None and trade_date < expected
                 and not error)
    # 거래 시각 자체가 없으면 '가격 시각 미확인', 달력이 답을 못 하면 '거래일 미확인'.
    unverified = (trade_date is None or expected is None) and not error
    if trade_date is not None and expected is not None and trade_date < expected:
        calendar_expected = session_info(trade_date)
        if calendar_expected["status"] == CALENDAR_SESSION:
            stale_reason = (f"거래 시각 {trade_date.isoformat()} 이 가장 최근 완료 거래일 "
                            f"{expected.isoformat()} 보다 이전 — 휴장이 아니라 데이터 누락(stale)")
        else:
            stale_reason = (f"거래 시각 {trade_date.isoformat()} 은 거래일이 아니고, "
                            f"가장 최근 완료 거래일은 {expected.isoformat()}")
    else:
        stale_reason = None
    if trade_date is None:
        unverified_reason = "원천이 거래 시각(price_as_of)을 주지 않음 — 조회 시각으로 대체하지 않음"
    elif expected is None:
        unverified_reason = ("거래일 확인 불가 — "
                             + (session_info(trade_date).get("reason")
                                or calendar_basis or "거래소 달력이 답하지 않음"))
    else:
        unverified_reason = None

    state = _state(stale, unverified, error)
    return {
        "state": state,
        "price_as_of": price_as_of,
        "quote_date": quote_date,
        "trade_time_et": trade.strftime("%Y-%m-%d %H:%M:%S %Z") if trade else None,
        "trade_date": trade_date.isoformat() if trade_date else None,
        "trade_display": trade_display,
        "time_basis": ("daily_bar_close" if daily_close else ("quote_time" if trade else None)),
        "time_basis_source": daily_source,
        "is_daily_close": bool(daily_close),
        "bar_interval": bar_interval,
        "basis": status.get("basis"),
        "exchange": exchange,
        "is_delayed": is_delayed,
        "delay_label": delay_label,
        "delay_note": status.get("note"),
        "observed_at": observed_at,
        "observed_display": _observed_display(cache),
        "cache": cache,
        "expected_trade_date": expected.isoformat() if expected else None,
        "expected_session_close_et": (expected_info["close_et"].strftime("%H:%M")
                                      if expected_info.get("close_et") else None),
        "expected_early_close": (bool(expected_info.get("early_close"))
                                 if expected_info.get("early_close") is not None else None),
        "calendar_key": calendar_key,
        "calendar_basis": calendar_basis,
        "calendar_source": CALENDAR_SOURCE,
        "calendar_note": CALENDAR_NOTE,
        "stale": stale,
        "stale_reason": stale_reason,
        "unverified": unverified,
        "unverified_reason": unverified_reason,
        "error": status.get("error"),
        "badges": badges(state, stale_text="가격 오래됨",
                         unverified_text=("가격 시각 미확인" if trade_date is None
                                          else "거래일 미확인")),
    }


def _observed_display(cache: dict[str, Any]) -> str:
    """보조 표기 ``조회 12-17 23:50 KST · 캐시/신규`` — 조회 시각과 캐시 여부를 함께."""
    if cache.get("observed_kst") is None:
        return "조회 시각 미확인"
    return f"조회 {cache['observed_kst']} · {cache.get('label') or CACHE_UNKNOWN}"


# ---------------------------------------------------------------------------
# 2) 공시 — 기간(period_end) · 제출일(filed) · 캐시 시각
# ---------------------------------------------------------------------------
def filing_cache_freshness(status: dict[str, Any] | None, ttl_seconds: int, *,
                           label: str, now: dt.datetime | None = None) -> dict[str, Any]:
    """companyfacts(7일) · submissions(6시간) 캐시 한 건의 상태."""
    status = status or {}
    cache = cache_block(status.get("api_status"), status.get("observed_at"), ttl_seconds,
                        fetched_at=status.get("fetched_at"), now=now)
    error = str(status.get("api_status") or "") == "error"
    unverified = cache.get("observed_kst") is None and not error
    # 오래됨은 **TTL 경과 후 재조회 실패(stale_cache)** 인 경우만 — 제출일이 오래된 것만으로는 아니다.
    stale = str(status.get("api_status") or "") == "stale_cache" or bool(cache.get("expired"))
    state = _state(stale, unverified, error)
    if cache.get("fetched_kst"):
        source_display = f"{label} 수신 {cache['fetched_kst']} · {cache.get('label')}"
    elif cache.get("observed_kst"):
        source_display = f"{label} 조회 {cache['observed_kst']} · {cache.get('label')}"
    else:
        source_display = f"{label} 수신 시각 미확인"
    return {
        "state": state,
        "label": label,
        "api_status": status.get("api_status"),
        "fetched_at": status.get("fetched_at"),
        "observed_at": status.get("observed_at"),
        "fetched_display": (f"원본 수신 {cache['fetched_kst']}" if cache.get("fetched_kst")
                            else "원본 수신 시각 미확인"),
        "observed_display": _observed_display(cache),
        "source_display": source_display,
        "cache": cache,
        "ttl_seconds": ttl_seconds,
        "stale": bool(stale),
        "unverified": bool(unverified),
        "error": status.get("error"),
        "badges": badges(state, stale_text="공시 캐시 오래됨",
                         unverified_text="공시 캐시 시각 미확인"),
    }


def filings_freshness(sec_status: dict[str, Any] | None,
                      filings: list[dict[str, Any]] | None = None, *,
                      submissions_status: dict[str, Any] | None = None,
                      now: dt.datetime | None = None) -> dict[str, Any]:
    """공시 항목 전체 — companyfacts/submissions 캐시 + 표시용 기간·제출일 목록."""
    companyfacts = filing_cache_freshness(sec_status, config.TTL_COMPANY_FACTS,
                                          label="companyfacts", now=now)
    submissions = (filing_cache_freshness(submissions_status, config.TTL_SUBMISSIONS,
                                          label="submissions", now=now)
                   if submissions_status is not None else None)
    items = []
    for entry in (filings or []):
        items.append({
            "form": entry.get("form"),
            "accn": entry.get("accession") or entry.get("accn"),
            "period_end": entry.get("period_end") or entry.get("report_date"),
            "filed": entry.get("filed") or entry.get("filing_date"),
            "period_display": period_display(entry.get("period_end") or entry.get("report_date")),
            "filed_display": filed_display(entry.get("filed") or entry.get("filing_date")),
            "source_display": filing_text(entry.get("period_end") or entry.get("report_date"),
                                          entry.get("filed") or entry.get("filing_date"),
                                          entry.get("form"),
                                          entry.get("accession") or entry.get("accn")),
        })
    return {"companyfacts": companyfacts, "submissions": submissions, "items": items,
            "state": companyfacts["state"]}


# ---------------------------------------------------------------------------
# 3) 계산 — generated_at 과 캐시 응답 구분
# ---------------------------------------------------------------------------
def compute_freshness(generated_at: Any, *, now: dt.datetime | None = None,
                      ttl_seconds: int | None = None, kind: str = "analyze",
                      cache: dict[str, Any] | None = None) -> dict[str, Any]:
    """분석(6시간)·스캔(30분) 캐시 응답 구분 — 캐시면 **원래 generated_at 유지** + ``캐시`` 표시."""
    stamp_now = now or now_dt()
    ttl = config.TTL_ANALYZE if ttl_seconds is None and kind == "analyze" else (
        config.TTL_SCREEN if ttl_seconds is None else ttl_seconds)
    info = cache or {}
    hit = bool(info.get("hit"))
    recompute_failed = bool(info.get("recompute_failed"))
    age = age_seconds(generated_at, stamp_now)
    expired = age is not None and ttl > 0 and age > ttl
    unverified = generated_at in (None, "")
    stale = bool(recompute_failed and (expired or info.get("expired")))
    label = "캐시(재계산 실패)" if stale else (CACHE_HIT if hit else CACHE_FRESH)
    state = _state(stale, unverified, False)
    if unverified:
        display = "계산 시각 미확인"
    else:
        display = f"계산 {kst_text(generated_at)}"
    return {
        "state": state,
        "kind": kind,
        "generated_at": generated_at,
        "display": display,
        "cache_label": label,
        "cache_hit": hit,
        "age_seconds": round(age, 1) if age is not None else None,
        "ttl_seconds": ttl,
        "expired": bool(expired),
        "recompute_failed": recompute_failed,
        "stale": stale,
        "stale_reason": (f"캐시 TTL {ttl}초 경과 후 재계산 실패 — 원래 계산 시각 "
                         f"{kst_text(generated_at)} 결과를 그대로 표시" if stale else None),
        "unverified": unverified,
        "badges": badges(state, stale_text="계산 결과 오래됨", unverified_text="계산 시각 미확인"),
    }


# ---------------------------------------------------------------------------
# 4) 금리(보조) — 고시일과 캐시
# ---------------------------------------------------------------------------
def treasury_freshness(rf_status: dict[str, Any] | None, *,
                       now: dt.datetime | None = None) -> dict[str, Any]:
    """``10년물 2026-12-16 고시`` — 고시일이 주말로 오래된 것은 정상, TTL 경과 캐시만 오래됨."""
    status = rf_status or {}
    stamp_now = now or now_dt()
    cache = cache_block(status.get("api_status"), status.get("observed_at"),
                        config.TTL_TREASURY, fetched_at=status.get("observed_at"), now=stamp_now)
    quote_date = date_text(status.get("quote_date") or status.get("as_of"))
    error = status.get("api_status") == "error"
    unverified = quote_date is None and not error
    stale = (str(status.get("api_status")) == "stale_cache"
             or (str(status.get("api_status")) == "cached" and bool(cache.get("expired"))
                 and not error))
    state = _state(stale, unverified, error)
    return {
        "state": state,
        "quote_date": quote_date,
        "quote_display": (f"10년물 {quote_date} 고시" if quote_date else "10년물 고시일 미확인"),
        "observed_display": _observed_display(cache),
        "cache": cache,
        "stale": bool(stale),
        "unverified": bool(unverified),
        "error": status.get("error"),
        "badges": badges(state, stale_text="금리 캐시 오래됨", unverified_text="금리 고시일 미확인"),
    }


# ---------------------------------------------------------------------------
# 조합 — analyze() 응답의 ``freshness`` 블록
# ---------------------------------------------------------------------------
def delay_contract(price_status: dict[str, Any] | None,
                   rf_status: dict[str, Any] | None,
                   meta_is_delayed: Any) -> dict[str, Any]:
    """``is_delayed`` 가 시세·금리 **모두** 반영되는지 점검(계약 불일치 표시만, 판정 불변)."""
    price = (price_status or {}).get("is_delayed")
    risk_free = (rf_status or {}).get("is_delayed")
    combined = bool(price) or bool(risk_free)
    return {
        "price_is_delayed": price,
        "risk_free_is_delayed": risk_free,
        "combined_is_delayed": combined,
        "meta_is_delayed": meta_is_delayed,
        "contract_match": (meta_is_delayed is None or bool(meta_is_delayed) == combined),
        "note": ("meta.is_delayed 는 기존 계약 값을 그대로 둔다(판정 불변). 시세·금리를 모두 반영한 "
                 "값은 combined_is_delayed 이며, 두 값이 다르면 contract_match=false 로 남긴다."),
    }


def build_freshness(company: dict[str, Any], generated_at: Any, *,
                    as_of: str | None = None,
                    compute_cache: dict[str, Any] | None = None,
                    compute_kind: str = "analyze",
                    submissions_status: dict[str, Any] | None = None,
                    filings: list[dict[str, Any]] | None = None,
                    meta_is_delayed: Any = None,
                    now: dt.datetime | None = None) -> dict[str, Any]:
    """analyze 결과에 붙는 세 시각 블록(가격 · 공시 · 계산 + 금리 보조)."""
    status = company.get("status") or {}
    price_status = status.get("market_price") or {}
    rf_status = status.get("risk_free_10y") or {}
    sec_status = status.get("sec_companyfacts") or {}
    stamp = now or now_dt()
    price = price_freshness(price_status, now=stamp, as_of=as_of)
    filings_block = filings_freshness(sec_status, filings, submissions_status=submissions_status,
                                     now=stamp)
    compute = compute_freshness(generated_at, now=stamp, kind=compute_kind,
                                cache=compute_cache)
    treasury = treasury_freshness(rf_status, now=stamp)
    return {
        "schema": FRESHNESS_SCHEMA,
        "as_of_mode": as_of,
        "now": stamp.isoformat(timespec="seconds"),
        "price": price,
        "filings": filings_block,
        "compute": compute,
        "treasury": treasury,
        "is_delayed": delay_contract(price_status, rf_status, meta_is_delayed),
        "calendar_source": CALENDAR_SOURCE,
        "calendar_note": CALENDAR_NOTE,
        "principles": [
            "가격 거래 시각(price_as_of)·공시 제출일(filed)·계산 시각(generated_at)은 서로 대체하지 않는다",
            "새로 조회했다고 원본 날짜나 계산 시각을 갱신하지 않는다",
            "임의의 일수 문턱을 만들지 않고 기존 TTL 상수와 거래일 비교만 쓴다",
            "오래됨은 해당 항목에만, 시각 누락은 미확인으로 표시한다",
        ],
    }


def compact(freshness: dict[str, Any] | None) -> dict[str, Any]:
    """스캔 행에 싣는 축약 블록(화면 표시에 필요한 값만)."""
    block = freshness or {}
    price = block.get("price") or {}
    compute = block.get("compute") or {}
    filings = block.get("filings") or {}
    companyfacts = filings.get("companyfacts") or {}
    treasury = block.get("treasury") or {}
    return {
        "price": {
            "state": price.get("state"),
            "trade_display": price.get("trade_display"),
            "observed_display": price.get("observed_display"),
            "expected_trade_date": price.get("expected_trade_date"),
            "is_daily_close": price.get("is_daily_close"),
            "bar_interval": price.get("bar_interval"),
            "stale": price.get("stale"),
            "unverified": price.get("unverified"),
            "badges": price.get("badges") or [],
        },
        "filings": {
            "state": companyfacts.get("state"),
            "source_display": companyfacts.get("source_display"),
            "stale": companyfacts.get("stale"),
            "unverified": companyfacts.get("unverified"),
            "badges": companyfacts.get("badges") or [],
            "items": filings.get("items") or [],
        },
        "compute": {
            "state": compute.get("state"),
            "display": compute.get("display"),
            "cache_label": compute.get("cache_label"),
            "stale": compute.get("stale"),
            "unverified": compute.get("unverified"),
            "badges": compute.get("badges") or [],
        },
        "treasury": {
            "state": treasury.get("state"),
            "quote_display": treasury.get("quote_display"),
            "observed_display": treasury.get("observed_display"),
            "badges": treasury.get("badges") or [],
        },
    }


# ---------------------------------------------------------------------------
# 캐시 응답 — 원본 시각은 그대로, freshness 판정만 요청 시점(now)으로 재계산
# ---------------------------------------------------------------------------
def extract_inputs(block: dict[str, Any] | None) -> dict[str, Any]:
    """캐시에 보관할 **판정 입력**(원천 시각·상태). 표시 문자열·stale 판정은 담지 않는다.

    이 입력만 있으면 요청 시점의 ``now`` 로 stale/TTL 을 다시 계산할 수 있다.
    """
    block = block or {}
    price = block.get("price") or {}
    price_cache = price.get("cache") or {}
    filings = block.get("filings") or {}
    companyfacts = filings.get("companyfacts") or {}
    cf_cache = companyfacts.get("cache") or {}
    submissions = filings.get("submissions") or {}
    sub_cache = submissions.get("cache") or {}
    treasury = block.get("treasury") or {}
    treasury_cache = treasury.get("cache") or {}
    compute = block.get("compute") or {}

    def filing_status(source: dict[str, Any], cache: dict[str, Any]) -> dict[str, Any] | None:
        if not source:
            return None
        return {"api_status": source.get("api_status"),
                "observed_at": source.get("observed_at"),
                "fetched_at": source.get("fetched_at"),
                "error": source.get("error")}

    return {
        "schema": block.get("schema"),
        "as_of_mode": block.get("as_of_mode"),
        # 원본 세 시각(가격 거래·공시·계산)은 그대로 보관한다.
        "price": {"api_status": price_cache.get("api_status"),
                  "observed_at": price.get("observed_at"),
                  "as_of": price.get("price_as_of"),
                  "quote_date": price.get("quote_date"),
                  "is_delayed": price.get("is_delayed"),
                  "is_daily_close": price.get("is_daily_close"),
                  "bar_interval": price.get("bar_interval"),
                  "basis": price.get("basis"),
                  "exchange": price.get("exchange"),
                  "note": price.get("delay_note"),
                  "error": price.get("error")},
        "filings": {"companyfacts": filing_status(companyfacts, cf_cache),
                    "submissions": filing_status(submissions, sub_cache)},
        "treasury": ({"api_status": treasury_cache.get("api_status"),
                      "observed_at": treasury.get("observed_at"),
                      "quote_date": treasury.get("quote_date"),
                      "error": treasury.get("error")}
                     if treasury else None),
        "items": filings.get("items") or [],
        "is_delayed": block.get("is_delayed"),
        "generated_at": compute.get("generated_at"),
        "compute": {"ttl_seconds": compute.get("ttl_seconds"), "kind": compute.get("kind"),
                    "hit": compute.get("cache_hit"),
                    "recompute_failed": compute.get("recompute_failed")},
    }


def build_from_inputs(inputs: dict[str, Any] | None,
                      now: dt.datetime | None = None) -> dict[str, Any]:
    """보관한 판정 입력으로 **요청 시점(now)** 의 freshness 블록을 다시 만든다."""
    inputs = inputs or {}
    stamp = now or now_dt()
    as_of = inputs.get("as_of_mode")
    price = price_freshness(inputs.get("price"), now=stamp, as_of=as_of)
    filings_input = inputs.get("filings") or {}
    companyfacts = filing_cache_freshness(filings_input.get("companyfacts"),
                                          config.TTL_COMPANY_FACTS,
                                          label="companyfacts", now=stamp)
    submissions = (filing_cache_freshness(filings_input.get("submissions"),
                                          config.TTL_SUBMISSIONS,
                                          label="submissions", now=stamp)
                   if filings_input.get("submissions") is not None else None)
    compute_input = inputs.get("compute") or {}
    kind = compute_input.get("kind") or "analyze"
    compute = compute_freshness(inputs.get("generated_at"), now=stamp, kind=kind,
                                ttl_seconds=compute_input.get("ttl_seconds"),
                                cache={"hit": compute_input.get("hit"),
                                       "recompute_failed": compute_input.get("recompute_failed")})
    treasury = (treasury_freshness(inputs.get("treasury"), now=stamp)
                if inputs.get("treasury") is not None else
                {"state": STATE_UNVERIFIED, "quote_date": None,
                 "quote_display": "10년물 고시일 미확인", "observed_display": "조회 시각 미확인",
                 "cache": {}, "stale": False, "unverified": True, "error": None,
                 "badges": badges(STATE_UNVERIFIED, unverified_text="금리 고시일 미확인")})
    return {
        "schema": inputs.get("schema") or FRESHNESS_SCHEMA,
        "as_of_mode": as_of,
        "now": stamp.isoformat(timespec="seconds"),
        "price": price,
        "filings": {"companyfacts": companyfacts, "submissions": submissions,
                    "items": inputs.get("items") or [],
                    "state": companyfacts["state"]},
        "compute": compute,
        "treasury": treasury,
        "is_delayed": inputs.get("is_delayed"),
        "calendar_source": CALENDAR_SOURCE,
        "calendar_note": CALENDAR_NOTE,
        "recomputed_at": stamp.isoformat(timespec="seconds"),
        "principles": [
            "가격 거래 시각(price_as_of)·공시 제출일(filed)·계산 시각(generated_at)은 서로 대체하지 않는다",
            "캐시 응답도 원본 세 시각은 그대로 두고 stale/TTL 판정만 요청 시점(now)으로 다시 계산한다",
            "임의의 일수 문턱을 만들지 않고 기존 TTL 상수와 거래소 달력의 거래일 비교만 쓴다",
            "오래됨은 해당 항목에만, 시각 누락과 거래일 확인 불가는 미확인으로 표시한다",
        ],
    }


def retime(block: dict[str, Any] | None, now: dt.datetime | None = None) -> dict[str, Any]:
    """캐시에 저장된 freshness 블록 → 같은 원본 시각 + 요청 시점 기준 판정."""
    return build_from_inputs(extract_inputs(block), now)


def row_freshness(row: dict[str, Any], now: dt.datetime | None = None) -> dict[str, Any]:
    """스캔 행의 축약 freshness 를 요청 시점 기준으로 다시 판정한다(원본 시각 불변)."""
    inputs = row.get("freshness_inputs")
    if not inputs:
        return row.get("freshness") or {}
    return compact(build_from_inputs(inputs, now))
