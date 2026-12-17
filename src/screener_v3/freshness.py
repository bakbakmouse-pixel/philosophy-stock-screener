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

거래일 달력 원천(휴장일 목록)은 기준 SHA 코드에 없어서 **확인하지 못했다**(설계 §3).
그래서 거래일 비교는 평일 규칙만 쓰고, 휴장일에는 오탐이 날 수 있다는 사실을
``calendar_source`` · ``note`` 에 그대로 남긴다.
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

CALENDAR_SOURCE = "weekday_rule_no_holiday_calendar"
CALENDAR_NOTE = ("거래일 비교는 평일 규칙(미국 장 마감 16:00 ET)만 쓴다. "
                 "휴장일 달력 원천은 확인하지 못해 휴장일에는 오탐이 날 수 있다(설계 §3 미확인).")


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
def _previous_weekday(day: dt.date) -> dt.date:
    day = day - dt.timedelta(days=1)
    while day.weekday() > 4:
        day -= dt.timedelta(days=1)
    return day


def most_recent_completed_trading_day(now: dt.datetime | None = None) -> dt.date:
    """가장 최근에 **완료된** 거래일(평일). 주말·장 마감 전에는 직전 평일."""
    stamp = (now or now_dt()).astimezone(ET)
    today = stamp.date()
    if today.weekday() < 5 and stamp.time() >= MARKET_CLOSE_ET:
        return today
    return _previous_weekday(today)


def expected_trade_date(*, as_of: str | None = None,
                        now: dt.datetime | None = None) -> dt.date:
    """가격이 가리켜야 할 거래일. ``as_of`` 재현이면 그 날짜까지의 마지막 평일."""
    if as_of:
        try:
            day = dt.date.fromisoformat(str(as_of)[:10])
        except ValueError:
            return most_recent_completed_trading_day(now)
        if day.weekday() < 5:
            return day
        return _previous_weekday(day)
    return most_recent_completed_trading_day(now)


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
    """``status.market_price`` 블록 → 가격 항목 표시·stale·미확인."""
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

    # Yahoo 일별 봉은 세션 시작(09:30 ET) 시각으로 찍혀 온다. 그걸 "09:30 거래"로 읽히게 두면
    # 사실과 달라지므로, 일별 종가 입력이면 시각을 지어내지 않고 **종가**로 표기한다.
    daily_close = (str(status.get("basis") or "") == "historical_close_on_or_before_as_of"
                   or (trade is not None and trade.hour == 9 and trade.minute == 30))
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

    expected = expected_trade_date(as_of=as_of, now=stamp_now)
    note = str(status.get("note") or "")
    holiday_note = ("휴장" in note) or ("직전 거래일" in note)
    error = api_status == "error"
    unverified = trade_date is None and not error
    stale = bool(trade_date is not None and trade_date < expected and not holiday_note
                 and not error)
    if stale:
        stale_reason = (f"거래 시각 {trade_date.isoformat()} 이 가장 최근 완료 거래일 "
                        f"{expected.isoformat()} 보다 이전")
    elif holiday_note:
        stale_reason = "휴장일 — 직전 거래일 종가(정상)"
    else:
        stale_reason = None

    state = _state(stale, unverified, error)
    return {
        "state": state,
        "price_as_of": price_as_of,
        "trade_time_et": trade.strftime("%Y-%m-%d %H:%M:%S %Z") if trade else None,
        "trade_date": trade_date.isoformat() if trade_date else None,
        "trade_display": trade_display,
        "time_basis": ("daily_bar_close" if daily_close else ("quote_time" if trade else None)),
        "is_delayed": is_delayed,
        "delay_label": delay_label,
        "delay_note": status.get("note"),
        "observed_at": observed_at,
        "observed_display": _observed_display(cache),
        "cache": cache,
        "expected_trade_date": expected.isoformat(),
        "calendar_source": CALENDAR_SOURCE,
        "calendar_note": CALENDAR_NOTE,
        "stale": stale,
        "stale_reason": stale_reason,
        "unverified": unverified,
        "unverified_reason": ("원천이 거래 시각(price_as_of)을 주지 않음 — 조회 시각으로 대체하지 않음"
                              if unverified else None),
        "error": status.get("error"),
        "badges": badges(state, stale_text="가격 오래됨", unverified_text="가격 시각 미확인"),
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
