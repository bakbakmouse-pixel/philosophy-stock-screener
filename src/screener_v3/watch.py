"""조건 발화 워치 — 저장된 판정이 다시 볼 가치가 있는지 싸게 확인한다 (계약 §17).

무엇을 하는가
-------------
매 주기 전체 종목을 다시 분석하지 않는다. **Journal 에 저장된 종목(또는 요청한 티커 목록)** 에 대해
다음 세 조건만 확인하고, **하나라도 발화(trigger)한 종목**만 골라 ``REANALYZE`` 로 표시한다.

1. ``NEW_FILING`` — 저장된 공시(``filing_date``/``accession``)보다 새로운 10-K/10-Q 가
   SEC submissions 에 올라옴
2. ``PRICE_MOVE`` — 저장 시점 가격 대비 변동률이 임계치(기본 ±5%)를 넘음
3. ``DRIFT_STATUS_CHANGE`` — Journal ``drift_check.status`` 가 ``warning``/``disproved`` 로 악화

경량 원칙
---------
* 공시 목록은 submissions 캐시(6시간)만 본다. 원문 HTML 은 받지 않는다.
* 현재가는 Yahoo 공개 chart(TTL 10분) 한 번.
* ``drift_check`` 대조는 **새 공시나 가격 변동이 감지된 종목에만** 수행한다(그 둘이 바뀌지 않으면
  재무·가격 입력이 그대로이므로 대조 결과도 같다). ``force_drift=true`` 면 전 종목에 수행한다.
* 실패는 발화가 아니다. 확인하지 못한 검사는 ``status: "unknown"`` 으로 남기고 이유를 적는다
  (모르는 것을 '조용함'으로 바꾸지 않는다).
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Callable, Iterable

from . import config, edgar, journal, market, sources

TRIGGER_NEW_FILING = "NEW_FILING"
TRIGGER_PRICE_MOVE = "PRICE_MOVE"
TRIGGER_DRIFT_STATUS_CHANGE = "DRIFT_STATUS_CHANGE"
TRIGGER_CODES = (TRIGGER_NEW_FILING, TRIGGER_PRICE_MOVE, TRIGGER_DRIFT_STATUS_CHANGE)

ACTION_REANALYZE = "REANALYZE"
ACTION_NONE = "NONE"
ACTION_ENUM = (ACTION_REANALYZE, ACTION_NONE)

DETERIORATED_STATUSES = (journal.DRIFT_WARNING, journal.DRIFT_DISPROVED)

STATUS_OK = "ok"
STATUS_UNKNOWN = "unknown"
STATUS_SKIPPED = "skipped"
STATUS_NOT_APPLICABLE = "not_applicable"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def normalize_price_threshold(value: Any, default: float | None = None) -> float:
    """가격 변동 임계치 검증 — 비율(0.05 = 5%)만 받는다.

    ``0 < x <= 1`` 밖의 값(예: 5, 0, -0.1)은 조용히 고치지 않고 ``ValueError`` 로 알린다.
    """
    limit = config.WATCH_PRICE_THRESHOLD if default is None else default
    if value is None or value == "":
        return limit
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"price_threshold 는 소수 비율이어야 합니다: {value!r}") from None
    if not (0 < number <= 1):
        raise ValueError("price_threshold 는 0 초과 1 이하의 소수 비율이어야 합니다"
                         f"(0.05 = ±5%): {value!r}")
    return number


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out else None


def _r(value: Any, digits: int = 6) -> float | None:
    number = _num(value)
    return None if number is None else round(number, digits)


def _check(code: str, *, triggered: bool, status: str, reason: str | None = None,
           detail: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"code": code, "triggered": bool(triggered), "status": status,
            "reason": reason, "detail": detail or {}}


# ---------------------------------------------------------------------------
# 1) NEW_FILING
# ---------------------------------------------------------------------------
def resolve_latest_filing(fetched: dict[str, Any] | None) -> dict[str, Any] | None:
    """공시 조회 결과에서 비교할 '가장 최근 10-K/10-Q' 한 건을 꺼낸다.

    ``sources.latest_filing_summary`` 처럼 ``{"latest": {...}}`` 로 감싼 응답과 평평한 dict 를
    모두 받아준다. 없으면 ``None``(모르는 값을 발화로 바꾸지 않는다).
    """
    if not isinstance(fetched, dict):
        return None
    latest = fetched.get("latest")
    if isinstance(latest, dict) and latest.get("filing_date"):
        return latest
    if fetched.get("filing_date"):
        return fetched
    return None


def check_new_filing(stored: dict[str, Any], latest: dict[str, Any] | None) -> dict[str, Any]:
    """저장된 공시보다 새 10-K/10-Q 가 있는가.

    ``stored`` 는 Journal 항목의 ``financial_basis``(``latest_filed``) 등에서 만든 기준값:
    ``{"filing_date": "2024-03-13", "accession": "0000354950-24-000062"}``.
    """
    stored_date = stored.get("filing_date")
    stored_accession = stored.get("accession")
    if not latest:
        return _check(TRIGGER_NEW_FILING, triggered=False, status=STATUS_UNKNOWN,
                      reason="SEC submissions 에서 10-K/10-Q 목록을 확보하지 못했다 — 새 공시 여부 미확인",
                      detail={"stored": stored, "latest": None})
    latest_date = latest.get("filing_date")
    latest_accession = latest.get("accession")
    if not stored_date:
        return _check(TRIGGER_NEW_FILING, triggered=False, status=STATUS_UNKNOWN,
                      reason="저장된 판정의 공시 제출일이 없어 비교할 수 없다",
                      detail={"stored": stored, "latest": latest})
    detail = {"stored": {"filing_date": stored_date, "accession": stored_accession},
              "latest": {"form": latest.get("form"), "filing_date": latest_date,
                         "accession": latest_accession, "report_date": latest.get("report_date")}}
    if latest_date and latest_date > stored_date:
        return _check(TRIGGER_NEW_FILING, triggered=True, status=STATUS_OK,
                      reason=(f"새 공시 {latest.get('form')} {latest_date} 접수 "
                              f"(저장 시점 최신 {stored_date}) — 재분석 필요"),
                      detail=detail)
    if latest_date == stored_date and latest_accession and stored_accession \
            and latest_accession != stored_accession:
        return _check(TRIGGER_NEW_FILING, triggered=True, status=STATUS_OK,
                      reason=(f"같은 날({latest_date}) 다른 접수번호의 공시가 최신이다 "
                              f"({stored_accession} → {latest_accession})"),
                      detail=detail)
    return _check(TRIGGER_NEW_FILING, triggered=False, status=STATUS_OK,
                  reason=f"새 10-K/10-Q 없음 (최신 {latest_date} {latest.get('form')})",
                  detail=detail)


# ---------------------------------------------------------------------------
# 2) PRICE_MOVE
# ---------------------------------------------------------------------------
def check_price_move(stored_price: Any, current: dict[str, Any] | None, threshold: float,
                     *, stored_price_as_of: str | None = None) -> dict[str, Any]:
    """저장 시점 가격 대비 변동률이 임계치를 넘었는가(절대값, 상승·하락 모두)."""
    base = _num(stored_price)
    price = _num((current or {}).get("price"))
    if base is None or base == 0:
        return _check(TRIGGER_PRICE_MOVE, triggered=False, status=STATUS_UNKNOWN,
                      reason="저장된 판정의 가격이 없어 변동률을 계산할 수 없다",
                      detail={"stored_price": stored_price, "threshold": threshold})
    if price is None:
        return _check(TRIGGER_PRICE_MOVE, triggered=False, status=STATUS_UNKNOWN,
                      reason="현재가를 조회하지 못했다 — 가격 변동 미확인",
                      detail={"stored_price": base, "threshold": threshold,
                              "price_api_status": (current or {}).get("api_status"),
                              "error": (current or {}).get("error")})
    change = (price - base) / base
    triggered = abs(change) >= threshold
    direction = "상승" if change > 0 else ("하락" if change < 0 else "변동없음")
    reason = (f"가격 {base:,.2f} → {price:,.2f} ({change:+.2%}, {direction}) "
              f"{'≥' if triggered else '<'} 임계치 ±{threshold:.2%}")
    return _check(TRIGGER_PRICE_MOVE, triggered=triggered, status=STATUS_OK,
                  reason=reason,
                  detail={"stored_price": base, "stored_price_as_of": stored_price_as_of,
                          "current_price": price, "current_price_as_of": (current or {}).get("as_of"),
                          "change": _r(change), "threshold": threshold,
                          "direction": direction, "price_is_delayed": (current or {}).get("is_delayed")})


# ---------------------------------------------------------------------------
# 3) DRIFT_STATUS_CHANGE
# ---------------------------------------------------------------------------
def check_drift(entry: dict[str, Any] | None, *, drift: dict[str, Any] | None,
                ran: bool, reason: str | None = None) -> dict[str, Any]:
    """Journal drift_check 상태가 warning/disproved 로 악화됐는가."""
    if entry is None:
        return _check(TRIGGER_DRIFT_STATUS_CHANGE, triggered=False, status=STATUS_NOT_APPLICABLE,
                      reason="Journal 에 고정된 판정이 없다 — 대조할 기준이 없음")
    if not ran:
        return _check(TRIGGER_DRIFT_STATUS_CHANGE, triggered=False, status=STATUS_SKIPPED,
                      reason=reason or "새 공시·가격 변동이 없어 대조를 생략했다(경량 워치)")
    if drift is None:
        return _check(TRIGGER_DRIFT_STATUS_CHANGE, triggered=False, status=STATUS_UNKNOWN,
                      reason=reason or "현재 분석을 구하지 못해 drift_check 를 계산하지 못했다")
    status = drift.get("status")
    triggered = status in DETERIORATED_STATUSES
    detail = {
        "drift_status": status,
        "newly_triggered": drift.get("newly_triggered") or [],
        "already_triggered_at_booking": drift.get("already_triggered_at_booking") or [],
        "deterioration": drift.get("deterioration") or [],
        "new_filings": drift.get("new_filings") or [],
        "current_label": drift.get("current_label"),
        "deltas": drift.get("deltas") or {},
        "notes": drift.get("notes") or [],
    }
    if triggered:
        reason_out = (f"drift_check={status} — 판정 이후 "
                      + ("반증 조건이 새로 성립" if status == journal.DRIFT_DISPROVED
                         else "새 공시/지표 악화"))
    else:
        reason_out = f"drift_check={status} — 판정 유지(intact)"
    return _check(TRIGGER_DRIFT_STATUS_CHANGE, triggered=triggered, status=STATUS_OK,
                  reason=reason_out, detail=detail)


# ---------------------------------------------------------------------------
# 4) 대상 · 한 건 검사 · 전체 응답
# ---------------------------------------------------------------------------
def _stored_filing_date(entry: dict[str, Any]) -> str | None:
    basis = entry.get("financial_basis") or {}
    return basis.get("latest_filed")


def _stored_filing_accession(entry: dict[str, Any]) -> str | None:
    """저장된 판정이 실제로 쓴 공시 접수번호(``financial_basis.latest_accession``)."""
    return ((entry.get("financial_basis") or {}).get("latest_accession")
            or (entry.get("financial_basis") or {}).get("accession"))


def journal_targets(tickers: Iterable[str] | None = None) -> list[dict[str, Any]]:
    """워치 대상 — Journal 저장 항목(요청 티커가 있으면 그 티커만).

    반환 항목: ``{"ticker", "entry", "baseline_source"}``. Journal 에 없는 요청 티커는
    ``entry=None`` 으로 두고 호출자가 현재 분석 스냅샷을 기준으로 쓴다.
    """
    wanted = [t.strip().upper() for t in (tickers or []) if t and str(t).strip()]
    entries = journal.entries()
    if wanted:
        out: list[dict[str, Any]] = []
        for ticker in dict.fromkeys(wanted):
            matches = [e for e in entries if str(e.get("ticker")).upper() == ticker]
            matches.sort(key=lambda e: (e.get("created_at") or "", e.get("entry_id") or ""),
                         reverse=True)
            if matches:
                out.append({"ticker": ticker, "entry": matches[0], "baseline_source": "journal"})
            else:
                out.append({"ticker": ticker, "entry": None, "baseline_source": "live_analysis"})
        return out
    ordered = sorted(entries, key=lambda e: (e.get("ticker") or "", e.get("created_at") or ""))
    latest_per_ticker: dict[str, dict[str, Any]] = {}
    for entry in ordered:  # 티커별 최신 항목 하나
        latest_per_ticker[str(entry.get("ticker") or "").upper()] = entry
    return [{"ticker": ticker, "entry": entry, "baseline_source": "journal"}
            for ticker, entry in sorted(latest_per_ticker.items()) if ticker]


def check_target(
    ticker: str,
    entry: dict[str, Any] | None,
    *,
    price_threshold: float,
    filing_fetcher: Callable[[str], dict[str, Any]],
    price_fetcher: Callable[[str], dict[str, Any]],
    analysis_fetcher: Callable[[str], dict[str, Any] | None],
    force_drift: bool = False,
    baseline_source: str = "journal",
) -> dict[str, Any]:
    """한 종목의 세 조건을 확인하고 발화 여부·권장 행동을 돌려준다."""
    errors: list[str] = []
    baseline = entry
    if baseline is None:
        # Journal 에 없는 요청 티커 — 지금 분석을 '기준선' 으로만 쓴다(고정 판정 없음).
        try:
            analysis = analysis_fetcher(ticker)
        except Exception as exc:  # noqa: BLE001
            analysis = None
            errors.append(f"현재 분석 실패: {type(exc).__name__}: {exc}")
        if analysis is not None:
            baseline = journal.build_snapshot(analysis)
            baseline["entry_id"] = None
            baseline["created_at"] = now_iso()
            baseline["baseline_source"] = "live_analysis"
        else:
            baseline = {}

    stored_price = _num((baseline.get("price") or {}).get("price"))
    stored_price_as_of = (baseline.get("price") or {}).get("price_as_of")
    stored_filing = {"filing_date": _stored_filing_date(baseline),
                     "accession": _stored_filing_accession(baseline)}

    try:
        latest = resolve_latest_filing(filing_fetcher(ticker))
    except Exception as exc:  # noqa: BLE001
        latest = None
        errors.append(f"공시 목록 조회 실패: {type(exc).__name__}: {exc}")
    filing_check = check_new_filing(stored_filing, latest)

    try:
        current_price = price_fetcher(ticker)
    except Exception as exc:  # noqa: BLE001
        current_price = None
        errors.append(f"시세 조회 실패: {type(exc).__name__}: {exc}")
    price_check = check_price_move(stored_price, current_price, price_threshold,
                                  stored_price_as_of=stored_price_as_of)

    plausible_change = filing_check["triggered"] or price_check["triggered"]
    drift: dict[str, Any] | None = None
    drift_ran = False
    drift_note = None
    if entry is not None and (force_drift or plausible_change):
        drift_ran = True
        try:
            analysis = analysis_fetcher(ticker)
            if analysis is None:
                drift_note = "현재 분석을 구하지 못했다"
            else:
                drift = journal.drift_check(entry, analysis)
        except Exception as exc:  # noqa: BLE001
            drift_note = f"현재 분석 실패: {type(exc).__name__}: {exc}"
            errors.append(drift_note)
    drift_check = check_drift(entry, drift=drift, ran=drift_ran, reason=drift_note)

    checks = {check["code"]: check for check in (filing_check, price_check, drift_check)}
    trigger_codes = [code for code in TRIGGER_CODES if checks[code]["triggered"]]
    reasons = [f"{code}: {checks[code]['reason']}" for code in trigger_codes]
    if not trigger_codes:
        reasons = ["발화 조건 없음 — " + "; ".join(
            f"{code}={checks[code]['status']}" for code in TRIGGER_CODES)]
    return {
        "ticker": ticker,
        "entry_id": (entry or {}).get("entry_id"),
        "baseline_source": ("journal" if entry is not None else baseline_source),
        "baseline": {
            "price": stored_price,
            "price_as_of": stored_price_as_of,
            "latest_filed": stored_filing.get("filing_date"),
            "accession": stored_filing.get("accession"),
            "booked_at": (entry or {}).get("created_at"),
            "verdict_label": ((entry or {}).get("verdict") or {}).get("label"),
            "total_score": ((entry or {}).get("verdict") or {}).get("total_score"),
            "as_of": ((entry or {}).get("financial_basis") or {}).get("as_of"),
        },
        "current": {
            "price": (current_price or {}).get("price"),
            "price_as_of": (current_price or {}).get("as_of"),
            "price_is_delayed": (current_price or {}).get("is_delayed"),
            "latest_filing": latest,
            "drift_status": (drift or {}).get("status"),
            "verdict_label": (drift or {}).get("current_label"),
        },
        "triggered": bool(trigger_codes),
        "trigger_codes": trigger_codes,
        "reasons": reasons,
        "recommended_action": ACTION_REANALYZE if trigger_codes else ACTION_NONE,
        "checks": checks,
        "errors": errors,
    }


def check_watch(
    *,
    tickers: Iterable[str] | None = None,
    price_threshold: Any = None,
    force_drift: bool = False,
    targets: list[dict[str, Any]] | None = None,
    filing_fetcher: Callable[[str], dict[str, Any]] | None = None,
    price_fetcher: Callable[[str], dict[str, Any]] | None = None,
    analysis_fetcher: Callable[[str], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """워치 전체 실행(계약 §17). 기본 fetcher 는 SEC submissions 캐시·Yahoo 시세·v3 분석."""
    threshold = normalize_price_threshold(price_threshold)
    if filing_fetcher is None or price_fetcher is None or analysis_fetcher is None:
        from . import service  # 순환 import 회피(서비스는 모듈 적재 시점에 watch 를 쓰지 않는다)

        if filing_fetcher is None:
            def filing_fetcher(symbol: str) -> dict[str, Any]:  # type: ignore[misc]
                info, _status = edgar.resolve_ticker(symbol)
                if info is None:
                    raise LookupError(f"SEC 티커 목록에 없는 티커입니다: {symbol}")
                return sources.latest_filing_summary(symbol, info["cik"])
        if price_fetcher is None:
            def price_fetcher(symbol: str) -> dict[str, Any]:  # type: ignore[misc]
                return market.fetch_price(symbol)
        if analysis_fetcher is None:
            def analysis_fetcher(symbol: str) -> dict[str, Any] | None:  # type: ignore[misc]
                try:
                    return service.analyze_ticker(symbol)
                except service.ServiceError:
                    return None

    selected = targets if targets is not None else journal_targets(tickers)
    items = [check_target(
        target["ticker"], target.get("entry"),
        price_threshold=threshold,
        filing_fetcher=filing_fetcher, price_fetcher=price_fetcher,
        analysis_fetcher=analysis_fetcher,
        force_drift=force_drift,
        baseline_source=target.get("baseline_source") or "journal",
    ) for target in selected]

    triggered = [item for item in items if item["triggered"]]
    by_code = {code: sum(1 for item in items if code in item["trigger_codes"]) for code in TRIGGER_CODES}
    return {
        "schema_version": config.SCHEMA_VERSION,
        "generated_at": now_iso(),
        "price_threshold": threshold,
        "drift_check_mode": "forced" if force_drift else "on_trigger",
        "trigger_codes": list(TRIGGER_CODES),
        "trigger_code_labels": dict(config.WATCH_TRIGGER_CODES),
        "recommended_action_enum": list(ACTION_ENUM),
        "targets": {
            "requested_tickers": ([str(t).upper() for t in tickers] if tickers else None),
            "count": len(items),
            "journal_entries": sum(1 for item in items if item["baseline_source"] == "journal"),
            "live_analysis_baselines": sum(1 for item in items
                                           if item["baseline_source"] != "journal"),
            "note": ("Journal 저장 종목 기준. Journal 에 없는 요청 티커는 현재 분석을 기준선으로 쓰고 "
                     "drift_check 는 적용하지 않는다(고정 판정 없음)."),
        },
        "summary": {
            "checked": len(items),
            "triggered": len(triggered),
            "not_triggered": len(items) - len(triggered),
            "by_code": by_code,
            "errors": sum(1 for item in items if item["errors"]),
        },
        "triggered_tickers": [item["ticker"] for item in triggered],
        "reanalyze": {item["ticker"]: item["trigger_codes"] for item in triggered},
        "items": items,
    }
