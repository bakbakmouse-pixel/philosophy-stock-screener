"""유지 CapEx · 유지 운전자본 공시 근거 해석 — 1986 Owner Earnings 입력 전용.

1986년 서한의 Owner Earnings 는 **(c) 사업이 경쟁 위치와 판매량을 유지하는 데 필요한
평균 연간 설비투자 + 그 유지에 필요한 추가 운전자본**을 뺀 값이다. 이 (c)는 XBRL 표준
태그가 없어서, `OCF − CapEx`(A) 나 `OCF − D&A`(B) 로 대체하면 1986 OE 가 아니다.

그래서 이 모듈은 **근거가 확인된 값만** 연차 레코드에 붙인다.

1. Company Facts 의 custom 개념: 이름이 `config.MAINTENANCE_CONCEPT_PATTERNS` 와 맞고
   해당 회계연도 말과 기간이 맞는 사실이 있으면, 계보(taxonomy·concept·accession·form·
   filed·기간)와 함께 쓴다.
2. 사람이 원문에서 확인한 근거 파일(`config.MAINTENANCE_EVIDENCE_PATH`): 10-K MD&A·주석·
   PP&E 변동표에서 '유지'와 '성장'을 구분해 읽은 값. 각 값은 `value`(금액)와 `source`
   (원문 위치·문구), `period_end`, `form`, `accn`, `filed` 를 요구한다.

두 경로 모두 없으면 그 해의 OE 는 **N/A** 다. 0 이나 추정치로 채우지 않는다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any, Iterable

from . import config

SOURCE_COMPANY_FACTS = "SEC EDGAR XBRL companyfacts"
SOURCE_EVIDENCE_FILE = "공시 원문에서 확인한 유지투자 근거(사람 검토)"


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):
        return None
    return out


def _days(start: str, end: str) -> int | None:
    try:
        return (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days
    except (TypeError, ValueError):
        return None


def concept_matches(concept: str, component: str) -> bool:
    """개념 이름이 해당 구성요소의 유지투자 패턴과 맞는가(소문자·영숫자만 비교)."""
    flat = "".join(ch for ch in str(concept).lower() if ch.isalnum())
    patterns = config.MAINTENANCE_CONCEPT_PATTERNS.get(component, ())
    return any(pattern in flat for pattern in patterns)


def concept_index(payload: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Company Facts 전체 namespace 에서 유지투자 개념 노드만 모아 둔다(한 번만 스캔).

    ``{component: {"taxonomy:concept": node}}`` — 연도마다 전체 개념을 다시 훑지 않게 한다.
    """
    facts = (payload or {}).get("facts") or {}
    index: dict[str, dict[str, Any]] = {name: {} for name in config.MAINTENANCE_COMPONENTS}
    for taxonomy, concepts in facts.items():
        if not isinstance(concepts, dict):
            continue
        for concept, node in concepts.items():
            for component in config.MAINTENANCE_COMPONENTS:
                if concept_matches(concept, component):
                    index[component][f"{taxonomy}:{concept}"] = node
    return index


def _candidates_from_index(nodes: dict[str, Any] | None, period_end: str
                           ) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for full_name, node in (nodes or {}).items():
        taxonomy, _, concept = full_name.partition(":")
        for unit, rows in ((node or {}).get("units") or {}).items():
            for row in rows or []:
                end = row.get("end")
                if end != period_end or row.get("val") is None:
                    continue
                start = row.get("start")
                duration = _days(start, end) if start else None
                if start and duration is not None and not (
                        config.ANNUAL_DAYS_MIN <= duration <= config.ANNUAL_DAYS_MAX):
                    # 연차가 아닌 분기 값은 연차 OE 입력으로 쓰지 않는다.
                    continue
                out.append({
                    "value": _num(row.get("val")),
                    "taxonomy": taxonomy,
                    "concept": full_name,
                    "unit": unit,
                    "period_start": start,
                    "period_end": end,
                    "form": row.get("form"),
                    "accn": row.get("accn"),
                    "filed": row.get("filed"),
                    "duration_days": duration,
                    "source": SOURCE_COMPANY_FACTS,
                })
    return out


def concept_candidates(payload: dict[str, Any] | None, period_end: str,
                       component: str) -> list[dict[str, Any]]:
    """Company Facts 전체 namespace 에서 회계연도 말과 맞는 유지투자 개념 사실을 찾는다.

    반환 각 항목: value · taxonomy · concept · unit · period_start · period_end · form ·
    accn · filed · duration_days. 값을 고르지 않고 후보를 그대로 돌려준다(선택은 호출부).
    """
    return _candidates_from_index((concept_index(payload) or {}).get(component), period_end)


