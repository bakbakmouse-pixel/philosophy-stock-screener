"""Post-B follow-up records, kept strictly apart from the A/B verdict.

Stage 1 only defined the structure and a loader.  Stage 2 fills it in: after the
B verdict was frozen in commit ``FROZEN_COMMIT`` (file + commit fixed before any
post-B data was opened), the next annual filings (FY2024 10-K, accepted
2025-03) are read **only here**, to ask whether the business hypothesis behind
the B card held.

Separation rules enforced by this module:

* The follow-up documents never enter ``result["documents"]`` or the decisions
  fingerprint — they live in their own key.
* The screen rule applied to the follow-up data is the frozen one
  (``config.RULE_VERSION``); only the data is newer.
* The loader returns an empty mapping when the directory is missing, which is
  what keeps the A/B screen independent of these files (test ⑥).
* The outcome result is never read back into a judgement.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from . import config, report

OUTCOME_SCHEMA_VERSION = "outcome-1.0.0"

#: Commit that froze the B verdict before post-B data was opened (stage 1 final).
FROZEN_COMMIT = "5d5897731fad7700965ba9de9417040e0b3f327a"
#: Commit instant of FROZEN_COMMIT (Asia/Seoul).
FROZEN_AT = "2026-12-15T15:07:18+09:00"

_FOLLOW_UP_KIND = "annual"


def outcome_template(symbol: str, candidate_as_of: str, candidate_label: str,
                     accession: str) -> dict[str, Any]:
    return {
        "schema_version": OUTCOME_SCHEMA_VERSION,
        "symbol": symbol,
        "record_type": "outcome",
        "candidate_as_of": candidate_as_of,
        "candidate_label": candidate_label,
        "candidate_accession": accession,
        "frozen_at": None,
        "observations": [
            {
                "kind": "quarterly",
                "sort_order": 1,
                "period_end": None,
                "accession": None,
                "filing_url": None,
                "accepted_at": None,
                "metrics": {},
                "hypothesis_result": None,
                "notes": [],
            }
        ],
        "hypothesis_result": None,
        "limitations": [
            "outcome 레코드는 후보 판정을 고정한 뒤에만 채운다.",
            "이 레코드는 어떤 스크리닝 판정에도 입력으로 쓰이지 않는다.",
        ],
    }


def load_outcomes(directory: Path | None) -> dict[str, Any]:
    """Read outcome files if they exist; otherwise return an empty mapping."""
    if directory is None:
        return {}
    directory = Path(directory)
    if not directory.exists():
        return {}
    out: dict[str, Any] = {}
    for path in sorted(directory.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        symbol = payload.get("symbol") or path.stem.upper()
        payload.setdefault("source_file", str(path))
        out[symbol] = payload
    return out


# ---------------------------------------------------------------------------
# building the follow-up record (stage 2)
# ---------------------------------------------------------------------------
def _metric(doc: dict[str, Any], metric_id: str, index: int = -1) -> dict[str, Any] | None:
    rows = [r for r in doc["metrics"] if r["metric_id"] == metric_id]
    return rows[index] if rows else None


def _summary(doc: dict[str, Any]) -> dict[str, Any]:
    margin = _metric(doc, "operating_margin")
    dcf = _metric(doc, "diluted_fcf_per_share")
    fcf = _metric(doc, "free_cash_flow")
    conv = _metric(doc, "cash_conversion_3y")
    roic = _metric(doc, "roic")

    def value(rec):
        return None if rec is None else rec.get("value")

    def change(rec):
        return None if rec is None else rec.get("change_vs_prior")

    return {
        "fiscal_period": doc["fiscal_period"]["latest_label"],
        "period_end": doc["fiscal_period"]["latest_period_end"],
        "days": doc["fiscal_period"]["latest_days"],
        "is_53_week": doc["fiscal_period"]["latest_is_53_week"],
        "operating_margin": value(margin),
        "operating_margin_change": change(margin),
        "operating_margin_delta_pp": (
            margin.get("change_detail", {}).get("delta_pp") if margin and margin.get("change_detail") else None
        ),
        "diluted_fcf_per_share": value(dcf),
        "diluted_fcf_change": change(dcf),
        "diluted_fcf_delta_usd": (
            dcf.get("change_detail", {}).get("delta_usd") if dcf and dcf.get("change_detail") else None
        ),
        "free_cash_flow": value(fcf),
        "cash_conversion_3y": value(conv),
        "roic": value(roic),
        "roic_status": None if roic is None else roic.get("metric_status"),
        "screen_status": doc["screen_status"],
        "checks": {c["check_id"]: c["passed"] for c in doc["screen"]["checks"]},
    }


def _classify(branch: str, follow: dict[str, Any]) -> dict[str, Any]:
    """Was the B card's counter-scenario (the falsifiable alternative) borne out?"""
    margin_change = follow["operating_margin_change"]
    cash_change = follow["diluted_fcf_change"]

    if branch == "margin_down_cash_up":
        statement = ("주당 현금 증가는 재고 축소·운전자본 방출 등 일회성이라 이듬해 반복되지 않고, "
                     "마진은 가격 결정력 부재로 이어질 수 있다.")
        falsifier = ("다음 연차공시에서 희석주당 FCF가 다시 늘고 영업이익률이 유지되면 "
                     "이 반론은 약해진다.")
        cash_repeated = cash_change == config.CHANGE_IMPROVED
        result_code = "rejected" if cash_repeated else "supported"
        if cash_repeated and margin_change == config.CHANGE_IMPROVED:
            result_code = "rejected"
        result = {
            "supported": "반론 지지 — 주당 현금 증가는 반복되지 않았다(일회성 해석과 일치).",
            "rejected": "반론 기각 — 주당 현금이 이듬해에도 늘어 일회성 해석이 약해졌다.",
        }[result_code]
        parts = {"cash_repeated": cash_repeated, "margin_repeated": margin_change == config.CHANGE_IMPROVED}
    elif branch == "margin_up_cash_down":
        statement = ("마진 개선이 가격 결정력이 아니라 원가·인플레이션 효과나 비용 이연에서 온 것이라면 "
                     "다음 연도에 되돌려질 수 있다.")
        falsifier = ("다음 연차공시에서 영업이익률이 다시 개선되면 이 반론은 약해진다.")
        margin_repeated = margin_change == config.CHANGE_IMPROVED
        if margin_repeated:
            result_code = "rejected"
            result = "반론 기각 — 마진 개선이 이듬해에도 이어져 일시적 원가 효과로만 보기 어렵다."
        else:
            result_code = "supported"
            result = "반론 지지 — 마진 개선은 이듬해 되돌려졌다(일시적 요인 해석과 일치)."
        parts = {"cash_repeated": cash_change == config.CHANGE_IMPROVED,
                 "margin_repeated": margin_repeated}
    elif branch == "both_down":
        statement = "수익성과 주당 현금이 함께 나빠진 것이 사업의 질 훼손 신호일 수 있다."
        falsifier = "다음 연차공시에서 두 지표가 함께 개선되면 이 해석은 약해진다."
        both_improved = (margin_change == config.CHANGE_IMPROVED
                         and cash_change == config.CHANGE_IMPROVED)
        result_code = "rejected" if both_improved else "supported"
        result = ("반론 기각 — 두 지표가 함께 개선됐다." if both_improved
                  else "반론 지지 — 적어도 한 지표는 여전히 개선되지 않았다.")
        parts = {"cash_repeated": cash_change == config.CHANGE_IMPROVED,
                 "margin_repeated": margin_change == config.CHANGE_IMPROVED}
    else:  # both_up / missing_inputs — no counter-scenario was raised
        statement = "B 카드에서 별도 반론 시나리오를 세우지 않았다."
        falsifier = None
        result_code = "not_applicable"
        result = "해당 없음 — B 시점에 제기한 반론 시나리오가 없다."
        parts = {"cash_repeated": cash_change == config.CHANGE_IMPROVED,
                 "margin_repeated": margin_change == config.CHANGE_IMPROVED}

    return {
        "branch": branch,
        "statement": statement,
        "falsifier": falsifier,
        "result": result,
        "result_code": result_code,
        "components": parts,
    }


