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
   (원문 위치·문구), `period_end`, `form`, `accn`, `filed`, `unit` 을 요구한다.

값을 받아들이기 전에 **두 경로 모두** 같은 4가지 검사를 통과해야 한다(2단계 Dot 검수 지적 1).

==================  ==============================================================
검사                규칙
==================  ==============================================================
제출일 `filed`      `as_of` 이후 제출(`filed > as_of`), 누락, 형식 오류는 거부.
회계연도            대상 연도(`period_end`)와 다른 회계연도 값은 거부. 근거에 적힌
                    `fiscal_year`/`fy` 가 그 기간의 회계연도와 어긋나면 거부.
단위 `unit`         `USD` 가 아닌 값(EUR·KRW·shares·USD/shares 등), 누락은 거부.
필수 출처           `source`(또는 concept)·`accn`·`form`·`filed` 중 하나라도 없으면 거부.
==================  ==============================================================

두 경로 모두 없거나 남은 근거가 위 검사를 통과하지 못하면 그 해의 OE 는 **N/A** 다.
0 이나 추정치로 채우지 않는다. 거부 사유는 응답의 `rejected`·`candidate_rejections`·
`rejection_counts` 에 코드로 남긴다.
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

#: 값을 계산에 넣기 전에 반드시 있어야 하는 출처 식별 정보(구성요소 → 레코드 순으로 상속).
REQUIRED_PROVENANCE: tuple[str, ...] = ("source", "accn", "form", "filed")

#: 거부 사유 코드 → 표시 문구. 코드는 응답·테스트의 계약이다(바꾸면 버전을 올린다).
REJECTION_LABELS: dict[str, str] = {
    "not_reported": "공시되지 않음",
    "invalid_record": "근거 레코드 형식 오류",
    "value_missing": "값 없음",
    "source_missing": "출처(source·원문 위치) 없음",
    "accn_missing": "접수번호(accn) 없음",
    "form_missing": "공시서식(form) 없음",
    "filed_missing": "제출일(filed) 없음",
    "filed_invalid": "제출일(filed) 형식 오류",
    "filed_after_as_of": "기준일(as_of) 이후 제출 — 미래 공시",
    "fiscal_year_invalid": "회계연도(fiscal_year) 형식 오류",
    "fiscal_year_mismatch": "대상 회계연도와 다른 회계연도",
    "unit_missing": "단위(unit) 없음",
    "unit_not_usd": "단위가 USD 아님",
    "period_mismatch": "대상 회계연도 말과 다른 기간",
    "period_invalid": "기간(period_end) 형식 오류",
    "period_not_annual": "연차(약 1년) 기간이 아님",
    # 회사 일치 검증(2단계 Dot 검수 지적 3) — 근거가 '어느 회사'의 공시인지 확인되지 않으면 쓰지 않는다.
    "company_key_missing": "회사 식별 키(티커·CIK) 없이 모든 종목에 일괄 적용되는 근거 — 거부",
    "company_unverified": "기준 회사의 CIK·티커가 없어 근거의 회사를 대조할 수 없음",
    "cik_mismatch": "근거의 CIK가 분석 회사와 다름",
    "ticker_mismatch": "근거의 티커가 분석 회사와 다름",
    "cik_invalid": "CIK 형식 오류",
    "ticker_invalid": "티커 형식 오류",
}

#: 회사 식별 키가 없는 최상위 목록 형태의 이름(전면 거부 대상).
UNSCOPED_RECORD_KEYS: tuple[str, ...] = ("records", "record", "data", "years", "items", "rows")


def _label(reason: str) -> str:
    return REJECTION_LABELS.get(reason, reason)


