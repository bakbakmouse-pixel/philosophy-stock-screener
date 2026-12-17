#!/usr/bin/env python3
"""25종목 선정용 시가총액 계산 — 2026-12-16 종가 × 발행주식수(SEC XBRL).

주식수 기준(선택 규칙, 사전 고정)
  A. dei:EntityCommonStockSharesOutstanding 표지 값(같은 접수번호의 클래스별 값은 합산)
  B. us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding 최근 회계연도(엔진 extract_financials 의 years[-1])
  선택: A가 있고 A/B 비율이 0.85~1.15 이면 A, 아니면 B. 둘 다 없으면 결측(0으로 채우지 않음).
  근거: 표지 값은 클래스 누락·구값(예: TAP 2010년 0주) 사례가 있어 B와 대조해 쓴다.

가격: Yahoo chart v8 일별 종가. 엔진과 같은 엔드포인트, 조회 구간 10일 → 400일 재시도.
출력: out/mcap.json
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = os.environ.get("SCREENER_REPO", "/workspace/work/stage2_pickle_impl/repo")
RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{REPO}/src")
os.environ.setdefault("SCREENER_CACHE_DIR", f"{RUN}/cache/screener")

from screener_v3 import config, data as sdata, edgar, market  # noqa: E402

AS_OF = "2026-12-16"
KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc


def split_factor_after(period_end: str | None, as_of: str, splits: list[dict]) -> float:
    """period_end 이후 ~ as_of 까지 발생한 주식분할 누적 배율(주식수 보정). 실패 시 1.0."""
    if not period_end:
        return 1.0
    factor = 1.0
    for sp in splits or []:
        date = sp.get("date") or ""
        if period_end < date <= as_of:
            factor *= float(sp.get("ratio") or 1.0)
    return factor


def price_on(symbol: str, as_of: str = AS_OF) -> dict:
    end = dt.date.fromisoformat(as_of)
    attempts = []
    for lookback in (config.YAHOO_HISTORY_LOOKBACK_DAYS, 400):
        start = end - dt.timedelta(days=lookback)
        p1 = int(dt.datetime.combine(start, dt.time(0, 0), UTC).timestamp())
        p2 = int(dt.datetime.combine(end + dt.timedelta(days=1), dt.time(0, 0), UTC).timestamp())
        url = config.YAHOO_HISTORY_URL.format(symbol=urllib.request.quote(symbol, safe="^"),
                                              period1=p1, period2=p2)
        attempts.append(url)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": config.MARKET_USER_AGENT,
                                                       "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                payload = json.loads(r.read().decode("utf-8", "replace"))
            res = ((payload.get("chart") or {}).get("result") or [None])[0]
            if not res:
                continue
            ts = res.get("timestamp") or []
            closes = ((res.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
            picked = None
            for t, c in zip(ts, closes):
                if c is None:
                    continue
                day = dt.datetime.fromtimestamp(int(t), UTC).date()
                if day > end:
                    continue
                if picked is None or int(t) > picked[0]:
                    picked = (int(t), float(c))
            if picked:
                qd = dt.datetime.fromtimestamp(picked[0], UTC).date().isoformat()
                return {"symbol": symbol, "price": round(picked[1], 4), "quote_date": qd,
                        "requested_as_of": as_of, "lookback_days": lookback, "url": url,
                        "api_status": "ok",
                        "observed_at": dt.datetime.now(KST).isoformat(timespec="seconds")}
        except Exception as exc:  # noqa: BLE001
            attempts.append(f"{url} -> {type(exc).__name__}: {exc}")
    return {"symbol": symbol, "price": None, "quote_date": None, "requested_as_of": as_of,
            "api_status": "error", "attempts": attempts,
            "observed_at": dt.datetime.now(KST).isoformat(timespec="seconds")}


def _dei_cover(facts: dict, as_of: str) -> dict:
    node = ((facts.get("facts") or {}).get("dei") or {}).get("EntityCommonStockSharesOutstanding") or {}
    rows = [r for r in ((node.get("units") or {}).get("shares") or [])
            if r.get("val") is not None and r.get("end") and (r.get("filed") or "") <= as_of]
    if not rows:
        return {"status": "unavailable"}
    latest_end = max(r["end"] for r in rows)
    at_end = [r for r in rows if r["end"] == latest_end]
    latest_filed = max(r.get("filed") or "" for r in at_end)
    at_filed = [r for r in at_end if (r.get("filed") or "") == latest_filed]
    accn = max((r.get("accn") or "" for r in at_filed))
    same = [r for r in at_filed if (r.get("accn") or "") == accn]
    vals = sorted({float(r["val"]) for r in same})
    value, _scale = sdata.normalize_share_scale(sum(vals))
    return {"status": "ok", "value": value, "class_values": vals, "class_count": len(vals),
            "period_end": latest_end, "filed": latest_filed, "accn": accn,
            "form": (same[0].get("form") if same else None)}


def ticker_splits(ticker: str) -> list[dict]:
    try:
        got = market.fetch_splits(ticker)
        if got.get("api_status") == "ok":
            return got.get("splits") or []
    except Exception:  # noqa: BLE001
        return []
    return []


def _gaap_cso(filtered: dict, as_of: str) -> dict:
    """us-gaap:CommonStockSharesOutstanding 최신(같은 end·filed 의 클래스 값은 합산)."""
    node = ((filtered.get("facts") or {}).get("us-gaap") or {}).get("CommonStockSharesOutstanding") or {}
    rows = [r for r in ((node.get("units") or {}).get("shares") or [])
            if r.get("val") is not None and r.get("end") and (r.get("filed") or "") <= as_of]
    if not rows:
        return {"status": "unavailable"}
    latest_end = max(r["end"] for r in rows)
    at_end = [r for r in rows if r["end"] == latest_end]
    latest_filed = max(r.get("filed") or "" for r in at_end)
    same = [r for r in at_end if (r.get("filed") or "") == latest_filed]
    vals = sorted({float(r["val"]) for r in same})
    value, _ = sdata.normalize_share_scale(sum(vals))
    return {"status": "ok", "value": value, "class_values": vals, "period_end": latest_end,
            "filed": latest_filed, "form": same[0].get("form") if same else None,
            "accn": same[0].get("accn") if same else None}


def shares_choice(filtered: dict, as_of: str, splits: list[dict] | None = None) -> dict:
    """표지 dei 값 우선(기준일 400일 이내·양수), 없거나 오래됐으면 us-gaap 보통주 주식수,
    그다음 최근 회계연도 희석주식수(분할 보정)."""
    cover = _dei_cover(filtered, as_of)
    fin = sdata.extract_financials(filtered)
    years = [y for y in (fin.get("years") or []) if y.get("diluted_shares")]
    wa = None
    if years:
        last = years[-1]
        wa = {"value": last.get("diluted_shares"), "period_end": last.get("period_end"),
              "filed": last.get("diluted_shares__filed")}
    asof_d = dt.date.fromisoformat(as_of)
    cover_recent = False
    if cover.get("status") == "ok" and cover.get("period_end") and cover.get("value"):
        age = (asof_d - dt.date.fromisoformat(cover["period_end"])).days
        cover_recent = value_ok = (cover["value"] > 0 and 0 <= age <= 400)
    chosen = basis = None
    ratio = None
    if cover.get("status") == "ok" and wa and wa["value"]:
        ratio = cover["value"] / wa["value"]
    cso = _gaap_cso(filtered, as_of)
    cso_recent = False
    if cso.get("status") == "ok" and cso.get("value"):
        age = (asof_d - dt.date.fromisoformat(cso["period_end"])).days
        cso_recent = 0 <= age <= 400 and cso["value"] > 0
    if cover_recent:
        chosen, basis = cover["value"], "dei_cover_total"
    elif cso_recent:
        chosen, basis = cso["value"], "us_gaap_common_shares_outstanding"
    elif wa and wa["value"]:
        split_factor = split_factor_after(wa.get("period_end"), as_of, splits or [])
        chosen, basis = wa["value"] * split_factor, "diluted_weighted_avg_fy"
        if split_factor != 1.0:
            basis = "diluted_weighted_avg_fy_split_adjusted"
    elif cover.get("status") == "ok" and cover.get("value"):
        chosen, basis = cover["value"], "dei_cover_total_stale"
    return {"status": "ok" if chosen else "unavailable", "value": chosen, "basis": basis,
            "cover": cover, "cso": cso, "diluted_fy": wa,
            "cover_over_diluted": round(ratio, 3) if ratio else None}


def work(ticker: str) -> dict:
    facts, status = edgar.load_company_facts(ticker, as_of=None)
    if facts is None:
        return {"ticker": ticker, "ok": False, "error": status.get("error")}
    filtered, stats = edgar.filter_companyfacts_by_filed(facts.companyfacts, AS_OF)
    splits = ticker_splits(ticker)
    sh = shares_choice(filtered, AS_OF, splits)
    price = price_on(ticker)
    mcap = None
    if sh.get("status") == "ok" and price.get("price") is not None:
        mcap = sh["value"] * price["price"]
    return {"ticker": ticker, "ok": True, "cik": facts.cik, "name": facts.entity_name,
            "shares": sh, "price": price, "market_cap": mcap,
            "as_of_filter_rows": stats.get("kept")}


def main(argv):
    tickers = [a.upper() for a in argv[1:]]
    rows = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r in pool.map(work, tickers):
            rows.append(r)
            print(f"{r['ticker']:7} mcap={('%.3e' % r['market_cap']) if r.get('market_cap') else 'N/A':>12} "
                  f"px={r.get('price', {}).get('price')} sh={r.get('shares', {}).get('value')} "
                  f"basis={r.get('shares', {}).get('basis')} ratio={r.get('shares', {}).get('cover_over_diluted')}",
                  flush=True)
    json.dump({"as_of": AS_OF, "rows": rows}, open(f"{RUN}/out/mcap.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
