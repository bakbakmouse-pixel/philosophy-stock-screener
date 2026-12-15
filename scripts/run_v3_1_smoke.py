"""v3.1 실동작 검증 — TestClient 로 evidence · /api/journal · ?as_of= 를 실제 데이터로 호출한다.

실행
----
    export PYTHONPATH=src
    python scripts/run_v3_1_smoke.py

하는 일 (실제 SEC companyfacts 캐시 + Yahoo/재무부 공개 시세·금리)
1. GET /api/analyze/HD?as_of=2024-04-30   — 그 시점 공시만으로 재현(미래 공시 누수 확인)
2. GET /api/analyze/LOW?as_of=2024-04-30
3. GET /api/analyze/HD                    — 현재 시점 + evidence
4. POST /api/journal                      — 판정 스냅샷·반증 조건 고정 저장
5. GET  /api/journal                      — 저장 목록 + drift_check
6. GET  /api/journal/{entry_id}
결과 JSON 은 out/v3_1_*.json 에 남긴다. 실패한 단계는 status 에 그대로 적고 계속한다.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from api_v3.app import app  # noqa: E402

OUT = ROOT / "out"
client = TestClient(app)
summary: dict = {"started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                 "steps": {}}


def dump(name: str, payload: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


def step(ticker: str, as_of: str) -> dict:
    label = f"analyze_{ticker}_as_of_{as_of}" if as_of else f"analyze_{ticker}_current"
    params = {"refresh": "true"}
    if as_of:
        params["as_of"] = as_of
    response = client.get(f"/api/analyze/{ticker}", params=params)
    body = response.json()
    dump(f"v3_1_{label}.json", body)
    if response.status_code != 200:
        summary["steps"][label] = {"status_code": response.status_code, "error": body.get("error")}
        return {"status_code": response.status_code, "body": body}
    years = body["financials"]["years"]
    max_filed = max([y.get("revenue__filed") or "" for y in years] or [""])
    entry = {
        "status_code": response.status_code,
        "verdict": body["verdict"]["label"],
        "total_score": body["verdict"]["total_score"],
        "meta_as_of": body["meta"]["as_of"],
        "balance_sheet_as_of": body["meta"]["balance_sheet_as_of"],
        "ttm_basis_type": body["financials"]["ttm"]["basis_type"],
        "annual_years": len(years),
        "max_filed_in_series": max_filed,
        "filed_cutoff": body["meta"].get("filed_cutoff"),
        "price": body["valuation"]["price"],
        "price_basis": (body["meta"].get("as_of_mode") or {}).get("price_basis", "latest_quote"),
        "evidence_summary": body["evidence"]["summary"],
    }
    summary["steps"][label] = entry
    return {"status_code": response.status_code, "body": body}


def main() -> int:
    step("HD", "2024-04-30")
    step("LOW", "2024-04-30")
    current = step("HD", "")

    post = client.post("/api/journal", json={
        "ticker": "HD",
        "note": "v3.1 실동작 검증 실행 (2026-12-15)",
        "custom_disproof": "주택 시장 거래량이 두 분기 연속 감소",
    })
    created = post.json()
    dump("v3_1_journal_post.json", created)
    summary["steps"]["journal_post"] = {
        "status_code": post.status_code,
        "entry_id": created.get("entry_id"),
        "drift_status": (created.get("drift_check") or {}).get("status"),
        "conditions": len(created.get("disproof_conditions") or []),
        "triggered_at_booking": [c["id"] for c in (created.get("disproof_conditions") or [])
                                 if c.get("state") == "triggered"],
    }

    listing = client.get("/api/journal")
    dump("v3_1_journal_list.json", listing.json())
    summary["steps"]["journal_get"] = {
        "status_code": listing.status_code,
        "count": listing.json().get("count"),
        "drift_summary": listing.json().get("drift_summary"),
        "journal_path": listing.json().get("journal_path"),
    }

    if created.get("entry_id"):
        one = client.get(f"/api/journal/{created['entry_id']}")
        dump("v3_1_journal_entry.json", one.json())
        summary["steps"]["journal_entry"] = {
            "status_code": one.status_code,
            "entry_id": one.json().get("entry_id"),
            "drift_status": (one.json().get("drift_check") or {}).get("status"),
            "drift_new_filings": (one.json().get("drift_check") or {}).get("new_filings"),
            "drift_deltas": (one.json().get("drift_check") or {}).get("deltas"),
        }

    # 과거 시점(as_of)으로 고정한 판정 → 최신 분석과 대조하면 새 공시가 잡혀야 한다(drift=warning)
    past = client.post("/api/journal", json={
        "ticker": "HD", "as_of": "2024-04-30",
        "note": "v3.1 as_of 재현 검증 (2024-04-30 시점)",
    })
    past_entry = past.json()
    dump("v3_1_journal_post_as_of.json", past_entry)
    drift = (past_entry.get("drift_check") or {})
    summary["steps"]["journal_post_as_of"] = {
        "status_code": past.status_code,
        "entry_id": past_entry.get("entry_id"),
        "booked_as_of": (past_entry.get("financial_basis") or {}).get("filed_cutoff"),
        "drift_status": drift.get("status"),
        "drift_new_filings": drift.get("new_filings"),
        "drift_deltas": drift.get("deltas"),
        "drift_notes": drift.get("notes"),
    }

    summary["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    dump("v3_1_smoke_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
