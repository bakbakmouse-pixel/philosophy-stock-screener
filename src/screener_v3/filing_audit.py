"""Optional, read-only comparisons against the filings actually used by an analysis."""
from datetime import date
import re

from . import sec_xbrl


def usd(value):
    if type(value) in (int, float) and 0 <= value < 2**53 and int(value) == value:
        return int(value)
    return None


def source(row, cutoff):
    accn, form, period, filed = (row.get(name) for name in ("accn", "form", "period_end", "filed"))
    if not isinstance(accn, str) or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accn):
        return None
    if form not in ("10-K", "10-Q"):
        return None
    try:
        if date.fromisoformat(period).isoformat() != period or date.fromisoformat(filed).isoformat() != filed:
            return None
    except (ValueError, TypeError):
        return None
    if filed < period or (cutoff and filed > cutoff):
        return None
    return accn, form, period, filed


def compare(analysis, cutoff=None):
    cik = str(analysis.get("cik", "")).lstrip("0")
    metrics = (analysis.get("evidence") or {}).get("metrics") or {}
    cash_item = metrics.get("cash") or {}
    bs = (analysis.get("financials") or {}).get("latest_bs") or {}
    fields = bs.get("fields") or {}
    documents = {}
    output = []

    def get_doc(key):
        if key not in documents:
            try:
                old_ids = (analysis.get("registrant_succession") or {}).get("filing_ciks") or {}
                filing_cik = str(old_ids.get(key[0], cik))
                documents[key] = sec_xbrl.read_filing(filing_cik, *key)
            except Exception:
                # Do not reveal server contact details or fabricate a fallback.
                documents[key] = None
        return documents[key]

    def result(label, expected, key, field, wanted_facts, reason):
        item = {"label": label, "status": "unverified", "analysis_usd": expected,
                "filing_usd": None, "period": None, "form": None, "accession": None,
                "filing_index": None, "reason": reason}
        output.append(item)
        if not key or expected is None:
            return
        item.update(accession=key[0], form=key[1], period=key[2])
        doc = get_doc(key)
        if doc is None:
            item["reason"] = "SEC 접속·공시 식별 또는 XBRL 해석에 실패했습니다. 다른 공시로 대체하지 않았습니다."
            return
        observed = doc["results"][field]
        item["filing_index"] = doc["filing_index"]
        if "usd" not in observed:
            item["reason"] = "원공시에서 해당 기준일의 연결 USD 항목을 확정하지 못했습니다."
            return
        found = {fact["tag"].split(":")[-1]: fact["usd"] for fact in observed["facts"]}
        if set(wanted_facts) != set(found):
            item["reason"] = "원공시와 프로그램이 사용한 항목의 정의(태그)가 다릅니다."
            return
        same = found == wanted_facts
        item.update(filing_usd=observed["usd"], status="match" if same else "mismatch",
                    reason=None if same else "금액 또는 구성 항목이 일치하지 않습니다.")

    cash = usd(cash_item.get("value"))
    cash_key = source({**cash_item, "period_end": cash_item.get("period")}, cutoff)
    basis = cash_item.get("source_basis")
    cash_tag = sec_xbrl.CASH
    lineage = cash_item.get("source_lineage") or []
    same_cash_source = bool(cash_key and cash_item.get("tag") == cash_tag and lineage
                            and all(source(row, cutoff) == cash_key for row in lineage))
    if same_cash_source and basis == "latest_balance_sheet_snapshot":
        row = fields.get("cash") or {}
        same_cash_source = (
            source(row, cutoff) == cash_key and usd(row.get("value")) == cash
            and row.get("tag") == cash_tag and row.get("snapshot_status") != "stale"
            and bs.get("as_of") == cash_key[2] and bs.get("form") == cash_key[1]
        )
    elif same_cash_source and basis in {"annual_fiscal_year_end_fallback", "latest_fiscal_year_end"}:
        rows = (analysis.get("financials") or {}).get("years") or []
        same_cash_source = cash_key[1] == "10-K" and any(
            y.get("period_end") == cash_key[2] and usd(y.get("cash")) == cash
            and (y.get("cash__accn"), y.get("cash__form"), y.get("cash__period_end")) == cash_key[:3]
            for y in rows
        )
    else:
        same_cash_source = False
    result("현금 및 현금성자산", cash, cash_key if same_cash_source else None,
           "cash", {cash_tag: cash}, "채택한 현금 공시의 접수번호·서식·기간을 확정할 수 없습니다.")

    names = ("long_term_debt_current", "long_term_debt_noncurrent")
    current, noncurrent = (fields.get(name) or {} for name in names)
    parts = (usd(current.get("value")), usd(noncurrent.get("value")))
    tags = (current.get("tag"), noncurrent.get("tag"))
    debt = usd(bs.get("long_term_debt"))
    debt_key = source(current, cutoff)
    same_debt_source = (
        debt_key and debt_key == source(noncurrent, cutoff)
        and bs.get("as_of") == debt_key[2] and bs.get("form") == debt_key[1]
        and all(name in (bs.get("debt_components_used") or []) for name in names)
        and not bs.get("debt_base_is_total")
        and all(row.get("snapshot_status") != "stale" for row in (current, noncurrent))
        and tags in sec_xbrl.DEBT_PAIRS and None not in parts and sum(parts) == debt
    )
    result("장기차입금(유동+비유동)", debt, debt_key if same_debt_source else None,
           "long_term_debt_current_plus_noncurrent", dict(zip(tags, parts)),
           "공시 하나에서 채택된 유동·비유동 장기차입금 두 항목을 확정할 수 없습니다.")
    return output