def normalize_cik(value: Any) -> str | None:
    """CIK 를 10자리 0패딩 문자열로 정규화한다(`354950` == `0000354950` == `CIK0000354950`).

    숫자로 읽을 수 없으면 None(그 자체가 거부 사유다).
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float):
        if not value.is_integer():
            return None
        value = int(value)
    text = str(value).strip().upper()
    if text.startswith("CIK"):
        text = text[3:].strip()
    if not text.isdigit():
        return None
    return text.zfill(10)


def normalize_ticker(value: Any) -> str | None:
    """티커를 대문자·공백제거 문자열로 정규화한다. 비어 있으면 None."""
    text = _text(value).upper()
    return text or None


def company_identity_reasons(record: dict[str, Any], *, cik: Any = None,
                             ticker: str | None = None) -> list[str]:
    """레코드가 스스로 밝힌 회사(CIK·티커)가 분석 회사와 어긋나면 거부 사유를 돌려준다.

    - 레코드에 `cik`/`ticker`(또는 계보의 `company_cik`/`company_ticker`)가 있으면
      분석 회사의 CIK·티커와 **모두** 일치해야 한다(10자리 0패딩·대문자 정규화 비교).
    - 레코드가 회사를 밝혔는데 분석 회사의 식별자가 없어 대조할 수 없으면 `company_unverified`.
    - 아무것도 밝히지 않은 레코드는 이 검사에서 통과한다(파일 단계의 키 매칭이 회사 확인이다).
    """
    reasons: list[str] = []
    declared_cik = record.get("cik")
    if declared_cik in (None, ""):
        declared_cik = record.get("company_cik")
    if declared_cik not in (None, ""):
        found = normalize_cik(declared_cik)
        target = normalize_cik(cik)
        if found is None:
            reasons.append("cik_invalid")
        elif target is None:
            reasons.append("company_unverified")
        elif found != target:
            reasons.append("cik_mismatch")

    declared_ticker = record.get("ticker")
    if declared_ticker in (None, ""):
        declared_ticker = record.get("company_ticker")
    if declared_ticker not in (None, ""):
        found = normalize_ticker(declared_ticker)
        target = normalize_ticker(ticker)
        if found is None:
            reasons.append("ticker_invalid")
        elif target is None:
            reasons.append("company_unverified")
        elif found != target:
            reasons.append("ticker_mismatch")
    return reasons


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


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _iso_date(value: Any) -> str | None:
    """`YYYY-MM-DD`(ISO 타임스탬프는 앞 10자)만 유효 날짜로 본다. 그 밖은 None."""
    text = _text(value)
    if len(text) < 10:
        return None
    text = text[:10]
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return None
    return text


def _unit_is_usd(value: Any) -> bool:
    return _text(value).upper() == "USD"


def _days(start: str, end: str) -> int | None:
    try:
        return (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days
    except (TypeError, ValueError):
        return None


def fiscal_year_consistent(declared: Any, period_end: str) -> tuple[bool, str | None]:
    """근거에 적힌 회계연도가 그 기간의 회계연도와 맞는가.

    결산월이 1~6월인 기업(소매 52/53주 회계연도)은 '전년도 라벨'을 쓴다
    (예: FY2024 = 2025-02-02 종료). 그 밖에는 `period_end` 의 연도와 같아야 한다.
    적혀 있지 않으면(선택 항목) 기간 자체로 판정하므로 통과시킨다.
    """
    if declared in (None, ""):
        return True, None
    try:
        fiscal_year = int(str(declared).strip())
    except (TypeError, ValueError):
        return False, "fiscal_year_invalid"
    year = int(period_end[:4])
    allowed = {year, year - 1} if period_end[5:7] <= "06" else {year}
    if fiscal_year in allowed:
        return True, None
    return False, "fiscal_year_mismatch"


def _rejected(reasons: list[str], **extra: Any) -> dict[str, Any]:
    return {"status": "rejected", "reason": reasons[0], "reasons": list(reasons),
            "labels": [_label(r) for r in reasons], **extra}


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
                    "fy": row.get("fy"),
                    "fp": row.get("fp"),
                    "frame": row.get("frame"),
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


def candidate_reasons(candidate: dict[str, Any], period_end: str,
                      filed_cutoff: str | None = None) -> list[str]:
    """Company Facts custom 개념 후보가 OE 입력으로 쓸 수 있는 값인지 검사한 사유 목록.

    빈 목록이면 유효하다. 사유가 하나라도 있으면 계산에 넣지 않는다.
    """
    reasons: list[str] = []
    if candidate.get("value") is None:
        reasons.append("value_missing")
    if not _unit_is_usd(candidate.get("unit")):
        reasons.append("unit_not_usd")
    if not _text(candidate.get("accn")):
        reasons.append("accn_missing")
    if not _text(candidate.get("form")):
        reasons.append("form_missing")
    filed = _iso_date(candidate.get("filed"))
    if filed is None:
        reasons.append("filed_missing" if not _text(candidate.get("filed")) else "filed_invalid")
    elif filed_cutoff and filed > filed_cutoff:
        reasons.append("filed_after_as_of")
    if _iso_date(candidate.get("period_end")) != period_end:
        reasons.append("period_mismatch")
    if _text(candidate.get("period_start")):
        duration = candidate.get("duration_days")
        if duration is None or not (config.ANNUAL_DAYS_MIN <= duration <= config.ANNUAL_DAYS_MAX):
            reasons.append("period_not_annual")
    # companyfacts 의 fy 는 그 사실을 담은 '제출 회계연도'다(비교연도도 함께 실린다).
    # 따라서 대상 연도보다 이전일 수 없고, 그 경우만 회계연도 불일치로 본다.
    fy = candidate.get("fy")
    if fy not in (None, ""):
        try:
            fiscal_year = int(str(fy).strip())
        except (TypeError, ValueError):
            reasons.append("fiscal_year_invalid")
        else:
            if fiscal_year < int(period_end[:4]) - 1:
                reasons.append("fiscal_year_mismatch")
    if not (_text(candidate.get("source")) or _text(candidate.get("concept"))):
        reasons.append("source_missing")
    return reasons


def load_evidence_file(path: str | Path | None = None, cik: Any = None,
                       ticker: str | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """근거 파일에서 **이 회사의** 레코드만 읽는다. 파일이 없으면 빈 목록(오류 아님).

    회사 확인 규칙(2단계 Dot 검수 지적 3)
    1. 최상위 `list` 나 `records` 목록 단독처럼 **회사 키·CIK·티커 매칭 없이 일괄 적용되는 구조는
       전면 거부**한다(`company_key_missing`). 다른 종목의 근거가 이 종목에 들어가지 않게 한다.
    2. 티커·CIK 키로 매칭한다. 키는 `HD`·`354950`·`0000354950`·`CIK0000354950` 형태를 모두 받는다.
    3. 최상위에 `cik`/`ticker` 식별 블록이 있으면 분석 회사와 일치해야 목록을 읽는다.
    4. 키가 맞아도 **레코드 내부**의 `cik`·`ticker` 가 분석 회사와 다르면 그 레코드는 거부한다
       (`attach_evidence` 가 `cik_mismatch`/`ticker_mismatch` 로 남긴다).
    """
    resolved = Path(path or os.environ.get(config.MAINTENANCE_EVIDENCE_ENV)
                    or config.MAINTENANCE_EVIDENCE_PATH)
    info: dict[str, Any] = {"path": str(resolved), "exists": resolved.exists(), "records": 0,
                            "error": None, "status": "missing", "reasons": [],
                            "matched_key": None,
                            "company": {"cik": normalize_cik(cik),
                                        "ticker": normalize_ticker(ticker)}}
    if not resolved.exists():
        return [], info
    try:
        payload = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:  # noqa: BLE001 - 근거 없음으로 처리
        info["error"] = f"{type(exc).__name__}: {exc}"
        return [], info

    def _reject(reasons: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        info["status"] = "rejected"
        info["reasons"] = list(reasons)
        info["labels"] = [_label(reason) for reason in reasons]
        info["records"] = 0
        return [], info

    def _unscoped_keys(payload_dict: dict[str, Any]) -> list[str]:
        return [key for key in UNSCOPED_RECORD_KEYS
                if isinstance(payload_dict.get(key), list)]

    rows: Any = None
    if isinstance(payload, list):
        # 회사 확인 없는 최상위 JSON 목록 — 모든 종목에 적용되는 구조라 전면 거부.
        return _reject(["company_key_missing"])
    if not isinstance(payload, dict):
        return _reject(["invalid_record"])

    top_identity = {key: payload.get(key) for key in ("cik", "ticker")
                    if payload.get(key) not in (None, "")}
    if top_identity:
        # 회사 식별 블록을 가진 형태 — 대조에 실패하면 목록을 읽지 않는다.
        reasons = company_identity_reasons(top_identity, cik=cik, ticker=ticker)
        if reasons:
            return _reject(reasons)
        lists = _unscoped_keys(payload)
        if len(lists) > 1:
            return _reject(["invalid_record"])
        if not lists:
            return [], info
        rows = payload[lists[0]]
        info["matched_key"] = f"company_block:{lists[0]}"
    else:
        keys: list[str] = []
        found_ticker = normalize_ticker(ticker)
        found_cik = normalize_cik(cik)
        if found_ticker:
            keys.append(found_ticker)
        if found_cik:
            keys.extend([found_cik, f"CIK{found_cik}"])
        if cik is not None and not isinstance(cik, bool) and str(cik).strip():
            keys.append(str(cik).strip())          # 파일에 숫자 그대로 적힌 키
        matched = next((key for key in keys if key in payload), None)
        if matched is not None:
            rows = payload[matched]
            info["matched_key"] = matched
        elif _unscoped_keys(payload):
            # 티커·CIK 키 없이 레코드 목록만 있는 형태 — 일괄 적용이므로 전면 거부.
            return _reject(["company_key_missing"])
        else:
            # 이 회사의 키가 없는 정상적인 회사별 파일 — 근거 없음(오류 아님).
            return [], info

    if not isinstance(rows, list):
        return _reject(["invalid_record"])
    records = [row for row in rows if isinstance(row, dict)]
    info["records"] = len(records)
    info["status"] = "ok" if records else "missing"
    return records, info


def _component(record: dict[str, Any], name: str, period_end: str,
               *, as_of: str | None = None) -> tuple[float | None, dict[str, Any]]:
    """근거 레코드의 한 구성요소를 검증해 (값, 계보) 로 돌린다.

    값·출처·접수번호·서식·제출일·단위·기간 중 하나라도 검증을 통과하지 못하면
    ``(None, {"status": "rejected", "reasons": [...]})`` 를 돌려주고 계산에 쓰지 않는다.
    구성요소에 `accn`·`form`·`filed` 가 없으면 같은 레코드(같은 공시)의 값을 상속한다.
    """
    raw = record.get(name)
    if raw is None:
        return None, {"status": "missing", "reason": "not_reported", "reasons": ["not_reported"],
                      "labels": [_label("not_reported")]}
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        # 숫자만 있으면 출처·기간이 없으므로 근거로 인정하지 않는다.
        return None, _rejected(["source_missing"])
    if not isinstance(raw, dict):
        return None, _rejected(["invalid_record"])

    reasons: list[str] = []
    value = _num(raw.get("value"))
    if value is None:
        reasons.append("value_missing")
    source = _text(raw.get("source"))
    if not source:
        reasons.append("source_missing")
    accn = _text(raw.get("accn")) or _text(record.get("accn"))
    if not accn:
        reasons.append("accn_missing")
    form = _text(raw.get("form")) or _text(record.get("form"))
    if not form:
        reasons.append("form_missing")
    unit = raw.get("unit") if raw.get("unit") is not None else record.get("unit")
    if unit in (None, "") or isinstance(unit, bool):
        reasons.append("unit_missing")
    elif not _unit_is_usd(unit):
        reasons.append("unit_not_usd")
    period = _iso_date(raw.get("period_end") or record.get("period_end") or period_end)
    if period is None:
        reasons.append("period_invalid")
    elif period != period_end:
        reasons.append("period_mismatch")
    raw_filed = raw.get("filed") if raw.get("filed") is not None else record.get("filed")
    filed = _iso_date(raw_filed)
    if filed is None:
        reasons.append("filed_invalid" if _text(raw_filed) else "filed_missing")
    elif as_of and filed > as_of:
        reasons.append("filed_after_as_of")
    fiscal_year = raw.get("fiscal_year", raw.get("fy"))
    if fiscal_year is None:
        fiscal_year = record.get("fiscal_year", record.get("fy"))
    ok, fiscal_reason = fiscal_year_consistent(fiscal_year, period_end)
    if not ok and fiscal_reason:
        reasons.append(fiscal_reason)
    if reasons:
        return None, _rejected(reasons, value=value if value is not None else None)
    return value, {
        "status": "ok",
        "value": value,
        "source": source,
        "form": form,
        "accn": accn,
        "filed": filed,
        "period_end": period,
        "unit": "USD",
        "fiscal_year": fiscal_year,
        "note": raw.get("note"),
        # 이 값이 어느 회사 공시인지 — 엔진 재검증(`math_engine._evidenced`)이 다시 대조한다.
        "company_cik": normalize_cik(record.get("cik") or raw.get("cik")),
        "company_ticker": (normalize_ticker(record.get("ticker"))
                           or normalize_ticker(raw.get("ticker"))),
    }


def resolve_year(record: dict[str, Any] | None, *, period_end: str,
                 concept_rows: list[dict[str, Any]] | None = None,
                 filed_cutoff: str | None = None) -> dict[str, Any]:
    """한 회계연도의 유지투자 구성요소와 계보를 만든다.

    우선순위: 근거 파일(사람이 원문 확인) → Company Facts custom 개념.
    각 구성요소는 값과 출처(접수번호·서식·제출일·단위)가 모두 검증을 통과해야 채택한다.
    """
    record = record or {}
    out: dict[str, Any] = {"period_end": period_end, "components": {}, "status": "missing",
                           "rejected": [], "candidate_rejections": []}
    for name in config.MAINTENANCE_COMPONENTS:
        value, detail = _component(record, name, period_end, as_of=filed_cutoff)
        component_reasons: list[str] = []
        if value is None and detail.get("status") == "rejected":
            component_reasons = list(detail.get("reasons") or [])
        rows = (concept_rows or {}).get(name) if isinstance(concept_rows, dict) else None
        if value is None and rows:
            for candidate in rows:
                reasons = candidate_reasons(candidate, period_end, filed_cutoff)
                if reasons:
                    out["candidate_rejections"].append({
                        "component": name, "path": "companyfacts",
                        "concept": candidate.get("concept"), "unit": candidate.get("unit"),
                        "period_end": candidate.get("period_end"),
                        "filed": candidate.get("filed"), **(_rejected(reasons)),
                    })
                    continue
                value, detail = candidate["value"], {**candidate, "status": "ok"}
                component_reasons = []
                break
        if value is None:
            path = "evidence_file" if record else ("companyfacts" if rows else None)
            if component_reasons:
                out["rejected"].append({"component": name, "path": path,
                                        **(_rejected(component_reasons))})
            else:
                out["rejected"].append({"component": name, "path": path,
                                        "status": detail.get("status", "missing"),
                                        "reason": detail.get("reason", "not_reported"),
                                        "reasons": detail.get("reasons") or ["not_reported"],
                                        "labels": detail.get("labels")
                                        or [_label(detail.get("reason") or "not_reported")]})
            out["components"][name] = None
            continue
        out["components"][name] = {"value": value,
                                   **{k: v for k, v in detail.items() if k != "value"}}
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
    검증을 통과한 근거가 없으면 값을 비워 두고(OE=N/A) 거부 사유를 남긴다.
    """
    file_reasons: list[str] = []
    if records is None:
        records, file_info = load_evidence_file(evidence_path, cik=cik, ticker=ticker)
        file_reasons = list(file_info.get("reasons") or [])
    else:
        file_info = {"path": None, "exists": bool(records), "records": len(records), "error": None,
                     "status": "ok" if records else "missing", "reasons": [], "matched_key": None}
    by_period: dict[str, dict[str, Any]] = {}
    records_rejected: list[dict[str, Any]] = []
    for record in records:
        # 레코드가 스스로 밝힌 회사(CIK·티커)가 분석 회사와 다르면 그 레코드는 쓰지 않는다.
        identity_reasons = company_identity_reasons(record, cik=cik, ticker=ticker)
        if identity_reasons:
            records_rejected.append({
                "period_end": record.get("period_end"),
                "declared": {"cik": record.get("cik"), "ticker": record.get("ticker")},
                **_rejected(identity_reasons),
            })
            continue
        period = _iso_date(record.get("period_end"))
        filed = _iso_date(record.get("filed"))
        if period is None:
            records_rejected.append({"period_end": record.get("period_end"),
                                     "reason": "period_invalid"})
            continue
        if as_of and filed and filed > as_of:
            records_rejected.append({"period_end": period, "filed": record.get("filed"),
                                     "reason": "filed_after_as_of"})
            continue
        by_period[period] = record

    summary: dict[str, Any] = {
        "status": "missing",
        "company": {"cik": normalize_cik(cik), "ticker": normalize_ticker(ticker)},
        "source": SOURCE_EVIDENCE_FILE if records else None,
        "evidence_file": file_info,
        "records_used": 0,
        "records_rejected": records_rejected,
        "years": {},
        "missing": [],
        "rejection_counts": {},   # 제시됐지만 검증에서 거부된 사유만(근거 없음은 제외)
        "note": ("유지 CapEx·유지 운전자본은 공시 근거(값·출처·접수번호·서식·제출일·USD 단위·"
                 "대상 회계연도)가 모두 확인될 때만 OE 에 넣는다. 없으면 0·추정치로 채우지 않고 OE=N/A."),
    }
    counts: dict[str, int] = {}

    def _count(reasons: Iterable[str]) -> None:
        """거부 사유 집계. ``not_reported``(근거 자체가 없음)는 '거부'가 아니라 제외한다."""
        for reason in reasons:
            if reason == "not_reported":
                continue
            counts[reason] = counts.get(reason, 0) + 1

    index = concept_index(payload)
    for year in years or []:
        period = _iso_date(year.get("period_end")) or str(year.get("period_end") or "")[:10]
        concept_rows = {name: _candidates_from_index(index.get(name), period)
                        for name in config.MAINTENANCE_COMPONENTS}
        resolved = resolve_year(by_period.get(period), period_end=period,
                                concept_rows=concept_rows, filed_cutoff=as_of)
        year["maintenance_evidence"] = {
            "status": resolved["status"],
            "period_end": period,
            "components": resolved["components"],
            "rejected": resolved["rejected"],
            "candidate_rejections": resolved["candidate_rejections"],
            "concept_candidates": sum(len(rows) for rows in concept_rows.values()),
        }
        for item in resolved["rejected"]:
            _count(item.get("reasons") or [])
        for item in resolved["candidate_rejections"]:
            _count(item.get("reasons") or [])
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
                "reasons": {item.get("component"): list(item.get("reasons") or [])
                            for item in resolved["rejected"]},
            })
        summary["years"][period] = resolved["status"]

    for item in records_rejected:
        _count(item.get("reasons") or [item["reason"]])
    if file_reasons:
        # 파일 자체가 거부된 경우(회사 키 없음·회사 불일치)도 거부 사유로 집계한다.
        _count(file_reasons)
        summary["source"] = None
    summary["rejection_counts"] = counts
    recent = (years or [])[-config.OE_BASE_YEARS:]
    if recent and all(summary["years"].get(str(y.get("period_end"))[:10]) == "complete" for y in recent):
        summary["status"] = "complete"
    elif any(value == "complete" for value in summary["years"].values()):
        summary["status"] = "partial"
    return summary
