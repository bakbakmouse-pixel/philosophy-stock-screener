#!/usr/bin/env python3
"""후보 종목 companyfacts 캐시 적재 (엔진 edgar.load_company_facts 그대로 사용, 코드 수정 없음).

사용: python3 tools/fetch_facts.py TICKER [TICKER ...]
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

REPO = os.environ.get("SCREENER_REPO", "/workspace/work/stage2_pickle_impl/repo")
RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{REPO}/src")
os.environ.setdefault("SCREENER_CACHE_DIR", f"{RUN}/cache/screener")
os.environ.setdefault("EDGAR_IDENTITY", "Junseo Screener v3 hanjo2952@gmail.com")

from screener_v3 import edgar  # noqa: E402


def work(ticker: str):
    t0 = time.time()
    facts, status = edgar.load_company_facts(ticker, as_of=None)
    return {"ticker": ticker, "ok": facts is not None,
            "api_status": status.get("api_status"), "error": status.get("error"),
            "cik": (facts.cik if facts else None),
            "name": (facts.entity_name if facts else None),
            "bytes": os.path.getsize(f"{RUN}/cache/screener/companyfacts/CIK{facts.cik:010d}.json") if facts else 0,
            "secs": round(time.time() - t0, 1)}


def main(argv):
    tickers = [a.upper() for a in argv[1:]]
    rows = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r in pool.map(work, tickers):
            rows.append(r)
            print(json.dumps(r, ensure_ascii=False), flush=True)
    print("ok:", sum(1 for r in rows if r["ok"]), "/", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
