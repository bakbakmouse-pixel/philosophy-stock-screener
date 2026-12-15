"""Historical closing prices, verified across two independent public sources.

Stage 2 adds the Howard Marks question ("is the judgement still meaningful after
the price?") which needs a *verified* historical price.  Rules of this module:

* A price is only used when **two independent public sources** return the same
  closing value for the same trading day (tolerance ``PRICE_MATCH_TOLERANCE``).
  If only one source answers, or the two disagree, the value is ``None`` and the
  reason is written out.  No price is ever interpolated, proxied or invented.
* The raw daily series is **not** redistributed: only the few closing values the
  report actually cites are written to ``data/prices/prices_used.json`` with the
  source URL, retrieval instant and both source values, so the number can be
  re-checked by hand.  The full series stays in a git-ignored cache
  (``data/prices/raw/``) and can be rebuilt with ``python -m screen.cli prices``.
* Everything below the fetch functions is pure: it reads the price book file and
  the bundle, so the replay runs with no network.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from . import config, facts as F

PRICE_DATA_VERSION = "price-data-1.0.0"
PRICE_MATCH_TOLERANCE = 0.01        # USD; two sources must agree inside this band
USER_AGENT = "philosophy-stock-screener/1.0 (research; contact in EDGAR_IDENTITY)"

# Window kept around each requested date so a non-trading requested date (a
# Sunday fiscal-year end, a market holiday) resolves to the prior trading day.
LOOKBACK_DAYS = 10

SOURCE_YAHOO = "Yahoo Finance chart API (v8)"
SOURCE_STOCKANALYSIS = "stockanalysis.com history API"

_SOURCE_NOTES = {
    SOURCE_YAHOO: {
        "endpoint": "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
                    "?period1={p1}&period2={p2}&interval=1d&events=div%2Csplits",
        "doc": "https://query1.finance.yahoo.com/v8/finance/chart/",
        "fields": "indicators.quote[0].close (정규장 종가), indicators.adjclose[0].adjclose (배당 조정)",
        "license_note": "조회·인용 목적 사용. 원 시계열 재배포는 하지 않는다.",
    },
    SOURCE_STOCKANALYSIS: {
        "endpoint": "https://stockanalysis.com/api/symbol/s/{symbol_lower}/history?range=10Y&period=Daily",
        "doc": "https://stockanalysis.com/stocks/{symbol_lower}/history/",
        "fields": "data[].c (종가), data[].a (조정 종가), data[].t (거래일)",
        "license_note": "조회·인용 목적 사용. 원 시계열 재배포는 하지 않는다.",
    },
}


class PriceFetchError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# fetch (network) — only used by `python -m screen.cli prices`
# ---------------------------------------------------------------------------
def _get_json(url: str, timeout: int = 25) -> Any:
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/plain, */*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _fetch_yahoo(symbol: str, start: str, end: str) -> list[dict[str, Any]]:
    p1 = int(dt.datetime.fromisoformat(start).replace(tzinfo=dt.timezone.utc).timestamp())
    p2 = int(dt.datetime.fromisoformat(end).replace(tzinfo=dt.timezone.utc).timestamp())
    url = _SOURCE_NOTES[SOURCE_YAHOO]["endpoint"].format(symbol=symbol, p1=p1, p2=p2)
    payload = _get_json(url)
    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        raise PriceFetchError(f"{symbol}: Yahoo chart returned no result")
    res = result[0]
    quote = (res.get("indicators") or {}).get("quote") or [{}]
    adj = ((res.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose") or []
    tz_name = (res.get("meta") or {}).get("exchangeTimezoneName") or "America/New_York"
    tz = dt.timezone(dt.timedelta(hours=-4)) if "New_York" in tz_name else dt.timezone.utc
    rows: list[dict[str, Any]] = []
    for i, ts in enumerate(res.get("timestamp") or []):
        close = quote[0].get("close", [None] * (i + 1))[i] if quote else None
        if close is None:
            continue
        rows.append({
            "date": dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone(tz).date().isoformat(),
            "close": round(float(close), 4),
            "adjclose": round(float(adj[i]), 4) if i < len(adj) and adj[i] is not None else None,
            "exchange": (res.get("meta") or {}).get("fullExchangeName"),
            "timezone": tz_name,
        })
    return rows


def _fetch_stockanalysis(symbol: str) -> list[dict[str, Any]]:
    url = _SOURCE_NOTES[SOURCE_STOCKANALYSIS]["endpoint"].format(symbol_lower=symbol.lower())
    payload = _get_json(url)
    data = payload.get("data") or []
    rows: list[dict[str, Any]] = []
    for row in data:
        if row.get("c") is None or not row.get("t"):
            continue
        rows.append({
            "date": str(row["t"]),
            "close": round(float(row["c"]), 4),
            "adjclose": round(float(row["a"]), 4) if row.get("a") is not None else None,
        })
    return rows


def _resolve(rows: list[dict[str, Any]], requested: str) -> dict[str, Any] | None:
    """Last row dated on or before ``requested`` (never a later day)."""
    eligible = [r for r in rows if r["date"] <= requested]
    if not eligible:
        return None
    return sorted(eligible, key=lambda r: r["date"])[-1]


# ---------------------------------------------------------------------------
# which dates the replay needs
# ---------------------------------------------------------------------------
def _company_dates(bundle: dict[str, Any], ticker: str) -> set[str]:
    dates: set[str] = set()
    company = F.company_entry(bundle, ticker)
    for entry in company.get("filings", []):
        for year in F.fiscal_years(entry):
            dates.add(year["period_end"])
    return dates


def needed_dates(bundle: dict[str, Any]) -> dict[str, list[str]]:
    """Dates to quote, per symbol: observation dates + every fiscal year end."""
    observations = {o.trading_date for o in config.OBSERVATION_DATES}
    if config.FOLLOW_UP_OBSERVATION is not None:
        observations.add(config.FOLLOW_UP_OBSERVATION.trading_date)
    out: dict[str, list[str]] = {}
    for ticker in bundle.get("companies", {}):
        out[ticker] = sorted(observations | _company_dates(bundle, ticker))
    return out


# ---------------------------------------------------------------------------
# build the price book (network)
# ---------------------------------------------------------------------------
def build_price_book(bundle: dict[str, Any], book_path: Path,
                     raw_dir: Path | None = None, log=print) -> dict[str, Any]:
    dates = needed_dates(bundle)
    span_start = min(min(v) for v in dates.values())
    span_end = max(max(v) for v in dates.values())
    start = (dt.date.fromisoformat(span_start) - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    end = (dt.date.fromisoformat(span_end) + dt.timedelta(days=2)).isoformat()

    fetched_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    book: dict[str, Any] = {
        "bundle_version": PRICE_DATA_VERSION,
        "fetched_at": fetched_at,
        "role": "관측일·회계연도 말 종가. 판정(screening)에는 쓰이지 않고 price_context에만 쓰인다.",
        "price_kind": "정규장 마감 종가(close, 배당 미조정). 배당 조정 종가(adjclose)는 참고 필드.",
        "currency": "USD",
        "exchange_timezone": "America/New_York",
        "match_tolerance_usd": PRICE_MATCH_TOLERANCE,
        "lookback_days": LOOKBACK_DAYS,
        "redistribution": (
            "원 일별 시계열은 재배포하지 않는다. 이 파일에는 보고서가 인용한 종가만 "
            "출처 URL·조회 시각·두 출처 값과 함께 담는다."
        ),
        "sources": {name: dict(note, retrieved_at=fetched_at) for name, note in _SOURCE_NOTES.items()},
        "quotes": {},
        "fetch_errors": [],
    }

    for symbol, wanted in dates.items():
        log(f"[prices] {symbol}: {len(wanted)} dates ({wanted[0]}~{wanted[-1]})")
        series: dict[str, list[dict[str, Any]]] = {}
        for name, fetcher in ((SOURCE_YAHOO, lambda s: _fetch_yahoo(s, start, end)),
                              (SOURCE_STOCKANALYSIS, lambda s: _fetch_stockanalysis(s))):
            try:
                rows = fetcher(symbol)
                series[name] = rows
                if raw_dir is not None:
                    raw_dir.mkdir(parents=True, exist_ok=True)
                    (raw_dir / f"{symbol}.{name.split()[0].lower()}.json").write_text(
                        json.dumps({"source": name, "fetched_at": fetched_at,
                                    "symbol": symbol, "rows": rows}, ensure_ascii=False, indent=0),
                        encoding="utf-8")
            except Exception as exc:
                book["fetch_errors"].append({"symbol": symbol, "source": name,
                                             "error": f"{type(exc).__name__}: {exc}"})
                log(f"[prices] {symbol} {name}: 실패 {exc}")
        book["quotes"][symbol] = _quotes_for(symbol, wanted, series, fetched_at)

    book["used_closes_sha256"] = _fingerprint(book["quotes"])
    book_path.parent.mkdir(parents=True, exist_ok=True)
    book_path.write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")
    return book


def _quotes_for(symbol: str, wanted: list[str],
                series: dict[str, list[dict[str, Any]]], fetched_at: str) -> dict[str, Any]:
    quotes: dict[str, Any] = {}
    for requested in wanted:
        per_source: dict[str, dict[str, Any]] = {}
        for name, rows in series.items():
            hit = _resolve(rows, requested)
            if hit is not None:
                per_source[name] = {
                    "price_date": hit["date"],
                    "close": hit["close"],
                    "adjclose": hit.get("adjclose"),
                    "query": f"{symbol} ≤ {requested}",
                }
        entry = _judge_quote(requested, per_source)
        entry["retrieved_at"] = fetched_at
        quotes[requested] = entry
    return quotes


def _judge_quote(requested: str, per_source: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Two sources must agree; otherwise the value is null with a stated reason."""
    values = {name: q["close"] for name, q in per_source.items()}
    out: dict[str, Any] = {
        "requested_date": requested,
        "sources": per_source,
        "source_values": values,
        "value": None,
        "value_adjclose": None,
        "price_date": None,
        "price_kind": "종가(정규장 마감, 배당 미조정)",
        "verified": False,
        "max_abs_diff_usd": None,
        "status": "미확인",
        "reason": None,
    }
    if not values:
        out["reason"] = "두 출처 모두 이 날짜 이전 종가를 주지 않음"
        return out
    price_dates = {q["price_date"] for q in per_source.values()}
    if len(price_dates) > 1:
        out["status"] = "날짜 불일치"
        out["reason"] = f"출처별 사용 거래일이 다름: {sorted(price_dates)} — 가격 사용 보류"
        return out
    out["price_date"] = price_dates.pop()
    diffs = [abs(v) for v in values.values()]
    max_diff = round(max(diffs) - min(diffs), 4)
    out["max_abs_diff_usd"] = max_diff
    if len(values) < 2:
        out["status"] = "단일 출처"
        out["value"] = round(sorted(values.values())[0], 4)
        out["reason"] = (
            "출처 1곳만 응답해 교차 검증 실패. 값은 참고로만 남기고 FCF 수익률 계산에서는 뺀다"
        )
        return out
    if max_diff > PRICE_MATCH_TOLERANCE:
        out["status"] = "불일치"
        out["reason"] = (
            f"출처 간 종가 차이 ${max_diff:,.2f}가 허용 오차 ${PRICE_MATCH_TOLERANCE:,.2f}를 넘음 "
            "— 가격 사용 보류"
        )
        return out
    out["status"] = "교차 검증 통과"
    out["verified"] = True
    out["value"] = round(sum(values.values()) / len(values), 4)
    adjs = [q["adjclose"] for q in per_source.values() if q.get("adjclose") is not None]
    if adjs and max(adjs) - min(adjs) <= PRICE_MATCH_TOLERANCE:
        out["value_adjclose"] = round(sum(adjs) / len(adjs), 4)
    return out


