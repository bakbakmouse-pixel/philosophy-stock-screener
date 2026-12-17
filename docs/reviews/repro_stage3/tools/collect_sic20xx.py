#!/usr/bin/env python3
"""SIC 2000~2099(식품 및 관련 제품) 미국 상장사 전수 추출 — SEC EDGAR bulk submissions 스캔.

입력: cache/part_0..3.bin = https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip
      (content-length 1,586,190,968 / last-modified 2026-12-17 06:10:35 GMT, 2026-12-17 22:45 KST 수집)
출력: out/sic20xx_all.json  — SIC 2000~2099 전 제출사(티커 유무 무관) 레코드
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.environ.get("STAGE3_RUN", os.path.dirname(HERE))
sys.path.insert(0, HERE)
from multifile import open_multi  # noqa: E402

OUT = os.path.join(RUN, "out")
KST = dt.timezone(dt.timedelta(hours=9))


def main() -> int:
    t0 = time.time()
    z = zipfile.ZipFile(open_multi(os.path.join(RUN, "cache")))
    names = z.namelist()
    pat = re.compile(rb'"sic":"(\d{4})"')
    hits = []
    for i, n in enumerate(names):
        raw = z.read(n)
        m = pat.search(raw)
        if not m:
            continue
        sic = m.group(1).decode()
        if not ("2000" <= sic <= "2099"):
            continue
        d = json.loads(raw)
        rec = d["filings"]["recent"]
        forms = rec.get("form") or []
        dates = rec.get("filingDate") or []
        accs = rec.get("accessionNumber") or []
        docs = rec.get("primaryDocument") or []
        tenks = [(dates[j], accs[j]) for j, f in enumerate(forms) if f == "10-K"]
        tenqs = [(dates[j], accs[j]) for j, f in enumerate(forms) if f == "10-Q"]
        twentyf = [(dates[j], accs[j]) for j, f in enumerate(forms) if f == "20-F"]
        hits.append({
            "cik": d.get("cik"),
            "name": d.get("name"),
            "sic": sic,
            "sicDescription": d.get("sicDescription"),
            "tickers": d.get("tickers") or [],
            "exchanges": d.get("exchanges") or [],
            "entityType": d.get("entityType"),
            "category": d.get("category"),
            "fiscalYearEnd": d.get("fiscalYearEnd"),
            "stateOfIncorporation": d.get("stateOfIncorporation"),
            "phone": d.get("phone"),
            "flags": d.get("flags"),
            "recent_filing_count": len(forms),
            "recent_first_date": dates[0] if dates else None,
            "recent_last_date": dates[-1] if dates else None,
            "recent_10k": tenks[:12],
            "recent_10q": tenqs[:8],
            "recent_20f": twentyf[:8],
            "filings_files": d["filings"].get("files") or [],
            "primary_doc_recent": docs[:1],
        })
        if (i + 1) % 200000 == 0:
            print(f"  scanned {i+1}/{len(names)} hits={len(hits)} {time.time()-t0:.0f}s", flush=True)
    out = {
        "generated_at": dt.datetime.now(KST).isoformat(timespec="seconds"),
        "source": "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip",
        "source_content_length": 1586190968,
        "source_last_modified_gmt": "2026-12-17T06:10:35Z",
        "entries_scanned": len(names),
        "sic_range": "2000-2099",
        "hit_count": len(hits),
        "rows": hits,
    }
    with open(f"{OUT}/sic20xx_all.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"done {time.time()-t0:.0f}s entries={len(names)} hits={len(hits)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
