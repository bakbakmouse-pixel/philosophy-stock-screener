#!/usr/bin/env python3
"""3단계 §1.2 — SIC 2000~2099 미국 상장사 전수 추출 → 제외 규칙 → 2026-12-16 시가총액 상위 25 고정.

입력
  out/sic20xx_all.json                     SEC bulk submissions 전수 스캔(SIC 2000~2099)
  cache/company_tickers_exchange.json      SEC 티커·거래소 인덱스(이 작업에서 새로 수집)
  out/v3_3_screen.json(기존 50종목)         저장소 @ d83f3b5
  SEC companyfacts (data.sec.gov)          주식수(dei:EntityCommonStockSharesOutstanding)
  Yahoo chart v8 period1/period2           as_of=2026-12-16 종가

출력
  out/universe_steps.json   단계별 통과 수·제외 사유
  out/universe_candidates.json  후보별 레코드(가격·주식수·시총·제외 사유)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.request

REPO = os.environ.get("SCREENER_REPO", "/workspace/work/stage2_pickle_impl/repo")
RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{REPO}/src")
os.environ.setdefault("SCREENER_CACHE_DIR", f"{RUN}/cache/screener")
os.environ.setdefault("EDGAR_IDENTITY", "Junseo Screener v3 hanjo2952@gmail.com")

from screener_v3 import market  # noqa: E402

AS_OF = "2026-12-16"
US_EXCHANGES = {"NYSE", "Nasdaq", "Cboe", "NYSE American", "NYSEArca", "AMEX"}
KST = dt.timezone(dt.timedelta(hours=9))
UA = "Junseo Screener v3 hanjo2952@gmail.com"


def http_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def load_exchange_index() -> dict[int, dict]:
    path = f"{RUN}/cache/company_tickers_exchange.json"
    if not os.path.exists(path):
        payload = http_json("https://www.sec.gov/files/company_tickers_exchange.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({**payload, "_fetched_at": dt.datetime.now(KST).isoformat(timespec="seconds")},
                      f, ensure_ascii=False)
    payload = json.load(open(path, encoding="utf-8"))
    fields = payload["fields"]
    idx = {name: i for i, name in enumerate(fields)}
    out: dict[int, dict] = {}
    for row in payload["data"]:
        cik = int(row[idx["cik"]])
        rec = out.setdefault(cik, {"tickers": [], "exchanges": [], "names": []})
        rec["tickers"].append(str(row[idx["ticker"]]).upper())
        rec["exchanges"].append(str(row[idx["exchange"]]))
        rec["names"].append(row[idx["name"]])
    return out


def main() -> int:
    t0 = time.time()
    bulk = json.load(open(f"{RUN}/out/sic20xx_all.json", encoding="utf-8"))
    rows = bulk["rows"]
    ex_index = load_exchange_index()
    fifty = set(json.load(open(f"{REPO}/out/v3_3_screen.json", encoding="utf-8"))["universe"])

    steps = {"source": bulk["source"], "source_last_modified_gmt": bulk["source_last_modified_gmt"],
             "sic_rows_total": len(rows), "as_of": AS_OF, "funnel": []}

    # 후보: SIC 2000~2099 + 미국 거래소 상장(티커 보유)
    cands = []
    for r in rows:
        cik = int(r["cik"])
        ix = ex_index.get(cik) or {}
        bulk_ex = [e for e in (r["exchanges"] or []) if e]
        bulk_tk = [t for t in (r["tickers"] or []) if t]
        ix_ex = [e for e in ix.get("exchanges", []) if e]
        ix_tk = [t for t in ix.get("tickers", []) if t]
        us_bulk = any(e in US_EXCHANGES for e in bulk_ex)
        us_ix = any(e in US_EXCHANGES for e in ix_ex)
        rec = {
            "cik": cik, "name": r["name"], "sic": r["sic"], "sic_description": r["sicDescription"],
            "entity_type": r["entityType"], "category": r["category"],
            "fiscal_year_end": r["fiscalYearEnd"],
            "bulk_tickers": bulk_tk, "bulk_exchanges": bulk_ex,
            "index_tickers": ix_tk, "index_exchanges": ix_ex,
            "exchange_agreement": (us_bulk == us_ix) and (set(bulk_ex) == set(ix_ex) if bulk_ex and ix_ex else True),
            "us_listed": us_bulk or us_ix,
            "recent_10k": r["recent_10k"], "recent_20f": r["recent_20f"],
            "recent_10q": r["recent_10q"],
            "exclude_reasons": [],
        }
        tickers = sorted(set(bulk_tk) | set(ix_tk))
        rec["tickers"] = tickers
        cands.append(rec)
    us = [c for c in cands if c["us_listed"]]
    steps["funnel"].append({"step": "1. SIC 2000~2099 & 미국 거래소(NYSE/Nasdaq/Cboe/NYSE American) 상장 티커 보유",
                            "passed": len(us), "note": f"SIC 2000~2099 제출사 전체 {len(rows)}"})

    # 선호주·워런트·유닛 티커 판정
    def is_preferred_or_derivative(tickers, name):
        """우선주(-PR*/-PD)·워런트(-WT/-WS)·유닛(-U) 티커만 제외. 보통주 클래스(-A/-B)는 제외 아님."""
        name_l = (name or "").lower()
        if any(k in name_l for k in ("preferred", "depositary shares", "warrant")):
            return "우선주·워런트(회사명)"
        for t in tickers:
            _, _, suf = t.partition("-")
            if not suf:
                continue
            if suf.startswith("PR") or suf in {"PD", "WT", "WS", "U", "UN", "P"}:
                return f"우선주·워런트(티커 {t})"
        return None

    kept = []
    for c in us:
        reason = is_preferred_or_derivative(c["tickers"], c["name"])
        name_l = (c["name"] or "").lower()
        if not reason and (" etf" in name_l or name_l.startswith("etf") or "exchange traded fund" in name_l):
            reason = "ETF"
        if not reason and ("acquisition corp" in name_l or "acquisition co" in name_l or "blank check" in name_l):
            reason = "SPAC"
        if reason:
            c["exclude_reasons"].append(reason)
        else:
            kept.append(c)
    steps["funnel"].append({"step": "2. 우선주·ETF·SPAC 제외",
                            "passed": len(kept), "removed": len(us) - len(kept)})

    # 20-F(외국 상장 ADR) 제외
    kept2 = []
    for c in kept:
        if c["recent_20f"]:
            c["exclude_reasons"].append(f"20-F 제출(외국 상장 ADR) {len(c['recent_20f'])}건")
        else:
            kept2.append(c)
    steps["funnel"].append({"step": "3. 외국 상장 ADR(20-F 제출) 제외",
                            "passed": len(kept2), "removed": len(kept) - len(kept2)})

    # 최근 3개 회계연도 10-K
    asof = dt.date.fromisoformat(AS_OF)
    kept3 = []
    for c in kept2:
        tenks = sorted((d for d, _ in c["recent_10k"]), reverse=True)
        detail = {"count": len(tenks), "dates": tenks[:5]}
        ok = True
        why = None
        if len(tenks) < 3:
            ok = False
            why = f"최근 10-K {len(tenks)}건(3건 미만)"
        else:
            latest = dt.date.fromisoformat(tenks[0])
            dts = [dt.date.fromisoformat(d) for d in tenks[:3]]
            gaps = [(dts[i] - dts[i + 1]).days for i in range(2)]
            if (asof - latest).days > 548:          # 18개월 — 최신 회계연도 10-K 부재
                ok = False
                why = f"최신 10-K {tenks[0]} (기준일 18개월 초과)"
            elif any(g < 240 or g > 500 for g in gaps):
                ok = False
                why = f"10-K 제출 간격 이상 {gaps}일"
        c["tenk_check"] = {**detail, "ok": ok, "why": why}
        if ok:
            kept3.append(c)
        else:
            c["exclude_reasons"].append(f"최근 3개 회계연도 10-K 없음: {why}")
    steps["funnel"].append({"step": "4. 최근 3개 회계연도 10-K 보유(10-K 3건·최신 10-K 18개월 내·간격 8~16개월)",
                            "passed": len(kept3), "removed": len(kept2) - len(kept3)})

    # 기준일 종가
    kept4 = []
    for c in kept3:
        tks = [t for t in c["tickers"] if "-" not in t] or c["tickers"]
        tks = sorted(tks, key=lambda t: (len(t), t))
        price = None
        used = None
        for t in tks:
            p = market.fetch_price_on(t, AS_OF)
            if p.get("price") is not None:
                price, used = p, t
                break
        c["price_probe"] = used
        c["price"] = None
        if price is None:
            c["exclude_reasons"].append("기준일(2026-12-16) 종가 없음(Yahoo 전 티커 실패)")
            continue
        c["price"] = {"ticker": used, "price": price["price"], "quote_date": price["quote_date"],
                      "requested_as_of": price["requested_as_of"], "source": price["source"],
                      "source_url": price["source_url"], "observed_at": price["observed_at"],
                      "api_status": price["api_status"]}
        kept4.append(c)
    steps["funnel"].append({"step": f"5. {AS_OF} 종가 확보(Yahoo chart v8 period1/period2, 이후 날짜 절단)",
                            "passed": len(kept4), "removed": len(kept3) - len(kept4)})

    steps["elapsed_s"] = round(time.time() - t0, 1)
    json.dump({"steps": steps, "candidates": cands},
              open(f"{RUN}/out/universe_steps.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(steps, ensure_ascii=False, indent=1))
    print("\n통과 후보:")
    for c in sorted(kept4, key=lambda x: x["tickers"][0]):
        print(f"  {c['tickers'][0]:7} sic={c['sic']} price={c['price']['price']:>8} exch={c['index_exchanges'] or c['bulk_exchanges']} {c['name'][:44]}")
    print("통과", len(kept4), "| 제외", len(cands) - len(kept4))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