def build_outcomes(bundle: dict[str, Any], frozen_commit: str = FROZEN_COMMIT,
                   log=print) -> dict[str, Any]:
    """Follow-up documents + outcome records for every company in the bundle."""
    from . import replay          # local import: replay imports this module

    follow_docs: list[dict[str, Any]] = []
    records: dict[str, Any] = {}
    for ticker in replay._targets(bundle):
        log(f"[outcome] {ticker}: B 고정 판정과 후속 연차공시 비교")
        b_doc = replay._company_doc(bundle, ticker, config.OBSERVATION_DATES[1], None)
        follow_doc = replay._company_doc(bundle, ticker, config.FOLLOW_UP_OBSERVATION, None)
        follow_docs.append(follow_doc)

        follow = _summary(follow_doc)
        branch = report.counterargument_branch(b_doc)
        hypothesis = _classify(branch, follow)
        changed = b_doc["screen_status"] != follow_doc["screen_status"]

        record = outcome_template(
            symbol=ticker,
            candidate_as_of=b_doc["as_of"],
            candidate_label=b_doc["as_of_label"],
            accession=b_doc["accession"],
        )
        record["frozen_at"] = FROZEN_AT                        # when the verdict was frozen
        record["candidate_filing_accepted_at"] = b_doc["accepted_at"]
        record["frozen_commit"] = frozen_commit
        record["frozen_note"] = (
            "B 판정(파일·커밋 " + frozen_commit[:7] + ")을 먼저 고정한 뒤에 후속 공시를 열었다. "
            "이 레코드는 그 뒤에 작성됐고, B 판정 계산에는 어떤 값도 들어가지 않는다."
        )
        record["follow_up"] = {
            "as_of": follow_doc["as_of"],
            "label": follow_doc["as_of_label"],
            "trading_date": follow_doc["trading_date"],
            "accession": follow_doc["accession"],
            "form": follow_doc["form"],
            "filing_url": follow_doc["filing_url"],
            "primary_document_url": follow_doc["primary_document_url"],
            "accepted_at": follow_doc["accepted_at"],
            "fiscal_period": follow_doc["fiscal_period"]["latest_label"],
            "days_in_fiscal_year": follow["days"],
            "is_53_week": follow["is_53_week"],
        }
        record["observations"] = [{
            "kind": _FOLLOW_UP_KIND,
            "sort_order": 1,
            "period_end": follow["period_end"],
            "accession": follow_doc["accession"],
            "filing_url": follow_doc["filing_url"],
            "accepted_at": follow_doc["accepted_at"],
            "metrics": {
                "operating_margin": follow["operating_margin"],
                "operating_margin_change": follow["operating_margin_change"],
                "operating_margin_delta_pp": follow["operating_margin_delta_pp"],
                "diluted_fcf_per_share": follow["diluted_fcf_per_share"],
                "diluted_fcf_change": follow["diluted_fcf_change"],
                "diluted_fcf_delta_usd": follow["diluted_fcf_delta_usd"],
                "free_cash_flow": follow["free_cash_flow"],
                "cash_conversion_3y": follow["cash_conversion_3y"],
                "roic": follow["roic"],
                "roic_status": follow["roic_status"],
            },
            "screen_status_applying_frozen_rule": follow["screen_status"],
            "hypothesis_result": hypothesis["result_code"],
            "notes": _observation_notes(follow_doc, b_doc, hypothesis),
        }]
        record["hypothesis"] = hypothesis
        record["verdict"] = {
            "quant_status_b": b_doc["screen_status"],
            "quant_status_follow_up": follow_doc["screen_status"],
            "transition": "변화 없음" if not changed else f"{b_doc['screen_status']} → {follow_doc['screen_status']}",
            "changed": changed,
            "candidate_at_b": b_doc["screen_status"] == config.STATUS_CANDIDATE,
            "candidate_at_follow_up": follow_doc["screen_status"] == config.STATUS_CANDIDATE,
            "candidate_any_step": (b_doc["screen_status"] == config.STATUS_CANDIDATE
                                   or follow_doc["screen_status"] == config.STATUS_CANDIDATE),
        }
        record["limitations"].extend([
            "분기(10-Q) 자료는 번들에 없어, 후속 4개 분기를 포함하는 다음 연차공시(FY2024 10-K)로 "
            "대체 평가했다. 분기별 경로(어느 분기에 뒤집혔는지)는 확인하지 않았다.",
            "후속 판정은 동결된 규칙(" + config.RULE_VERSION + ")에 새 데이터만 넣은 결과다. "
            "규칙·임계치는 B 고정 이후 바꾸지 않았다.",
            "이 사후 평가 2건으로 규칙의 예측력을 입증하지 않는다. 표본은 2개 회사다.",
        ])
        records[ticker] = record
    return {
        "schema_version": OUTCOME_SCHEMA_VERSION,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "frozen_commit": frozen_commit,
        "frozen_rule_version": config.RULE_VERSION,
        "follow_up_observation": {
            "label": config.FOLLOW_UP_OBSERVATION.label,
            "as_of": config.FOLLOW_UP_OBSERVATION.as_of,
            "note": config.FOLLOW_UP_OBSERVATION.note,
        },
        "separation": (
            "outcome은 candidate/screen 판정과 분리된 레코드다. 이 파일을 지우거나 비워도 "
            "A·B 판정과 decisions 지문은 같다."
        ),
        "records": records,
        "documents": follow_docs,
    }


