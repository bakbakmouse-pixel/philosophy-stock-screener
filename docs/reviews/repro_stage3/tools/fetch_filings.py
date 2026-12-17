#!/usr/bin/env python3
"""블라인드 공시 평가용 원문 내려받기 — 최신 10-K·최근 10-Q (filed <= 2026-12-16).

출력: cache/filings/{ticker}/{form}_{accession}.txt  + out/filings_index.json
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request

REPO = os.environ.get("SCREENER_REPO", "/workspace/work/stage2_pickle_impl/repo")
RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UA = "<YOUR_NAME> <YOUR_EMAIL>"
AS_OF = "2026-12-16"
KST = dt.timezone(dt.timedelta(hours=9))


def http(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                              "Accept": "text/html,application/json,*/*"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def to_text(raw: str) -> str:
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|tr|td|th|li|h[1-6])>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = s.replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def main() -> int:
    frozen = json.load(open(f"{RUN}/out/frozen_25.json", encoding="utf-8"))
    targets = ["COKE", "MNST", "HSY", "PPC", "DAR"]
    cik = {r["ticker"]: r["cik"] for r in frozen["top25"]}
    index = {"as_of": AS_OF, "observed_at": dt.datetime.now(KST).isoformat(timespec="seconds"),
             "filings": []}
    for t in targets:
        c = cik[t]
        subs = json.loads(http(f"https://data.sec.gov/submissions/CIK{c:010d}.json"))
        rec = subs["filings"]["recent"]
        got = {}
        for form in ("10-K", "10-Q"):
            for i, f in enumerate(rec["form"]):
                if f == form and rec["filingDate"][i] <= AS_OF:
                    got[form] = {"accession": rec["accessionNumber"][i],
                                 "filed": rec["filingDate"][i],
                                 "period": rec["reportDate"][i],
                                 "document": rec["primaryDocument"][i]}
                    break
        for form, meta in got.items():
            accn = meta["accession"].replace("-", "")
            url = f"https://www.sec.gov/Archives/edgar/data/{c}/{accn}/{meta['document']}"
            raw = http(url).decode("utf-8", "replace")
            text = to_text(raw)
            os.makedirs(f"{RUN}/cache/filings/{t}", exist_ok=True)
            path = f"{RUN}/cache/filings/{t}/{form}_{meta['accession']}.txt"
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            meta.update({"ticker": t, "cik": c, "url": url, "text_path": path,
                         "chars": len(text)})
            index["filings"].append(meta)
            print(f"{t} {form} {meta['filed']} period={meta['period']} accn={meta['accession']} "
                  f"{len(text):,}자")
    json.dump(index, open(f"{RUN}/out/filings_index.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