def load_evidence_file(path: str | Path | None = None, cik: Any = None,
                       ticker: str | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """근거 파일에서 이 회사의 레코드를 읽는다. 파일이 없으면 빈 목록(오류 아님)."""
    resolved = Path(path or os.environ.get(config.MAINTENANCE_EVIDENCE_ENV)
                    or config.MAINTENANCE_EVIDENCE_PATH)
    info: dict[str, Any] = {"path": str(resolved), "exists": resolved.exists(), "records": 0,
                            "error": None}
    if not resolved.exists():
        return [], info
    try:
        payload = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:  # noqa: BLE001 - 근거 없음으로 처리
        info["error"] = f"{type(exc).__name__}: {exc}"
        return [], info
    rows: Iterable[Any]
    if isinstance(payload, dict):
        keys: list[str] = []
        if ticker:
            keys.append(str(ticker).upper())
        if cik is not None:
            raw = str(cik)
            keys.extend([raw, f"{int(cik):010d}"] if raw.isdigit() else [raw])
        rows = []
        for key in keys:
            if key in payload:
                rows = payload[key]
                break
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    records = [row for row in rows if isinstance(row, dict)]
    info["records"] = len(records)
    return records, info


def _component(record: dict[str, Any], name: str, period_end: str) -> tuple[float | None, dict[str, Any]]:
    """근거 레코드의 한 구성요소를 검증해 (값, 계보) 로 돌린다. 근거가 불충분하면 (None, 사유)."""
    raw = record.get(name)
    if raw is None:
        return None, {"status": "missing", "reason": "not_reported"}
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        # 숫자만 있으면 출처·기간이 없으므로 근거로 인정하지 않는다.
        return None, {"status": "rejected", "reason": "source_missing"}
    if not isinstance(raw, dict):
        return None, {"status": "rejected", "reason": "invalid_record"}
    value = _num(raw.get("value"))
    source = (raw.get("source") or "").strip()
    if value is None:
        return None, {"status": "rejected", "reason": "value_missing"}
    if not source:
        return None, {"status": "rejected", "reason": "source_missing"}
    return value, {
        "status": "ok",
        "value": value,
        "source": source,
        "form": raw.get("form"),
        "accn": raw.get("accn"),
        "filed": raw.get("filed"),
        "period_end": raw.get("period_end") or period_end,
        "unit": raw.get("unit") or "USD",
        "note": raw.get("note"),
    }


def resolve_year(record: dict[str, Any] | None, *, period_end: str,
                 concept_rows: list[dict[str, Any]] | None = None,
                 filed_cutoff: str | None = None) -> dict[str, Any]:
    """한 회계연도의 유지투자 구성요소와 계보를 만든다.

    우선순위: 근거 파일(사람이 원문 확인) → Company Facts custom 개념.
    각 구성요소는 값과 출처가 모두 있어야 채택한다. 없으면 ``status: "missing"``.
    """
    record = record or {}
    out: dict[str, Any] = {"period_end": period_end, "components": {}, "status": "missing",
                           "rejected": []}
    for name in config.MAINTENANCE_COMPONENTS:
        value, detail = _component(record, name, period_end)
        rows = (concept_rows or {}).get(name) if isinstance(concept_rows, dict) else None
        if value is None and rows:
            for candidate in rows:
                filed = candidate.get("filed")
                if filed_cutoff and filed and str(filed)[:10] > filed_cutoff:
                    continue
                if candidate.get("value") is None:
                    continue
                value, detail = candidate["value"], {**candidate, "status": "ok"}
                break
        if value is None:
            out["rejected"].append({"component": name, **detail})
            out["components"][name] = None
            continue
        out["components"][name] = {"value": value, **{k: v for k, v in detail.items() if k != "value"}}
    complete = all(out["components"].get(name) for name in config.MAINTENANCE_COMPONENTS)
    out["status"] = "complete" if complete else "partial" if any(out["components"].values()) else "missing"
    return out


def attach_evidence(years: list[dict[str, Any]], *, payload: dict[str, Any] | None = None,
                    cik: Any = None, as_of: str | None = None,
                    evidence_path: str | Path | None = None,
                    records: list[dict[str, Any]] | None = None,
                    ticker: str | None = None) -> dict[str, Any]:
    """연차 레코드에 유지 CapEx·유지 운전자본과 계보를 붙이고 요약을 돌려준다.

    ``filed <= as_of`` 인 근거만 쓴다(미래 공시 차단). 같은 ``period_end`` 의 레코드만 쓴다.
    """
    if records is None:
        records, file_info = load_evidence_file(evidence_path, cik=cik, ticker=ticker)
    else:
        file_info = {"path": None, "exists": bool(records), "records": len(records), "error": None}
    by_period: dict[str, dict[str, Any]] = {}
    for record in records:
        period = str(record.get("period_end") or "")[:10]
        filed = str(record.get("filed") or "")[:10]
        if as_of and filed and filed > as_of:
            continue
        if period:
            by_period[period] = record

    summary: dict[str, Any] = {
        "status": "missing",
        "source": SOURCE_EVIDENCE_FILE if records else None,
        "evidence_file": file_info,
        "records_used": 0,
        "years": {},
        "missing": [],
        "note": ("유지 CapEx·유지 운전자본은 공시 근거가 있을 때만 OE 에 넣는다. "
                 "없으면 0·추정치로 채우지 않고 OE=N/A."),
    }
    index = concept_index(payload)
    for year in years or []:
        period = str(year.get("period_end") or "")[:10]
        concept_rows = {name: _candidates_from_index(index.get(name), period)
                        for name in config.MAINTENANCE_COMPONENTS}
        resolved = resolve_year(by_period.get(period), period_end=period,
                                concept_rows=concept_rows, filed_cutoff=as_of)
        year["maintenance_evidence"] = {
            "status": resolved["status"],
            "period_end": period,
            "components": resolved["components"],
            "rejected": resolved["rejected"],
            "concept_candidates": sum(len(rows) for rows in concept_rows.values()),
        }
        if resolved["status"] == "complete":
            year["maintenance_capex"] = resolved["components"]["maintenance_capex"]["value"]
            year["maintenance_working_capital"] = resolved["components"]["maintenance_working_capital"]["value"]
            summary["records_used"] += 1
        else:
            year.pop("maintenance_capex", None)
            year.pop("maintenance_working_capital", None)
            summary["missing"].append({
                "period_end": period,
                "status": resolved["status"],
                "missing_components": [name for name, item in resolved["components"].items() if not item],
            })
        summary["years"][period] = resolved["status"]

    recent = (years or [])[-config.OE_BASE_YEARS:]
    if recent and all(summary["years"].get(str(y.get("period_end"))[:10]) == "complete" for y in recent):
        summary["status"] = "complete"
    elif any(value == "complete" for value in summary["years"].values()):
        summary["status"] = "partial"
    return summary
