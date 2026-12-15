"""v3.2 실동작 검증 — 실제 SEC 공시 원문 인용(`/api/sources`)과 조건 발화 워치(`/api/watch/check`).

실행
----
    export PYTHONPATH=src
    export EDGAR_IDENTITY="<이름> <실제 이메일>"
    python scripts/run_v3_2_smoke.py

하는 일 (실제 SEC EDGAR submissions + 10-K/10-Q 원문 HTML, Yahoo 공개 시세)
1. GET /api/sources/HD               — 최신 10-K/10-Q 원문 발췌
2. GET /api/sources/LOW
3. GET /api/sources/HD?as_of=2024-04-30 — 그 시점 이전 제출 공시만(미래 공시 차단)
4. GET /api/analyze/HD · LOW         — 응답의 경량 sources_summary
5. GET /api/watch/check              — Journal 저장 종목(현재 판정 기준선)
6. GET /api/watch/check?tickers=HD,LOW&force_drift=true
7. 워치 CLI `scripts/check_watch_triggers.py --json out/v3_2_watch_cli.json`
8. Journal 의 as_of 고정 항목(2024-04-30)을 기준선으로 한 워치 — NEW_FILING 발화 확인

결과: out/v3_2_sources_{HD,LOW}.json · out/v3_2_analyze_{HD,LOW}.json ·
      out/v3_2_watch_*.json · out/v3_2_smoke.json (요약)
실패한 단계는 status_code/error 로 남기고 계속한다.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from api_v3.app import app  # noqa: E402
from screener_v3 import journal, watch  # noqa: E402

OUT = ROOT / "out"
client = TestClient(app)
summary: dict = {"started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                 "steps": {}}


def dump(name: str, payload: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


def _citation_digest(citation: dict) -> dict:
    return {
        "citation_id": citation.get("citation_id"),
        "form": citation.get("form"),
        "accession": citation.get("accession"),
        "filing_date": citation.get("filing_date"),
        "report_date": citation.get("report_date"),
        "section": citation.get("section"),
        "section_heading": citation.get("section_heading"),
        "status": citation.get("status"),
        "excerpt_chars": citation.get("excerpt_chars"),
        "char_offset": citation.get("char_offset"),
        "boundary": citation.get("boundary"),
        "sec_url": citation.get("sec_url"),
        "offset_matches": (citation.get("verification") or {}).get("offset_matches"),
        "excerpt": citation.get("excerpt"),
        "reason": citation.get("reason"),
    }


def sources_step(label: str, ticker: str, as_of: str | None) -> dict:
    params = {"refresh": "true"}
    if as_of:
        params["as_of"] = as_of
    response = client.get(f"/api/sources/{ticker}", params=params)
    body = response.json()
    dump(f"v3_2_sources_{label}.json", body)
    if response.status_code != 200:
        summary["steps"][f"sources_{label}"] = {"status_code": response.status_code,
                                                "error": body.get("error")}
        return {"status_code": response.status_code, "body": body}
    citations = body.get("citations") or []
    summary["steps"][f"sources_{label}"] = {
        "status_code": response.status_code,
        "api_status": body.get("api_status"),
        "as_of": body.get("as_of"),
        "latest_10k": (body.get("filings") or {}).get("latest_10k"),
        "latest_10q": (body.get("filings") or {}).get("latest_10q"),
        "summary": body.get("summary"),
        "errors": body.get("errors"),
        "citations": [_citation_digest(c) for c in citations],
    }
    return {"status_code": response.status_code, "body": body}


def analyze_step(ticker: str) -> dict:
    response = client.get(f"/api/analyze/{ticker}")
    body = response.json()
    dump(f"v3_2_analyze_{ticker}.json", body)
    if response.status_code != 200:
        summary["steps"][f"analyze_{ticker}"] = {"status_code": response.status_code,
                                                 "error": body.get("error")}
        return {"status_code": response.status_code, "body": body}
    summary["steps"][f"analyze_{ticker}"] = {
        "status_code": response.status_code,
        "verdict": (body.get("verdict") or {}).get("label"),
        "sources_summary": body.get("sources_summary"),
    }
    return {"status_code": response.status_code, "body": body}


def watch_step(label: str, *, params: dict | None = None) -> dict:
    response = client.get("/api/watch/check", params=params or {})
    body = response.json()
    dump(f"v3_2_watch_{label}.json", body)
    if response.status_code != 200:
        summary["steps"][f"watch_{label}"] = {"status_code": response.status_code,
                                              "error": body.get("error")}
        return {"status_code": response.status_code, "body": body}
    summary["steps"][f"watch_{label}"] = {
        "status_code": response.status_code,
        "price_threshold": body.get("price_threshold"),
        "drift_check_mode": body.get("drift_check_mode"),
        "summary": body.get("summary"),
        "triggered_tickers": body.get("triggered_tickers"),
        "reanalyze": body.get("reanalyze"),
        "items": [{"ticker": item.get("ticker"),
                   "baseline_source": item.get("baseline_source"),
                   "triggered": item.get("triggered"),
                   "trigger_codes": item.get("trigger_codes"),
                   "recommended_action": item.get("recommended_action"),
                   "reasons": item.get("reasons"),
                   "baseline": item.get("baseline"),
                   "current": item.get("current")} for item in body.get("items") or []],
    }
    return {"status_code": response.status_code, "body": body}


def cli_step() -> dict:
    command = [sys.executable, str(ROOT / "scripts" / "check_watch_triggers.py"),
               "--json", "out/v3_2_watch_cli.json", "--always-zero"]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=600,
                               env={**dict(__import__("os").environ), "PYTHONPATH": str(ROOT / "src")})
    summary["steps"]["watch_cli"] = {
        "command": " ".join(str(c) for c in command[1:]),
        "returncode": completed.returncode,
        "stdout_tail": completed.stdout.strip().splitlines()[-4:],
        "stderr_tail": completed.stderr.strip().splitlines()[-3:],
        "json_written": (ROOT / "out" / "v3_2_watch_cli.json").exists(),
    }
    return summary["steps"]["watch_cli"]


def as_of_baseline_watch() -> dict:
    """Journal 의 as_of 고정 항목을 기준선으로 한 워치 — 그 뒤 새 공시가 잡혀야 한다."""
    entries = [e for e in journal.entries()
               if (e.get("financial_basis") or {}).get("filed_cutoff")]
    if not entries:
        summary["steps"]["watch_as_of_baseline"] = {"status": "skipped",
                                                   "reason": "as_of 고정 Journal 항목 없음"}
        return summary["steps"]["watch_as_of_baseline"]
    targets = [{"ticker": e["ticker"], "entry": e, "baseline_source": "journal"}
               for e in entries]
    result = watch.check_watch(targets=targets, price_threshold=0.05)
    dump("v3_2_watch_as_of_baseline.json", result)
    summary["steps"]["watch_as_of_baseline"] = {
        "baselines": [{"entry_id": t["entry"]["entry_id"],
                       "ticker": t["ticker"],
                       "booked_filed_cutoff": (t["entry"].get("financial_basis") or {}).get("filed_cutoff"),
                       "stored_latest_filed": (t["entry"].get("financial_basis") or {}).get("latest_filed")}
                      for t in targets],
        "summary": result.get("summary"),
        "triggered_tickers": result.get("triggered_tickers"),
        "items": [{"ticker": i["ticker"], "trigger_codes": i["trigger_codes"],
                   "recommended_action": i["recommended_action"], "reasons": i["reasons"],
                   "new_filing": i["checks"][watch.TRIGGER_NEW_FILING],
                   "price": i["checks"][watch.TRIGGER_PRICE_MOVE]} for i in result["items"]],
    }
    return summary["steps"]["watch_as_of_baseline"]


def main() -> int:
    sources_step("HD", "HD", None)
    sources_step("LOW", "LOW", None)
    sources_step("HD_as_of_2024-04-30", "HD", "2024-04-30")
    analyze_step("HD")
    analyze_step("LOW")
    watch_step("journal")
    watch_step("tickers_force_drift", params={"tickers": "HD,LOW", "force_drift": "true"})
    cli_step()
    as_of_baseline_watch()

    summary["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    dump("v3_2_smoke.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