def _fingerprint(quotes: dict[str, Any]) -> str:
    compact = {sym: {d: (q.get("value"), q.get("price_date"), q.get("status"))
                     for d, q in dates.items()} for sym, dates in quotes.items()}
    return hashlib.sha256(json.dumps(compact, sort_keys=True).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# offline access
# ---------------------------------------------------------------------------
def load_price_book(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    path = Path(path)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def quote(book: dict[str, Any] | None, symbol: str, date: str) -> dict[str, Any] | None:
    if not book:
        return None
    return (book.get("quotes") or {}).get(symbol, {}).get(date)


def _price_value(book: dict[str, Any] | None, symbol: str, date: str) -> float | None:
    entry = quote(book, symbol, date)
    if not entry or not entry.get("verified"):
        return None
    return entry.get("value")


# ---------------------------------------------------------------------------
# price_context (pure) — Howard Marks angle
# ---------------------------------------------------------------------------
def price_context(doc: dict[str, Any], book: dict[str, Any] | None,
                  peer_yields: dict[str, float] | None = None,
                  price_return: dict[str, Any] | None = None) -> dict[str, Any]:
    """Price, FCF yield at that date, 3-year average, and the peer comparison."""
    symbol = doc["symbol"]
    trading_date = doc["trading_date"]
    entry = quote(book, symbol, trading_date)
    latest_dcf = _latest_metric(doc, "diluted_fcf_per_share")
    latest_fy = doc["fiscal_period"]["latest_label"]

    ctx: dict[str, Any] = {
        "schema_version": PRICE_DATA_VERSION,
        "symbol": symbol,
        "as_of": doc["as_of"],
        "as_of_label": doc["as_of_label"],
        "observation_date": trading_date,
        "price": None,
        "valuation_basis": {
            "metric_id": "diluted_fcf_per_share",
            "fiscal_period": latest_fy,
            "value": latest_dcf["value"] if latest_dcf else None,
            "filing_accession": doc["accession"],
            "filing_url": doc["filing_url"],
            "note": "그 관측일까지 공개된 최신 연차공시의 희석주당 FCF. 이후 실적은 쓰지 않는다.",
        },
        "fcf_yield_latest": None,
        "fcf_yield_3y_avg": None,
        "fcf_yield_vs_3y_avg_pp": None,
        "peer": None,
        "price_return": price_return,
        "alternative_explanation": None,
        "limitations": [
            "단일 시점 종가와 그 시점에 알려진 희석주당 FCF의 단순 비율이다. "
            "할인율·성장률 가정을 넣은 역산(DCF)이 아니며 '시장 컨센서스'가 아니다.",
            "두 관측일 종가만 비교한 서술이며 이 표본으로 초과수익이나 예측력을 입증하지 않는다.",
        ],
    }

    if entry is None:
        ctx["limitations"].append("가격 데이터 파일에 이 날짜의 종가가 없어 가격 열은 보류다.")
        return ctx
    if not entry.get("verified"):
        ctx["price"] = {
            "value": None,
            "status": entry.get("status"),
            "reason": entry.get("reason"),
            "source_values": entry.get("source_values"),
            "requested_date": entry.get("requested_date"),
            "price_date": entry.get("price_date"),
        }
        ctx["limitations"].append(
            "가격 교차 검증에 실패해 null로 두었다(임의 가격 생성 금지). 사유: "
            + str(entry.get("reason"))
        )
        return ctx

    price = entry["value"]
    ctx["price"] = {
        "value": price,
        "currency": book.get("currency", "USD"),
        "kind": entry.get("price_kind"),
        "requested_date": entry["requested_date"],
        "price_date": entry["price_date"],
        "adjusted_close": entry.get("value_adjclose"),
        "verified": True,
        "status": entry.get("status"),
        "max_abs_diff_usd": entry.get("max_abs_diff_usd"),
        "retrieved_at": entry.get("retrieved_at"),
        "sources": [
            {"name": name, "url": book.get("sources", {}).get(name, {}).get("doc"),
             "value": info.get("close"), "price_date": info.get("price_date")}
            for name, info in (entry.get("sources") or {}).items()
        ],
        "note": (
            "요청일이 휴장일이면 직전 거래일 종가를 쓴다."
            if entry.get("price_date") != entry.get("requested_date") else None
        ),
    }

    basis = ctx["valuation_basis"]["value"]
    if basis is None or price <= 0:
        ctx["limitations"].append("희석주당 FCF가 보류라 FCF 수익률을 계산하지 않는다.")
        return ctx
    ctx["fcf_yield_latest"] = basis / price

    annual = _annual_yields(doc, book)
    ctx["annual_yields"] = annual
    values = [a["fcf_yield"] for a in annual if a.get("fcf_yield") is not None]
    if len(values) >= 2:
        avg = sum(values) / len(values)
        ctx["fcf_yield_3y_avg"] = avg
        ctx["fcf_yield_avg_years"] = len(values)
        ctx["fcf_yield_vs_3y_avg_pp"] = (ctx["fcf_yield_latest"] - avg) * 100.0
        ctx["fcf_yield_3y_avg_note"] = (
            "최근 " + str(len(values)) + "개 회계연도의 희석주당 FCF를 각 연도 말 종가로 나눈 "
            "단순 평균(교차 검증을 통과한 연도만)."
        )
        if len(values) < 3:
            ctx["limitations"].append(
                f"회계연도 말 종가가 교차 검증을 통과한 연도가 {len(values)}개뿐이라 "
                f"평균은 {len(values)}년 기준이다(필드명은 fcf_yield_3y_avg)."
            )
    else:
        ctx["limitations"].append(
            "회계연도 말 종가가 3개 미만으로 확보되어 3년 평균 FCF 수익률은 보류다."
        )

    if peer_yields is not None:
        peer_symbols = [s for s in peer_yields if s != symbol]
        if peer_symbols:
            peer = peer_symbols[0]
            peer_yield = peer_yields[peer]
            ctx["peer"] = {
                "symbol": peer,
                "fcf_yield_latest": peer_yield,
                "diff_pp": None if peer_yield is None else (ctx["fcf_yield_latest"] - peer_yield) * 100.0,
                "note": "같은 관측일의 두 회사 희석주당 FCF 수익률 차이(단순 비교, 업종 순위 아님).",
            }
    return ctx


def _annual_yields(doc: dict[str, Any], book: dict[str, Any] | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for rec in doc["metrics"]:
        if rec["metric_id"] != "diluted_fcf_per_share":
            continue
        period_end = rec["fiscal_period"]["period_end"]
        dcf = rec.get("value")
        entry = quote(book, doc["symbol"], period_end)
        price = entry.get("value") if entry and entry.get("verified") else None
        out.append({
            "fiscal_period": rec["fiscal_period"]["label"],
            "period_end": period_end,
            "diluted_fcf_per_share": dcf,
            "price": price,
            "price_date": entry.get("price_date") if entry else None,
            "fcf_yield": (dcf / price) if (dcf is not None and price) else None,
        })
    return out


def _latest_metric(doc: dict[str, Any], metric_id: str) -> dict[str, Any] | None:
    rows = [r for r in doc["metrics"] if r["metric_id"] == metric_id]
    return rows[-1] if rows else None


def price_return(a_doc: dict[str, Any], b_doc: dict[str, Any],
                 book: dict[str, Any] | None) -> dict[str, Any] | None:
    """Descriptive A→B price change on a dividend-adjusted close (fact, not proof)."""
    if not book:
        return None
    a = quote(book, a_doc["symbol"], a_doc["trading_date"])
    b = quote(book, b_doc["symbol"], b_doc["trading_date"])
    if not a or not b or not a.get("verified") or not b.get("verified"):
        return None
    a_adj, b_adj = a.get("value_adjclose"), b.get("value_adjclose")
    if not a_adj or not b_adj:
        return None
    return {
        "from": {"label": "A", "date": a["price_date"], "adjusted_close": a_adj},
        "to": {"label": "B", "date": b["price_date"], "adjusted_close": b_adj},
        "change_pct": b_adj / a_adj - 1.0,
        "note": "배당 조정 종가 기준 단순 가격 변화(서술용). 수익률 검증·예측력 주장이 아니다.",
    }
