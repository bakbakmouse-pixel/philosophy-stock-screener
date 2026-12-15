"""v2 보조 지표용 XBRL 사실 추출 (research/methodology.md §6.3·§6.6·§6.10).

왜 별도 단계인가
----------------
stage-1/2 번들은 v1 지표에 필요한 태그만 추출했다. v2 보조 지표(GP/A, Owner
Earnings 구간)는 총이익(GrossProfit 또는 매출−매출원가), 총자산(Assets),
감가상각비(D&A)가 더 필요하다. v2.0.1 현금 기준 주주환원율은 현금흐름표의
배당·자사주 태그(PaymentsOfDividendsCommonStock, PaymentsForRepurchaseOfCommonStock)가
더 필요하다. 이 모듈은 **v1 번들을 다시 만들지 않고** 그 계열만 원공시 XBRL
인스턴스에서 추가로 떼어 내어 번들에 덧붙인다.

동결 원칙
---------
* 기존 태그·값·순서는 건드리지 않는다(추가만 한다). 그래서 v1 판정과
  decisions.json 지문이 그대로 유지된다(test_v2_philosophy.py ⑤).
* 번들에 남는 흔적: 각 filing entry의 ``v2_supplement``(추출 시각·API·태그·
  ``additions`` 이력)와 ``facts``에 추가된 태그뿐이다.

네트워크
--------
``python -m screen.cli v2-facts``만 인터넷을 쓴다(SEC EDGAR). 추출 결과는
``data/bundle/raw_filings/<accession>.v2.json``에 캐시되므로, 그 뒤 재생은
인터넷 없이 번들만으로 같은 값을 낸다. ``--logicals``를 주면 그 항목의 태그만
추가 추출하며, 이미 있는 캐시 사실은 지우지 않는다.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Iterable

from . import config, edgar_source

# v2 보조 지표가 쓰는 logical 이름 (config.CONCEPTS의 태그 목록을 그대로 따른다)
V2_LOGICAL: tuple[str, ...] = (
    "gross_profit",
    "cost_of_revenue",
    "total_assets",
    "depreciation_amortization",
)

# v2.0.1 현금 기준 주주환원(배당·자사주)용 logical. 기존 캐시·번들에는 없던 태그라
# `v2-facts --logicals dividends_paid,share_repurchase`로 따로 채운다.
V2_CASH_RETURN_LOGICAL: tuple[str, ...] = (
    "dividends_paid",
    "share_repurchase",
)

SUPPLEMENT_API = "Filing.xbrl().facts.get_facts_by_concept (exact concept match)"
SUPPLEMENT_SOURCE = "SEC EDGAR 원공시 XBRL 인스턴스 (edgartools 6.6.0, undimensioned)"


def _exact(df, tag: str):
    """get_facts_by_concept는 접두 일치(Assets → AssetsCurrent)도 돌려준다.

    분자·분모가 섞이지 않도록 concept가 정확히 같은 행만 남긴다.
    """
    if "concept" not in getattr(df, "columns", []):
        return df
    return df[df["concept"].astype(str).str.replace("us-gaap:", "", regex=False) == tag]


def _fetch_tags(meta: dict[str, Any], tags: list[str]) -> dict[str, list[dict[str, Any]]]:
    """지정한 태그만 원공시 XBRL 인스턴스에서 뗀다(네트워크)."""
    from edgar import Company, set_identity

    set_identity(edgar_source.identity())
    company = Company(str(meta["cik"]))
    filing = company.get_filings(form=meta.get("form") or config.PRIMARY_FORM,
                                 accession_number=meta["accession"]).latest()
    if filing is None:
        raise edgar_source.FilingFetchError(f"accession {meta['accession']} not found")
    xb = filing.xbrl()
    if xb is None:
        raise edgar_source.FilingFetchError(f"no XBRL for {meta['accession']}")

    facts: dict[str, list[dict[str, Any]]] = {}
    for tag in tags:
        try:
            df = xb.facts.get_facts_by_concept(f"us-gaap:{tag}")
        except Exception:
            continue
        if df is None or len(df) == 0:
            continue
        df = _exact(df, tag)
        if df is None or len(df) == 0:
            continue
        rows = edgar_source._fact_rows(df, tag)
        if rows:
            facts[tag] = rows
    return facts


def _logical_tags(logicals: Iterable[str]) -> list[str]:
    tags: list[str] = []
    for logical in logicals:
        for tag in config.CONCEPTS[logical]:
            if tag not in tags:
                tags.append(tag)
    return tags


def extract_supplement(meta: dict[str, Any], cache_dir: Path | None = None,
                       force: bool = False,
                       logicals: Iterable[str] | None = None) -> dict[str, Any]:
    """한 공시에서 v2 태그만 추출한다(캐시가 있으면 그대로 쓴다).

    ``logicals``를 주면 그 logical의 태그만 받고, 이미 있는 캐시 사실은 덮어쓰지 않고
    **덧붙인다**(v2.0.1 주주환원 태그처럼 나중에 추가된 항목용).
    """
    accession = meta["accession"]
    logicals = tuple(logicals) if logicals is not None else V2_LOGICAL
    requested = _logical_tags(logicals)
    cached_payload: dict[str, Any] | None = None
    if cache_dir is not None and not force:
        cached = cache_dir / f"{accession}.v2.json"
        if cached.exists():
            cached_payload = json.loads(cached.read_text(encoding="utf-8"))
            if _logicals_satisfied(cached_payload.get("facts", {}), logicals):
                return cached_payload

    facts = _fetch_tags(meta, requested)

    if cached_payload is not None:
        # 추가 추출: 기존 사실·메타는 그대로 두고 새 태그만 덧붙인다.
        payload = cached_payload
        new_tags = sorted(t for t in facts if t not in payload.setdefault("facts", {}))
        for tag in new_tags:
            payload["facts"][tag] = facts[tag]
        info = payload.setdefault("v2_supplement", {})
        if new_tags:
            info["version"] = config.V2_SUPPLEMENT_VERSION
            info["extracted_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            info["found_tags"] = sorted(payload.get("facts", {}))
            info["requested_tags"] = list(dict.fromkeys((info.get("requested_tags") or []) + requested))
            info["additions"] = _dedupe_additions((info.get("additions") or []) + [{
                "logicals": list(logicals),
                "tags": new_tags,
                "extracted_at": info["extracted_at"],
            }])
    else:
        payload = {
            "filing": meta,
            "facts": facts,
            "v2_supplement": {
                "version": config.V2_SUPPLEMENT_VERSION,
                "extracted_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "source": SUPPLEMENT_SOURCE,
                "api": SUPPLEMENT_API,
                "requested_tags": requested,
                "found_tags": sorted(facts),
                "dimensioned_facts_excluded": True,
            },
        }
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{accession}.v2.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    return payload


def extract_all(bundle: dict[str, Any], cache_dir: Path | None = None,
                force: bool = False, log=print,
                logicals: Iterable[str] | None = None) -> dict[str, Any]:
    """번들에 들어 있는 모든 공시의 v2 보조 사실을 캐시에 채운다."""
    summary: dict[str, Any] = {}
    for ticker, company in bundle.get("companies", {}).items():
        for entry in company.get("filings", []):
            meta = entry.get("filing", entry)
            payload = extract_supplement(meta, cache_dir=cache_dir, force=force,
                                         logicals=logicals)
            summary[meta["accession"]] = {
                "ticker": ticker,
                "tags": sorted(payload["facts"]),
            }
            log(f"[v2-facts] {ticker} {meta['accession']}: {sorted(payload['facts'])}")
    return summary


def _logicals_satisfied(facts: dict[str, list[dict[str, Any]]],
                        logicals: Iterable[str]) -> bool:
    """logical마다 대체 태그 중 하나라도 캐시에 있으면 충족으로 본다.

    대체 태그 전체를 요구하면 실제 공시에 없는 2순위 태그 때문에 캐시를 매번
    무시하고 다시 받게 된다.
    """
    return all(any(tag in facts for tag in config.CONCEPTS[logical]) for logical in logicals)


def _dedupe_additions(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """같은 logical·태그 조합의 추가 기록은 처음 것만 남긴다."""
    seen: set[tuple] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        key = (tuple(item.get("logicals") or []), tuple(item.get("tags") or []))
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def merge_into_bundle(bundle: dict[str, Any], cache_dir: Path,
                      log=print) -> dict[str, Any]:
    """캐시된 v2 보조 사실을 번들에 **추가**한다(기존 키는 덮어쓰지 않는다)."""
    added: dict[str, list[str]] = {}
    for ticker, company in bundle.get("companies", {}).items():
        for entry in company.get("filings", []):
            meta = entry.get("filing", entry)
            path = cache_dir / f"{meta['accession']}.v2.json"
            if not path.exists():
                raise FileNotFoundError(
                    f"v2 보조 사실 캐시 없음: {path} — `python -m screen.cli v2-facts` 먼저 실행"
                )
            payload = json.loads(path.read_text(encoding="utf-8"))
            facts = entry.setdefault("facts", {})
            for tag, rows in payload.get("facts", {}).items():
                if tag in facts:
                    continue                      # v1이 이미 쓰는 태그는 건드리지 않는다
                facts[tag] = rows
                added.setdefault(meta["accession"], []).append(tag)
            meta_info = payload.get("v2_supplement", {})
            previous = (entry.get("v2_supplement") or {}).get("tags_added") or []
            previous_additions = (entry.get("v2_supplement") or {}).get("additions") or []
            entry["v2_supplement"] = {
                "version": meta_info.get("version", config.V2_SUPPLEMENT_VERSION),
                "extracted_at": meta_info.get("extracted_at"),
                "source": meta_info.get("source", SUPPLEMENT_SOURCE),
                "api": meta_info.get("api", SUPPLEMENT_API),
                # 이전에 붙인 태그 기록을 지우지 않는다(v2.0.1 추가 추출분 누적).
                "tags_added": sorted(set(previous) | set(added.get(meta["accession"], []))),
                # 어떤 logical을 언제 추가했는지 남긴다(태그별 출처 추적).
                "additions": _dedupe_additions(previous_additions + [
                    {"logicals": a.get("logicals"), "tags": a.get("tags"),
                     "extracted_at": a.get("extracted_at")}
                    for a in meta_info.get("additions") or []
                ]),
            }
            log(f"[v2-facts] {ticker} {meta['accession']}: +{entry['v2_supplement']['tags_added']}")
    return added


def write_bundle(bundle: dict[str, Any], path: Path) -> None:
    """번들 파일을 build_bundle과 같은 형식(indent=1, UTF-8)으로 쓴다."""
    path.write_text(json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8")


def supplement_index(bundle: dict[str, Any]) -> dict[str, Any]:
    """산출물에 남길 추출 출처 요약(어떤 태그를 어디서 떼어 냈는지)."""
    out: dict[str, Any] = {}
    for ticker, company in bundle.get("companies", {}).items():
        for entry in company.get("filings", []):
            meta = entry.get("filing", entry)
            info = entry.get("v2_supplement")
            if not info:
                continue
            out[f"{ticker}:{meta['accession']}"] = {
                "tags": info.get("tags_added") or [],
                "source": info.get("source"),
                "extracted_at": info.get("extracted_at"),
            }
    return out


def is_supplemented(entry: dict[str, Any]) -> bool:
    facts = entry.get("facts", {})
    return any(
        tag in facts
        for logical in ("gross_profit", "total_assets", "depreciation_amortization")
        for tag in config.CONCEPTS[logical]
    )


def missing_tags(entries: Iterable[dict[str, Any]]) -> list[str]:
    """v2 지표를 계산할 수 없는 공시의 accession 목록(진단용)."""
    return [e.get("filing", e).get("accession") for e in entries if not is_supplemented(e)]
