"""투자 Journal — 판정 시점의 스냅샷·가설·반증 조건을 고정 저장하고 최신 분석과 자동 대조한다.

무엇을 남기는가
---------------
판정은 그날의 가격과 그날 공시된 재무제표에 대한 주장이다. 나중에 점수만 다시 계산하면
"왜 그때 그렇게 판단했는지"가 사라지므로, Journal 은 다음을 고정 저장한다.

* 판정 시점의 티커·가격·점수·판정 라벨
* 그 계산에 들어간 핵심 지표(매출·영업이익·순이익·OCF·CapEx·Owner Earnings·자기자본·장기부채·현금)
* 3대 가설 요약과 **자동 생성된 반증 조건**(예: OPM 하락, 장기부채 상환연수 > 5, 음수 자기자본)
* 사용자가 적은 note·custom_disproof

나중에 ``GET /api/journal`` 은 저장된 각 항목을 현재 분석과 대조해
``drift_check``(``intact`` / ``warning`` / ``disproved``)를 붙여 돌려준다.

저장 위치
---------
기본 ``data/v3/journal.json`` (재배포 대상 아님, .gitignore). 테스트는 환경변수
``SCREENER_JOURNAL_PATH`` 로 임시 파일을 쓴다. 손상된 파일은 빈 Journal 로 취급하고
덮어쓰지 않는다(원본 보존).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any

from . import config

JOURNAL_SCHEMA = "journal-1.0.0"

DRIFT_INTACT = "intact"
DRIFT_WARNING = "warning"
DRIFT_DISPROVED = "disproved"
DRIFT_UNKNOWN = "unknown"

STATE_TRIGGERED = "triggered"
STATE_CLEAR = "clear"
STATE_UNKNOWN = "unknown"
STATE_MANUAL = "manual"

_LOCK = threading.RLock()

# 자동 반증 조건의 기본 임계값(가설별). 값이 없으면 조건은 unknown 으로 남는다.
DISPROOF_THRESHOLDS: dict[str, float] = {
    "ROIC_BELOW_12PCT": 0.12,
    "ROE_BELOW_15PCT": 0.15,
    "FCF_CONVERSION_BELOW_0_6": 0.60,
    "DEBT_PAYBACK_OVER_5": 5.0,
    "SHARE_DILUTION_OVER_2PCT": 0.02,
    "SAFETY_MARGIN_BELOW_ZERO": 0.0,
    "OE_YIELD_BELOW_RISK_FREE": 0.0,
    "NEGATIVE_EQUITY": 0.0,
    "NEGATIVE_OWNER_EARNINGS": 0.0,
    "OPM_DECLINE": 0.0,
}


# ---------------------------------------------------------------------------
# 저장소
# ---------------------------------------------------------------------------
def journal_path() -> Path:
    """Journal 파일 경로. ``SCREENER_JOURNAL_PATH`` 가 있으면 그쪽(테스트·재현용)."""
    override = os.environ.get(config.JOURNAL_PATH_ENV, "").strip()
    return Path(override) if override else Path(config.JOURNAL_FILE)


def display_path() -> str:
    """응답에 넣을 Journal 경로. 저장소 안이면 상대 경로로(절대경로 노출 삼가)."""
    path = journal_path()
    try:
        return path.resolve().relative_to(Path(config.ROOT).resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def load_all() -> dict[str, Any]:
    """전체 Journal. 파일이 없거나 깨졌으면 빈 Journal(원본 파일은 건드리지 않는다)."""
    path = journal_path()
    empty = {"schema_version": JOURNAL_SCHEMA, "updated_at": None, "entries": []}
    if not path.exists():
        return empty
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 손상된 파일은 빈 Journal 로 본다
        return {**empty, "error": "journal file unreadable"}
    if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
        return {**empty, "error": "journal file malformed"}
    return {**empty, **payload}


def _write_all(payload: dict[str, Any]) -> None:
    path = journal_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps({**payload, "updated_at": _now_iso()}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    os.replace(tmp, path)


def save_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """항목을 Journal 에 추가(같은 entry_id 는 교체하지 않고 거부)."""
    with _LOCK:
        payload = load_all()
        entries = [e for e in payload["entries"] if e.get("entry_id") != entry.get("entry_id")]
        entries.append(entry)
        _write_all({**payload, "entries": entries})
    return entry


def get_entry(entry_id: str) -> dict[str, Any] | None:
    for entry in load_all()["entries"]:
        if entry.get("entry_id") == entry_id:
            return entry
    return None


def entries() -> list[dict[str, Any]]:
    return list(load_all()["entries"])


# ---------------------------------------------------------------------------
# 스냅샷 · 가설 · 반증 조건
# ---------------------------------------------------------------------------
def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out else None


def _r(value: Any, digits: int = 6) -> float | None:
    number = _num(value)
    return None if number is None else round(number, digits)


def _ttm(analysis: dict[str, Any], name: str) -> float | None:
    ttm = ((analysis.get("financials") or {}).get("ttm") or {})
    return _num(ttm.get(name))


def _component(analysis: dict[str, Any], key: str) -> dict[str, Any]:
    return (((analysis.get("moat") or {}).get("components") or {}).get(key) or {})


def _gate_check(analysis: dict[str, Any], code: str) -> dict[str, Any]:
    for check in ((analysis.get("gate") or {}).get("checks") or []):
        if check.get("code") == code:
            return check
    return {}


def _component_state(block: dict[str, Any]) -> str:
    score, max_score = _num(block.get("score")), _num(block.get("max_score"))
    if score is None or not max_score:
        return "unknown"
    ratio = score / max_score
    if ratio >= 0.75:
        return "met"
    if ratio >= 0.40:
        return "partial"
    return "not_met"


def latest_filed(analysis: dict[str, Any]) -> str | None:
    """이 분석이 쓴 공시 중 가장 늦은 제출일(filed). 새 공시 감지에 쓴다."""
    found: list[str] = []
    evidence = (analysis.get("evidence") or {}).get("metrics") or {}
    for item in evidence.values():
        if item.get("filed"):
            found.append(str(item["filed"]))
    if not found:
        for year in ((analysis.get("financials") or {}).get("years") or []):
            filed = year.get("revenue__filed") or year.get("net_income__filed")
            if filed:
                found.append(str(filed))
    return max(found) if found else None


def latest_accession(analysis: dict[str, Any]) -> str | None:
    """``latest_filed`` 와 같은 공시의 접수번호(ACCESSION). 새 공시 워치의 비교 기준.

    evidence 의 각 지표는 ``raw_inputs.accn``(companyfacts 가 준 접수번호)을 남긴다.
    가장 늦은 ``filed`` 를 가진 지표의 접수번호를 쓴다(없으면 ``None`` — 추정하지 않는다).
    """
    evidence = (analysis.get("evidence") or {}).get("metrics") or {}
    best: tuple[str, str] | None = None
    for item in evidence.values():
        filed = item.get("filed")
        accession = ((item.get("raw_inputs") or {}).get("accn")
                     or (item.get("checks") or [{}])[0].get("accn"))
        if not filed or not accession:
            continue
        if best is None or str(filed) > best[0]:
            best = (str(filed), str(accession))
    return best[1] if best else None


def opm_ttm(analysis: dict[str, Any]) -> float | None:
    revenue, operating = _ttm(analysis, "revenue"), _ttm(analysis, "operating_income")
    if revenue in (None, 0) or operating is None:
        return None
    return operating / revenue


def _condition(condition_id: str, *, hypothesis: int | None, label: str, metric: str,
               value: Any, operator: str, threshold: Any, description: str,
               unit: str = "ratio", source: str = "auto",
               context: dict[str, Any] | None = None) -> dict[str, Any]:
    """반증 조건 한 건. ``state`` 는 이 값이 조건을 만족하는지로 정한다."""
    number, limit = _num(value), _num(threshold)
    if source == "custom":
        state = STATE_MANUAL
    elif number is None or limit is None:
        state = STATE_UNKNOWN
    else:
        # 반올림 오차로 조건이 스스로 켜지지 않도록 임계값 크기에 비례한 여유를 둔다
        # (예: OPM 이 정확히 10년 평균과 같을 때 '하락'으로 보지 않는다).
        slack = 1e-6 * max(abs(limit), 1.0) if unit != "USD" else 1.0
        satisfied = {
            "<": number < limit - slack,
            "<=": number <= limit - slack,
            ">": number > limit + slack,
            ">=": number >= limit + slack,
        }[operator]
        state = STATE_TRIGGERED if satisfied else STATE_CLEAR
    return {
        "id": condition_id,
        "hypothesis": hypothesis,
        "label": label,
        "metric": metric,
        "value": _r(number),
        "operator": operator,
        "threshold": _r(limit),
        "unit": unit,
        "state": state,
        "description": description,
        "source": source,
        "context": context or {},
    }


def disproof_conditions(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    """현재 분석에서 자동 생성하는 반증 조건 목록.

    각 조건은 "이 값이 이렇게 되면 그때의 판단은 틀린 것"이라는 문장을 숫자로 고정한 것이다.
    판정 시점의 ``state`` 와 함께 저장해 두고, 나중에 같은 식으로 다시 계산해 대조한다.
    """
    metrics = analysis.get("metrics") or {}
    valuation = analysis.get("valuation") or {}
    balance = (analysis.get("financials") or {}).get("balance_sheet") or {}
    gate = analysis.get("gate") or {}
    roe_raw = _component(analysis, "roe").get("raw_value") or {}
    debt_check = _gate_check(analysis, "NET_DEBT_OVER_5X_NI")

    conditions = [
        _condition(
            "OPM_DECLINE", hypothesis=1, label="영업이익률이 10년 평균 아래로 내려간다",
            metric="opm_ttm", value=opm_ttm(analysis), operator="<",
            threshold=metrics.get("opm_mean"),
            description=("TTM 영업이익률이 다년 평균보다 낮아지면 '가격 결정력이 유지된다'는 "
                         "해자 가설이 약해진다"),
            context={"opm_mean_10y": metrics.get("opm_mean"),
                     "opm_trend_per_year": metrics.get("opm_trend_per_year")}),
        _condition(
            "ROIC_BELOW_12PCT", hypothesis=1, label="ROIC 평균이 12% 아래로 떨어진다",
            metric="roic_mean", value=metrics.get("roic_mean"), operator="<",
            threshold=DISPROOF_THRESHOLDS["ROIC_BELOW_12PCT"],
            description="투하자본수익률이 자본비용 근처로 내려오면 경쟁우위가 사라진 것으로 본다",
            context={"roic_min": (_component(analysis, "roic").get("raw_value") or {}).get("min"),
                     "roic_stdev": (_component(analysis, "roic").get("raw_value") or {}).get("stdev")}),
        _condition(
            "ROE_BELOW_15PCT", hypothesis=2, label="ROE 평균이 15% 아래로 떨어진다",
            metric="roe_mean", value=metrics.get("roe_mean"), operator="<",
            threshold=DISPROOF_THRESHOLDS["ROE_BELOW_15PCT"],
            description="자기자본이익률이 15% 아래로 내려가면 '높은 ROE 유지' 가설이 반증된다",
            context={"positive_years": roe_raw.get("positive_years"), "years": roe_raw.get("years")}),
        _condition(
            "NEGATIVE_EQUITY", hypothesis=2, label="자기자본이 음수가 된다",
            metric="equity", value=balance.get("equity"), operator="<",
            threshold=DISPROOF_THRESHOLDS["NEGATIVE_EQUITY"], unit="USD",
            description="자본잠식은 ROE·부채 판정 자체를 무의미하게 만든다(하드 필터 탈락 조건)",
            context={"as_of": balance.get("as_of"), "form": balance.get("form")}),
        _condition(
            "FCF_CONVERSION_BELOW_0_6", hypothesis=3, label="FCF 전환율이 0.6 아래로 떨어진다",
            metric="fcf_conversion_mean", value=metrics.get("fcf_conversion_mean"), operator="<",
            threshold=DISPROOF_THRESHOLDS["FCF_CONVERSION_BELOW_0_6"],
            description="회계 이익이 현금으로 남지 않으면 '이익이 현금으로 남는다' 가설이 반증된다"),
        _condition(
            "NEGATIVE_OWNER_EARNINGS", hypothesis=3, label="TTM Owner Earnings 가 0 이하가 된다",
            metric="owner_earnings_ttm", value=valuation.get("owner_earnings_ttm"), operator="<=",
            threshold=DISPROOF_THRESHOLDS["NEGATIVE_OWNER_EARNINGS"], unit="USD",
            description="OCF − CapEx 가 0 이하이면 주주에게 돌아갈 현금이 없다(DCF 계산도 불가)"),
        _condition(
            "DEBT_PAYBACK_OVER_5", hypothesis=None, label="장기부채 상환연수가 5년을 넘는다",
            metric="debt_payback_years", value=debt_check.get("value"), operator=">",
            threshold=DISPROOF_THRESHOLDS["DEBT_PAYBACK_OVER_5"],
            description="장기부채를 최근 3년 평균 순이익의 5배 넘게 갚아야 하면 하드 필터 탈락이다",
            context={"detail": debt_check.get("detail"), "status": debt_check.get("status")}),
        _condition(
            "SHARE_DILUTION_OVER_2PCT", hypothesis=3, label="희석주식수가 연 2% 넘게 늘어난다",
            metric="share_cagr", value=gate.get("share_cagr"), operator=">",
            threshold=DISPROOF_THRESHOLDS["SHARE_DILUTION_OVER_2PCT"],
            description="주주 몫이 매년 2% 넘게 희석되면 주주환원 가설이 반증된다"),
        _condition(
            "SAFETY_MARGIN_BELOW_ZERO", hypothesis=None, label="안전마진이 0 아래로 내려간다",
            metric="safety_margin", value=(analysis.get("verdict") or {}).get("safety_margin"),
            operator="<", threshold=DISPROOF_THRESHOLDS["SAFETY_MARGIN_BELOW_ZERO"],
            description=("내재가치 추정치보다 주가가 높아지면 '가격에 여유가 있다'는 판단이 "
                         "성립하지 않는다(DCF 는 미검증 가설)"),
            context={"intrinsic_value_base": (((valuation.get("dcf") or {})
                                               .get("intrinsic_value_per_share") or {}).get("base"))}),
        _condition(
            "OE_YIELD_BELOW_RISK_FREE", hypothesis=None, label="Owner Earnings 수익률이 10년물 금리 아래로 간다",
            metric="owner_earnings_spread", value=valuation.get("owner_earnings_spread"), operator="<",
            threshold=DISPROOF_THRESHOLDS["OE_YIELD_BELOW_RISK_FREE"],
            description="무위험 금리보다 낮은 현금수익률이면 굳이 이 주식을 들 이유가 줄어든다",
            context={"owner_earnings_yield": valuation.get("owner_earnings_yield"),
                     "risk_free_10y": valuation.get("risk_free_10y")}),
    ]
    for index, condition in enumerate(conditions, start=1):
        condition["order"] = index
    return conditions


def hypotheses_summary(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    """3대 가설 요약 — 각 가설을 무엇으로 쟀고 지금 어떤 상태인지."""
    metrics = analysis.get("metrics") or {}
    valuation = analysis.get("valuation") or {}
    roic_component = _component(analysis, "roic")
    return [
        {
            "id": 1,
            "statement": "경쟁우위(해자)가 있고 장기적으로 일관된다",
            "measures": ["ROIC 평균·최저", "GP/A", "영업이익률 수준·추세·안정성"],
            "values": {"roic_mean": _r(metrics.get("roic_mean")),
                       "gpa_mean": _r(metrics.get("gpa_mean")),
                       "opm_mean": _r(metrics.get("opm_mean")),
                       "opm_trend_per_year": _r(metrics.get("opm_trend_per_year"))},
            "score": _r(_component(analysis, "roic").get("score"), 3),
            "max_score": roic_component.get("max_score"),
            "state": _component_state(roic_component),
        },
        {
            "id": 2,
            "statement": "높은 자기자본이익률이 유지된다",
            "measures": ["ROE 평균", "ROE 양(+) 연수 비율"],
            "values": {"roe_mean": _r(metrics.get("roe_mean")),
                       "roe_positive_years": ((_component(analysis, "roe").get("raw_value") or {})
                                              .get("positive_years")),
                       "roe_years": ((_component(analysis, "roe").get("raw_value") or {}).get("years"))},
            "score": _r(_component(analysis, "roe").get("score"), 3),
            "max_score": _component(analysis, "roe").get("max_score"),
            "state": _component_state(_component(analysis, "roe")),
        },
        {
            "id": 3,
            "statement": "이익이 현금으로 남고 주주에게 돌아간다",
            "measures": ["Owner Earnings(OCF−CapEx)", "FCF 전환율", "주주환원율·주식수 감소"],
            "values": {"owner_earnings_ttm": _r(valuation.get("owner_earnings_ttm")),
                       "fcf_conversion_mean": _r(metrics.get("fcf_conversion_mean")),
                       "payout_ratio_mean": _r(metrics.get("payout_ratio_mean")),
                       "share_cagr": _r(metrics.get("share_cagr"))},
            "score": _r(_component(analysis, "owner_earnings").get("score"), 3),
            "max_score": _component(analysis, "owner_earnings").get("max_score"),
            "state": _component_state(_component(analysis, "owner_earnings")),
        },
    ]


def build_snapshot(analysis: dict[str, Any]) -> dict[str, Any]:
    """분석 응답에서 Journal 에 고정 저장할 스냅샷만 뽑는다."""
    financials = analysis.get("financials") or {}
    ttm = financials.get("ttm") or {}
    balance = financials.get("balance_sheet") or {}
    valuation = analysis.get("valuation") or {}
    verdict = analysis.get("verdict") or {}
    metrics = analysis.get("metrics") or {}
    meta = analysis.get("meta") or {}
    return {
        "ticker": analysis.get("ticker"),
        "company_name": analysis.get("company_name"),
        "cik": analysis.get("cik"),
        "verdict": {
            "label": verdict.get("label"),
            "total_score": verdict.get("total_score"),
            "quality_score": verdict.get("quality_score"),
            "valuation_score": verdict.get("valuation_score"),
            "safety_margin": verdict.get("safety_margin"),
            "reason_codes": verdict.get("reason_codes") or [],
            "warnings": verdict.get("warnings") or [],
        },
        "price": {
            "price": valuation.get("price"),
            "price_as_of": valuation.get("price_as_of"),
            "price_is_delayed": valuation.get("price_is_delayed"),
            "market_cap": valuation.get("market_cap"),
            "market_cap_basis": valuation.get("market_cap_basis"),
            "owner_earnings_yield": valuation.get("owner_earnings_yield"),
            "owner_earnings_spread": valuation.get("owner_earnings_spread"),
            "risk_free_10y": valuation.get("risk_free_10y"),
            "ev_over_ebit": valuation.get("ev_over_ebit"),
        },
        "key_metrics": {
            "revenue_ttm": ttm.get("revenue"),
            "operating_income_ttm": ttm.get("operating_income"),
            "net_income_ttm": ttm.get("net_income"),
            "ocf_ttm": ttm.get("ocf"),
            "capex_ttm": ttm.get("capex"),
            "owner_earnings_ttm": ttm.get("owner_earnings"),
            "equity": balance.get("equity"),
            "long_term_debt": balance.get("total_debt"),
            "cash": balance.get("cash"),
            "opm_ttm": _r(opm_ttm(analysis)),
            "roic_mean": metrics.get("roic_mean"),
            "roe_mean": metrics.get("roe_mean"),
            "opm_mean": metrics.get("opm_mean"),
            "fcf_conversion_mean": metrics.get("fcf_conversion_mean"),
            "gpa_mean": metrics.get("gpa_mean"),
            "share_cagr": metrics.get("share_cagr"),
        },
        "financial_basis": {
            "as_of": meta.get("as_of"),
            "balance_sheet_as_of": meta.get("balance_sheet_as_of"),
            "balance_sheet_form": meta.get("balance_sheet_form"),
            "ttm_basis_type": ttm.get("basis_type"),
            "ttm_period_end": ttm.get("period_end"),
            "ttm_quarters": ttm.get("ttm_quarters") or [],
            "latest_filed": latest_filed(analysis),
            "latest_accession": latest_accession(analysis),
            "filed_cutoff": (meta.get("as_of_mode") or {}).get("filed_cutoff"),
            "schema_version": analysis.get("schema_version"),
            "formula_version": analysis.get("formula_version"),
            "data_version": analysis.get("data_version"),
        },
        "evidence_summary": {
            "summary": (analysis.get("evidence") or {}).get("summary"),
            "statuses": {name: item.get("verification_status")
                         for name, item in ((analysis.get("evidence") or {}).get("metrics") or {}).items()},
        },
    }


def _custom_conditions(custom_disproof: Any) -> list[dict[str, Any]]:
    if not custom_disproof:
        return []
    items = [custom_disproof] if isinstance(custom_disproof, str) else list(custom_disproof)
    out = []
    for index, text in enumerate(items, start=1):
        if not isinstance(text, str) or not text.strip():
            continue
        out.append(_condition(f"CUSTOM_{index}", hypothesis=None, label=text.strip(),
                              metric="manual", value=None, operator="manual", threshold=None,
                              description="사용자가 직접 적은 반증 조건 — 자동 대조 불가, 직접 확인",
                              source="custom"))
    return out


def create_entry(analysis: dict[str, Any], *, note: str | None = None,
                 custom_disproof: Any = None) -> dict[str, Any]:
    """분석 스냅샷 + 반증 조건을 Journal 항목으로 만들어 저장한다."""
    snapshot = build_snapshot(analysis)
    created_at = _now_iso()
    entry_id = (f"jrn_{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S')}"
                f"_{snapshot['ticker']}_{uuid.uuid4().hex[:6]}")
    entry = {
        "entry_id": entry_id,
        "schema_version": JOURNAL_SCHEMA,
        "created_at": created_at,
        **snapshot,
        "hypotheses": hypotheses_summary(analysis),
        "disproof_conditions": disproof_conditions(analysis) + _custom_conditions(custom_disproof),
        "note": note,
        "custom_disproof": _custom_conditions(custom_disproof),
    }
    return save_entry(entry)


# ---------------------------------------------------------------------------
# 자동 대조(drift check)
# ---------------------------------------------------------------------------
def evaluate_current(conditions: list[dict[str, Any]],
                     analysis: dict[str, Any]) -> list[dict[str, Any]]:
    """저장된 반증 조건을 지금 값으로 다시 계산한다(조건·임계값은 저장본 그대로)."""
    current = {c["id"]: c for c in disproof_conditions(analysis)}
    out: list[dict[str, Any]] = []
    for stored in conditions:
        if stored.get("source") == "custom":
            out.append({**stored, "current_value": None, "current_state": STATE_MANUAL,
                        "changed": False})
            continue
        live = current.get(stored.get("id"))
        if live is None:
            out.append({**stored, "current_value": None, "current_state": STATE_UNKNOWN,
                        "changed": False})
            continue
        # 임계값은 저장 시점 값을 유지하고, 현재 값만 새로 계산한 상태를 쓴다.
        recomputed = _condition(stored["id"], hypothesis=stored.get("hypothesis"),
                                label=stored.get("label", ""), metric=stored.get("metric", ""),
                                value=live.get("value"), operator=stored.get("operator", "<"),
                                threshold=stored.get("threshold"),
                                description=stored.get("description", ""),
                                unit=stored.get("unit", "ratio"), source="auto")
        out.append({
            **stored,
            "current_value": live.get("value"),
            "current_state": recomputed["state"],
            "changed": (stored.get("state") != recomputed["state"]
                        or _r(stored.get("value")) != _r(live.get("value"))),
            "current_context": live.get("context"),
        })
    return out


def _relative_change(before: Any, after: Any) -> float | None:
    b, a = _num(before), _num(after)
    if b is None or a is None or b == 0:
        return None
    return (a - b) / abs(b)


def drift_check(entry: dict[str, Any], analysis: dict[str, Any]) -> dict[str, Any]:
    """저장 시점과 현재 분석을 대조해 intact / warning / disproved 를 돌려준다.

    * ``disproved`` — 저장된 반증 조건 중 하나 이상이 지금 성립한다.
    * ``warning``  — 조건은 성립하지 않지만 ① 새 공시(filed·기간)가 생겼거나
      ② 점수·안전마진·Owner Earnings 가 유의하게 나빠졌거나 ③ 현재 분석에
      evidence 불일치가 있을 때.
    * ``intact``   — 위 어느 것도 아니고 숫자가 그대로일 때.
    * ``unknown``  — 현재 분석을 못 구했을 때(사유를 ``error`` 에 남긴다).
    """
    conditions = evaluate_current(entry.get("disproof_conditions") or [], analysis)
    newly_triggered = [c for c in conditions
                       if c.get("current_state") == STATE_TRIGGERED
                       and c.get("state") != STATE_TRIGGERED]
    already_triggered = [c for c in conditions if c.get("state") == STATE_TRIGGERED]
    manual = [c for c in conditions if c.get("current_state") == STATE_MANUAL]

    stored_basis = entry.get("financial_basis") or {}
    current_basis = (build_snapshot(analysis)).get("financial_basis") or {}
    new_filings = []
    if current_basis.get("latest_filed") and stored_basis.get("latest_filed") != current_basis.get("latest_filed"):
        new_filings.append({"stored_latest_filed": stored_basis.get("latest_filed"),
                            "current_latest_filed": current_basis.get("latest_filed")})
    if (current_basis.get("ttm_period_end") and stored_basis.get("ttm_period_end")
            and current_basis["ttm_period_end"] != stored_basis["ttm_period_end"]):
        new_filings.append({"stored_ttm_period_end": stored_basis.get("ttm_period_end"),
                            "current_ttm_period_end": current_basis.get("ttm_period_end")})

    stored_metrics = entry.get("key_metrics") or {}
    current_snapshot = build_snapshot(analysis)
    current_metrics = current_snapshot.get("key_metrics") or {}
    score_before = _num(((entry.get("verdict") or {}).get("total_score")))
    score_after = _num(((current_snapshot.get("verdict") or {}).get("total_score")))
    margin_before = _num(((entry.get("verdict") or {}).get("safety_margin")))
    margin_after = _num(((current_snapshot.get("verdict") or {}).get("safety_margin")))
    deltas = {
        "total_score": _r((score_after - score_before)
                          if score_after is not None and score_before is not None else None),
        "quality_score": _r((_num(((current_snapshot.get("verdict") or {}).get("quality_score")))
                             - _num(((entry.get("verdict") or {}).get("quality_score"))))
                            if (_num((current_snapshot.get("verdict") or {}).get("quality_score")) is not None
                                and _num(((entry.get("verdict") or {}).get("quality_score"))) is not None)
                            else None),
        "safety_margin": _r((margin_after - margin_before)
                            if margin_after is not None and margin_before is not None else None),
        "owner_earnings_ttm_relative": _r(_relative_change(stored_metrics.get("owner_earnings_ttm"),
                                                           current_metrics.get("owner_earnings_ttm")), 4),
        "roic_mean_relative": _r(_relative_change(stored_metrics.get("roic_mean"),
                                                  current_metrics.get("roic_mean")), 4),
        "opm_ttm_relative": _r(_relative_change(stored_metrics.get("opm_ttm"),
                                                current_metrics.get("opm_ttm")), 4),
        "price_relative": _r(_relative_change((entry.get("price") or {}).get("price"),
                                              (current_snapshot.get("price") or {}).get("price")), 4),
    }
    evidence_warnings = [w for w in (((analysis.get("evidence") or {}).get("summary") or {})
                                     .get("warnings") or [])]

    deterioration: list[str] = []
    if deltas["total_score"] is not None and deltas["total_score"] <= -5.0:
        deterioration.append("total_score_down_5pt")
    if deltas["safety_margin"] is not None and deltas["safety_margin"] <= -0.10:
        deterioration.append("safety_margin_down_10pp")
    if deltas["owner_earnings_ttm_relative"] is not None and deltas["owner_earnings_ttm_relative"] <= -0.10:
        deterioration.append("owner_earnings_down_10pct")
    if deltas["roic_mean_relative"] is not None and deltas["roic_mean_relative"] <= -0.20:
        deterioration.append("roic_down_20pct")
    if deltas["opm_ttm_relative"] is not None and deltas["opm_ttm_relative"] <= -0.10:
        deterioration.append("opm_down_10pct")

    held = (current_snapshot.get("verdict") or {}).get("label") == "HOLD"
    if newly_triggered:
        status = DRIFT_DISPROVED
    elif held:
        status = DRIFT_UNKNOWN
    elif new_filings or deterioration or evidence_warnings:
        status = DRIFT_WARNING
    else:
        status = DRIFT_INTACT

    notes: list[str] = []
    if held:
        notes.append("현재 판정 보류 — 누락된 근거로 논지 유지를 확정할 수 없음")
    if newly_triggered:
        notes.append("판정 이후 반증 조건이 새로 성립했다 — 가설을 다시 검토해야 한다")
    if already_triggered:
        notes.append("판정 시점에 이미 성립해 있던 반증 조건: "
                     + ", ".join(c.get("id") or "?" for c in already_triggered))
    if new_filings:
        notes.append("판정 이후 새 공시(또는 새 기간)가 반영됐다 — 조건 재확인 필요")
    if deterioration:
        notes.append("핵심 지표가 나빠졌다: " + ", ".join(deterioration))
    if evidence_warnings:
        notes.append("현재 분석의 evidence 불일치: "
                     + ", ".join(sorted({w.get("metric", "?") for w in evidence_warnings})))
    if manual:
        notes.append(f"사용자 직접 반증 조건 {len(manual)}건은 자동 대조 대상이 아니다(직접 확인)")

    return {
        "status": status,
        "checked_at": _now_iso(),
        "current_label": (current_snapshot.get("verdict") or {}).get("label"),
        "current_total_score": score_after,
        "current_safety_margin": margin_after,
        "current_as_of": current_basis.get("as_of"),
        "current_latest_filed": current_basis.get("latest_filed"),
        "triggered_conditions": [
            {"id": c.get("id"), "label": c.get("label"), "metric": c.get("metric"),
             "threshold": c.get("threshold"), "current_value": c.get("current_value"),
             "operator": c.get("operator"), "new": c in newly_triggered}
            for c in newly_triggered + [c for c in already_triggered if c not in newly_triggered]
        ],
        "newly_triggered": [c.get("id") for c in newly_triggered],
        "already_triggered_at_booking": [c.get("id") for c in already_triggered
                                         if c not in newly_triggered],
        "manual_conditions": [{"id": c.get("id"), "label": c.get("label")} for c in manual],
        "new_filings": new_filings,
        "deltas": deltas,
        "deterioration": deterioration,
        "evidence_warnings": evidence_warnings,
        "notes": notes,
        "conditions": conditions,
    }


def unknown_drift(reason: str) -> dict[str, Any]:
    """현재 분석을 구하지 못했을 때의 drift_check."""
    return {
        "status": DRIFT_UNKNOWN,
        "checked_at": _now_iso(),
        "reason": reason,
        "triggered_conditions": [],
        "manual_conditions": [],
        "new_filings": [],
        "deltas": {},
        "deterioration": [],
        "evidence_warnings": [],
        "notes": ["현재 분석을 구하지 못해 대조하지 못했다 — 저장된 판정은 그대로 유효하다"],
    }