def _observation_notes(follow_doc: dict[str, Any], b_doc: dict[str, Any],
                       hypothesis: dict[str, Any]) -> list[str]:
    notes: list[str] = []
    follow = _summary(follow_doc)
    notes.append(
        f"{follow['fiscal_period']} 영업이익률 {follow['operating_margin'] * 100:,.2f}% "
        f"({follow['operating_margin_delta_pp']:+,.2f}pp), 희석주당 FCF "
        f"${follow['diluted_fcf_per_share']:,.2f} ({follow['diluted_fcf_delta_usd']:+,.2f})"
        if follow["operating_margin"] is not None and follow["diluted_fcf_per_share"] is not None
        else "후속 연도 핵심 지표가 결측"
    )
    if follow["is_53_week"]:
        notes.append(f"{follow['days']}일 회계연도(53주) — 52주 연도와 기간 길이가 달라 비교에 주의")
        if follow["diluted_fcf_per_share"] is not None:
            approx = follow["diluted_fcf_per_share"] * 52.0 / 53.0
            notes.append(
                f"53주 연도를 52주로 단순 환산하면 희석주당 FCF는 약 ${approx:,.2f} "
                f"(표시값 ${follow['diluted_fcf_per_share']:,.2f}의 52/53) — 근사치이며 공시값이 아니다"
            )
    if follow["roic_status"] == "보류":
        notes.append("후속 연도 ROIC는 자기자본 음수 등으로 보류")
    notes.append(
        "동결된 규칙을 후속 데이터에 그대로 적용한 결과: " + follow["screen_status"]
    )
    parts = hypothesis.get("components") or {}
    if (parts.get("cash_repeated") is not None
            and parts.get("margin_repeated") is not None):
        notes.append(
            "후속 연도 변화 방향 — 영업이익률 "
            + ("개선" if parts["margin_repeated"] else "개선 아님")
            + ", 희석주당 FCF "
            + ("개선" if parts["cash_repeated"] else "개선 아님")
        )
    return notes
