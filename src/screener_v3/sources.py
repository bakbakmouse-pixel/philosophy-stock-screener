"""SEC 공시 원문 인용 보존 — `Source` (계약 §16).

무엇을 하는가
-------------
웹 검색 요약이나 2차 기사가 아니라 **SEC EDGAR 공식 `submissions` API** 로 10-K/10-Q 목록을 받고,
그 공시의 **원문 HTML**(primary document)을 받아 텍스트를 정제 추출한 뒤, 핵심 섹션
(10-K `Item 7` MD&A · `Item 1A` 위험 요인 · `Item 8` 재무제표 / 10-Q `Item 2` MD&A ·
`Item 1` 재무제표 · 재무 주석)에서 **원문 그대로의 발췌(verbatim excerpt, 300~600자 목표)** 를
잘라 인용 객체로 남긴다.

원칙
----
* **가짜 인용 금지**: 공시를 못 받거나 섹션을 못 찾으면 ``excerpt = null``,
  ``status = "NOT_EVALUABLE"`` 이다. 요약·의역·생성으로 빈 자리를 채우지 않는다.
* 발췌는 정제된 문서 텍스트에서 **그대로 잘라낸 부분 문자열**이다. ``char_offset`` 은 그
  텍스트 안의 위치이고, 생성 시점에 ``text[offset:offset+len(excerpt)] == excerpt`` 를 실제로
  검사해 ``verification.offset_matches`` 에 남긴다(검사를 통과해야 ``verified``).
* SEC 정책: 요청마다 ``User-Agent``(식별 가능한 연락처)와 **초당 8요청 이하** 스로틀을 지킨다
  (``edgar.http_get_bytes`` 가 단일 창구).
* ``as_of``(YYYY-MM-DD) 를 주면 ``filingDate <= as_of`` 인 공시만 후보로 쓴다(미래 공시 누수 차단).
* 받은 원문은 ``data/v3/cache/sources/`` 에 캐시한다(공시 내용은 바뀌지 않으므로 영구 보관,
  재배포 대상 아님 — ``.gitignore``).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from . import config, edgar, freshness

CENTRAL = dt.timezone.utc

SOURCE_STATUS_VERIFIED = "verified"
SOURCE_STATUS_NOT_EVALUABLE = "NOT_EVALUABLE"

STATUS_OK = "ok"
STATUS_CACHED = "cached"
STATUS_STALE_CACHE = "stale_cache"
STATUS_ERROR = "error"

MAJOR_FORMS = ("10-K", "10-Q")
_MAJOR_FORM_SET = set(MAJOR_FORMS)

# 정제 시 공백으로 바꾸는 유니코드 공백(좁은 줄바꿈 없는 공백 포함).
_UNICODE_SPACES = re.compile("[\u00a0\u2000-\u200b\u202f\u205f\u3000]")
_BLOCK_SPLIT = re.compile(r"(?i)</(?:p|div|tr|td|th|h[1-6]|li|table|section|article)>")
_SCRIPT_STYLE = re.compile(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>")
_COMMENT = re.compile(r"(?s)<!--.*?-->")
_TAG = re.compile(r"(?s)<[^>]+>")
_INLINE_SPACE = re.compile(r"[ \t\r\f\v]+")

# 문단 시작이 "Item 7." 처럼 실제 항목 제목인 블록만 후보로 삼는다(목차는 "Item 7." 만 있는
# 짧은 블록, 본문 중 "… see Item 7. Management's …" 같은 상호참조는 문단 안쪽이라 걸러진다).
_ITEM_HEADING = re.compile(r"^item\s+(\d+[a-z]?)\s*[\.\:\-–—]\s*(?P<rest>.*)$", re.I)
_NOTE_HEADING = re.compile(r"^note\s+(\d+)\s*[\.\:\-–—]\s*(?P<rest>.*)$", re.I)
_SENTENCE_END = re.compile(r"[\.\!\?][\"”’\)\]]?\s")
_PAGE_NOISE = re.compile(r"^(?:table of contents|fiscal \d{4} form 10-[kq]|[ivx]+|\d{1,3})$", re.I)
# 본문 제목으로 인정할 최소 뒤속 본문 길이(자). 목차 행은 다음 항목 제목이 촘촘하여(≈20~120자)
# 이보다 작다. 값은 "인용으로 인정하는 최소 발췌 길이"(SOURCE_EXCERPT_ACCEPT_CHARS)와 같게 두어,
# 본문이 그보다 짧은 섹션(예: "위험요인 변동 없음" 한 문단)은 인용하지 않고 NOT_EVALUABLE 로 남긴다.
MIN_BODY_RUN_CHARS = 150


@dataclass(frozen=True)
class SectionSpec:
    """공시 원문에서 찾을 섹션 정의(항목 번호 + 제목 키워드)."""

    key: str
    label: str
    forms: tuple[str, ...]
    title_pattern: str
    item: str | None = None      # "7" / "1A" / "2" … (None 이면 재무 주석)
    note: bool = False
    priority: int = 9

    def matches_form(self, form: str) -> bool:
        return form in self.forms


SECTION_SPECS: tuple[SectionSpec, ...] = (
    SectionSpec("ITEM_7_MDA", "Item 7. 경영진 논의 및 분석(MD&A)", ("10-K",),
                r"management[’'`]?s\s+discussion", item="7", priority=1),
    SectionSpec("ITEM_2_MDA", "Item 2. 경영진 논의 및 분석(10-Q MD&A)", ("10-Q",),
                r"management[’'`]?s\s+discussion", item="2", priority=1),
    SectionSpec("ITEM_1A_RISK_FACTORS", "Item 1A. 위험 요인(Risk Factors)", ("10-K", "10-Q"),
                r"risk\s+factors", item="1A", priority=2),
    SectionSpec("ITEM_8_FINANCIAL_STATEMENTS", "Item 8. 재무제표 및 보충 정보(10-K)", ("10-K",),
                r"financial\s+statements", item="8", priority=3),
    SectionSpec("ITEM_1_FINANCIAL_STATEMENTS", "Item 1. 재무제표(10-Q)", ("10-Q",),
                r"financial\s+statements", item="1", priority=4),
    SectionSpec("ITEM_7A_MARKET_RISK", "Item 7A. 시장 위험에 대한 정량·정성 공시", ("10-K",),
                r"quantitative\s+and\s+qualitative\s+disclosures\s+about\s+market\s+risk",
                item="7A", priority=5),
    SectionSpec("NOTE_1_ACCOUNTING_POLICIES", "재무 주석 1. 회계정책", ("10-K", "10-Q"),
                r"(summary\s+of\s+)?significant\s+accounting\s+policies", note=True, priority=6),
)

def now_iso() -> str:
    return dt.datetime.now(CENTRAL).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# 캐시 경로
# ---------------------------------------------------------------------------
def _cache_dir() -> Path:
    return Path(config.SOURCES_CACHE_DIR)


def _filings_dir() -> Path:
    return Path(config.SOURCES_FILINGS_DIR)


def _submissions_cache_path(cik: int) -> Path:
    return _cache_dir() / f"submissions_CIK{cik:010d}.json"


def _filing_text_path(accession: str) -> Path:
    return _filings_dir() / f"{_safe(accession)}.txt"


def _filing_html_path(accession: str) -> Path:
    return _filings_dir() / f"{_safe(accession)}.htm"


def _text_meta_path(accession: str) -> Path:
    return _filings_dir() / f"{_safe(accession)}.txt.meta.json"


def _citations_cache_path(accession: str) -> Path:
    return _filings_dir() / f"{_safe(accession)}.citations.json"


def _safe(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(value))


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 깨진 캐시는 없는 것으로 본다
        return None


def _write_json(path: Path, payload: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:  # noqa: BLE001 - 캐시 쓰기 실패는 응답을 막지 않는다
        pass


# ---------------------------------------------------------------------------
# 1) submissions API — 공시 목록
# ---------------------------------------------------------------------------
def _submissions_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """submissions JSON → 최근 공시 목록(최신순). ``files`` 로 나뉜 과거분은 쓰지 않는다."""
    recent = ((payload.get("filings") or {}).get("recent") or {})
    forms = recent.get("form") or []
    rows: list[dict[str, Any]] = []
    for index in range(len(forms)):
        rows.append({
            "form": recent.get("form", [None] * len(forms))[index],
            "filing_date": recent.get("filingDate", [None] * len(forms))[index],
            "report_date": recent.get("reportDate", [None] * len(forms))[index],
            "accession": recent.get("accessionNumber", [None] * len(forms))[index],
            "primary_document": recent.get("primaryDocument", [None] * len(forms))[index],
            "primary_doc_description": recent.get("primaryDocDescription", [None] * len(forms))[index],
            "items": recent.get("items", [None] * len(forms))[index],
        })
    rows.sort(key=lambda r: (r.get("filing_date") or "", r.get("accession") or ""), reverse=True)
    return rows


def load_submissions(cik: int, *, refresh: bool = False,
                     allow_network: bool = True) -> tuple[dict[str, Any], dict[str, Any]]:
    """CIK → submissions JSON. 반환: (payload, status). 실패면 payload = {}.

    ``allow_network=False`` 면 디스크 캐시만 쓴다(분석 응답의 경량 요약용 — 화면 스캔 50종목이
    공시 목록을 50번 받아오지 않게 하기 위해서다).
    """
    path = _submissions_cache_path(cik)
    observed_at = now_iso()
    cached = _read_json(path)
    cached_at = None
    if isinstance(cached, dict) and cached.get("_fetched_at"):
        cached_at = cached["_fetched_at"]
    age_ok = False
    if cached_at:
        try:
            age_ok = (dt.datetime.now(CENTRAL)
                      - dt.datetime.fromisoformat(cached_at)).total_seconds() < config.TTL_SUBMISSIONS
        except ValueError:
            age_ok = False
    source_url = config.SEC_SUBMISSIONS_URL.format(cik=cik)
    if isinstance(cached, dict) and cached.get("_payload") and age_ok and not refresh:
        return cached["_payload"], {"api_status": STATUS_CACHED, "source_url": source_url,
                                    "fetched_at": cached_at, "observed_at": observed_at,
                                    "error": None}
    if not allow_network:
        if isinstance(cached, dict) and cached.get("_payload"):
            return cached["_payload"], {"api_status": STATUS_STALE_CACHE, "source_url": source_url,
                                        "fetched_at": cached_at, "observed_at": observed_at,
                                        "error": "cached_only"}
        return {}, {"api_status": STATUS_ERROR, "source_url": source_url, "fetched_at": None,
                    "observed_at": observed_at, "error": "cached_only: no submissions cache"}

    try:
        payload = json.loads(edgar.http_get_bytes(source_url).decode("utf-8", "replace"))
        if not isinstance(payload, dict):
            raise edgar.SecError("submissions payload is not an object")
    except edgar.SecError as exc:
        if isinstance(cached, dict) and cached.get("_payload"):
            return cached["_payload"], {"api_status": STATUS_STALE_CACHE, "source_url": source_url,
                                        "fetched_at": cached_at, "observed_at": observed_at,
                                        "error": str(exc)}
        return {}, {"api_status": STATUS_ERROR, "source_url": source_url, "fetched_at": None,
                    "observed_at": observed_at, "error": str(exc)}
    _write_json(path, {"_fetched_at": observed_at, "_payload": payload})
    return payload, {"api_status": STATUS_OK, "source_url": source_url,
                     "fetched_at": observed_at, "observed_at": observed_at, "error": None}


def major_filings(rows: Iterable[dict[str, Any]], *, as_of: str | None = None) -> list[dict[str, Any]]:
    """10-K/10-Q 만, ``filingDate <= as_of`` 필터를 적용해 최신순으로."""
    out = []
    for row in rows:
        if row.get("form") not in _MAJOR_FORM_SET:
            continue
        filed = row.get("filing_date")
        if not filed:
            continue
        if as_of and filed > as_of:
            continue
        out.append(row)
    return out


def latest_major_filings(rows: Iterable[dict[str, Any]], *,
                         as_of: str | None = None) -> dict[str, Any]:
    """가장 최근 10-K, 가장 최근 10-Q 한 건씩."""
    majors = major_filings(rows, as_of=as_of)
    latest_10k = next((r for r in majors if r["form"] == "10-K"), None)
    latest_10q = next((r for r in majors if r["form"] == "10-Q"), None)
    return {"latest_10k": latest_10k, "latest_10q": latest_10q}


def filing_urls(cik: int, row: dict[str, Any]) -> dict[str, Any]:
    """공시 한 건의 접수번호·원문 URL. submissions 원본 키(``accessionNumber``)도 받아준다."""
    accession = row.get("accession") or row.get("accessionNumber") or ""
    nodash = accession.replace("-", "")
    document = row.get("primary_document") or row.get("primaryDocument") or ""
    return {
        "accession": accession,
        "sec_url": (config.SEC_ARCHIVE_DOC_URL.format(cik=cik, accession_nodash=nodash,
                                                     document=document) if document else None),
        "filing_index_url": config.SEC_FILING_INDEX_URL.format(cik=cik, accession_nodash=nodash,
                                                              accession=accession),
        "primary_document": document or None,
    }


# ---------------------------------------------------------------------------
# 2) 원문 HTML → 정제 텍스트(문단 블록)
# ---------------------------------------------------------------------------
def clean_fragment(fragment: str) -> str:
    """HTML 조각 → 사람이 읽는 텍스트(태그 제거·엔티티 해제·공백 정규화).

    **문자 자체는 바꾸지 않는다**: 유니코드 공백을 보통 공백으로 바꾸고 연속 공백을 하나로
    줄이는 것까지가 정제이고, 단어·문장·숫자는 그대로 둔다(발췌가 원문 인용이어야 하므로).
    """
    text = _SCRIPT_STYLE.sub(" ", fragment)
    text = _COMMENT.sub(" ", text)
    text = _TAG.sub(" ", text)
    text = html.unescape(text)
    text = _UNICODE_SPACES.sub(" ", text)
    text = _INLINE_SPACE.sub(" ", text)
    return text.strip()


def html_to_blocks(raw_html: str) -> list[str]:
    """공시 HTML → 줄 단위 블록 목록(빈 줄 제외).

    블록 경계(``</div>``·``</p>``·``</td>`` …)로 나누고, 블록 안의 줄바꿈도 별도 블록으로 쪼갭니다.
    금융 프린터 문서는 ``<div>Item 7 - Management’s Discussion …</div>`` 처럼 제목이 혼자 한 줄인
    경우도 있고, 페이지 헤더와 같은 블록에 붙는 경우도 있어 줄 단위가 제목 탐색에 안전합니다.
    문서 텍스트는 이 줄들을 ``\n`` 으로 이어 만들고, 발췌·``char_offset`` 도 그 텍스트 기준입니다.
    """
    blocks: list[str] = []
    for fragment in _BLOCK_SPLIT.split(raw_html):
        text = clean_fragment(fragment)
        if not text:
            continue
        for line in text.split("\n"):
            stripped = line.strip()
            if stripped:
                blocks.append(stripped)
    return blocks


def blocks_to_text(blocks: list[str]) -> str:
    """블록들을 줄바꿈으로 이어 문서 텍스트를 만든다(``char_offset`` 의 기준 문자열)."""
    return "\n".join(blocks)


def text_normalization_note() -> str:
    return ("HTML 태그·스크립트 제거, HTML 엔티티 해제, 유니코드 공백을 보통 공백으로 바꾸고 "
            "연속 공백을 1개로 축약(문단은 줄바꿈 1개). 단어·숫자·문장은 바꾸지 않는다")


def extract_document(raw_html: str) -> dict[str, Any]:
    """HTML → {blocks, text, block_offsets} (한 번만 계산하고 캐시한다)."""
    blocks = html_to_blocks(raw_html)
    offsets: list[int] = []
    cursor = 0
    for block in blocks:
        offsets.append(cursor)
        cursor += len(block) + 1  # 줄바꿈
    text = blocks_to_text(blocks)
    return {"blocks": blocks, "text": text, "block_offsets": offsets}


# ---------------------------------------------------------------------------
# 3) 섹션 탐색 · 발췌
# ---------------------------------------------------------------------------
def _heading_match(block: str) -> tuple[str, re.Match[str]] | None:
    item = _ITEM_HEADING.match(block)
    if item:
        return "item", item
    note = _NOTE_HEADING.match(block)
    if note:
        return "note", note
    return None


def _section_end(blocks: list[str], index: int, offsets: list[int],
                 text_length: int) -> int:
    """이 제목 다음에 오는 **다음 항목/주석 제목의 위치**(없으면 문서 끝)."""
    for probe in range(index + 1, len(blocks)):
        if _heading_match(blocks[probe]):
            return offsets[probe]
    return text_length


def _body_run_length(blocks: list[str], index: int, offsets: list[int],
                     text_length: int) -> int:
    """이 블록을 제목으로 봤을 때 뒤따르는 본문 길이(다음 항목/주석 제목 전까지).

    목차 블록("Item 7." 만 있는 블록)은 다음 블록이 곧 다른 항목 제목이라 길이가 0에 가깝고,
    실제 본문 제목 블록은 수천~수만 자가 뒤따른다. 이 값이 가장 큰 후보를 본문 제목으로 쓴다.
    """
    following = _section_end(blocks, index, offsets, text_length)
    return max(0, following - offsets[index])


def _title_matches(spec: SectionSpec, match: re.Match[str], blocks: list[str],
                   index: int) -> bool:
    rest = match.group("rest") or ""
    pattern = re.compile(spec.title_pattern, re.I)
    if pattern.search(rest):
        return True
    if rest.strip():
        return False
    # 제목이 다음 블록에 있는 레이아웃(항목 번호만 한 줄)도 허용한다.
    lookahead = " ".join(blocks[index + 1:index + 3])[:200]
    return bool(pattern.search(lookahead))


def find_section(document: dict[str, Any], spec: SectionSpec) -> dict[str, Any] | None:
    """문서에서 spec 에 해당하는 **본문 제목**을 찾는다(없으면 None).

    목차 행(``Item 7.`` + 제목 + 페이지 번호)이나 본문 중 상호참조("… see Item 7.")를 피하려고,
    ① 제목 후보는 뒤에 본문이 ``MIN_BODY_RUN_CHARS`` 자 이상 이어지는 것만 쓰고
    ② 그 중 가장 긴 본문이 뒤따르는 후보를 고른다(실제 본문 제목).
    """
    blocks, offsets, text = document["blocks"], document["block_offsets"], document["text"]
    best: dict[str, Any] | None = None
    for index, block in enumerate(blocks):
        found = _heading_match(block)
        if not found:
            continue
        kind, match = found
        if spec.note != (kind == "note"):
            continue
        if not spec.note and spec.item and match.group(1).upper() != spec.item.upper():
            continue
        if not _title_matches(spec, match, blocks, index):
            continue
        run = _body_run_length(blocks, index, offsets, len(text))
        if run < MIN_BODY_RUN_CHARS:
            continue
        candidate = {"block_index": index, "heading": block, "kind": kind,
                     "match": match, "body_run": run,
                     "section_end": _section_end(blocks, index, offsets, len(text))}
        if best is None or run > best["body_run"]:
            best = candidate
    return best


def _skip_noise(blocks: list[str], index: int, offsets: list[int],
                text: str) -> int | None:
    """페이지 머리글·꼬리글 같은 잡음 블록을 건너뛰고 본문이 시작하는 위치를 찾는다.

    표(재무제표·주석)는 줄마다 짧은 셀이 오므로 길이 기준을 너무 높이면 본문을 놓친다.
    그래서 ① 80자 이상 줄 → ② 30자 이상 줄 순으로 찾고, 페이지 번호·'Table of Contents' 같은
    잡음과 다른 항목 제목은 건너뛴다.
    """
    for min_len, span in ((80, 6), (30, 10)):
        for probe in range(index, min(index + span, len(blocks))):
            block = blocks[probe]
            if len(block) >= min_len and not _heading_match(block) and not _PAGE_NOISE.match(block):
                return offsets[probe]
    return None


def _body_start(document: dict[str, Any], section: dict[str, Any], spec: SectionSpec) -> int | None:
    """발췌를 시작할 위치 — 제목 문장 뒤 본문 첫 부분."""
    blocks, offsets = document["blocks"], document["block_offsets"]
    index, match = section["block_index"], section["match"]
    block = blocks[index]
    rest = match.group("rest") or ""
    rest_start = len(block) - len(rest)
    pattern = re.compile(spec.title_pattern, re.I)
    found = pattern.search(rest)
    if found:
        sentence = _SENTENCE_END.search(rest, found.end())
        if sentence and len(rest) - sentence.end() >= 60:
            return offsets[index] + rest_start + sentence.end()
    return _skip_noise(blocks, index + 1, offsets, document["text"])


def cut_excerpt(text: str, start: int, *, min_chars: int | None = None,
                max_chars: int | None = None) -> dict[str, Any] | None:
    """``text[start:]`` 에서 문장 경계를 지켜 300~600자 발췌를 자른다.

    ``max_chars`` 는 섹션 끝(다음 항목 제목)까지의 길이로 제한해 **다른 섹션으로 넘어가지 않게** 한다.
    반환: {excerpt, char_offset, excerpt_chars, boundary, truncated} 또는 None(너무 짧음).
    """
    min_chars = config.SOURCE_EXCERPT_MIN_CHARS if min_chars is None else min_chars
    max_chars = config.SOURCE_EXCERPT_MAX_CHARS if max_chars is None else max_chars
    cursor = start
    while cursor < len(text) and text[cursor].isspace():
        cursor += 1
    window = text[cursor:cursor + max_chars + 400]
    if len(window) < config.SOURCE_EXCERPT_ACCEPT_CHARS:
        return None
    limit = min(len(window), max_chars)
    cut, boundary = limit, "max_chars"
    for sentence in _SENTENCE_END.finditer(window):
        end = sentence.end()
        if end >= min_chars:
            if end <= max_chars:
                cut, boundary = end, "sentence"
                break
            cut, boundary = min(len(window), max_chars), "max_chars"
            break
    else:
        space = window.rfind(" ", min_chars, limit)
        if space > 0:
            cut, boundary = space, "word"
    if cut < config.SOURCE_EXCERPT_ACCEPT_CHARS:
        return None
    excerpt = window[:cut].strip()
    if len(excerpt) < config.SOURCE_EXCERPT_ACCEPT_CHARS:
        return None
    # 앞뒤 공백 제거로 offset 이 밀릴 수 있으므로 실제 위치를 다시 계산한다.
    excerpt_offset = text.find(excerpt, cursor, cursor + cut + 8)
    if excerpt_offset < 0:
        excerpt_offset = cursor
    return {
        "excerpt": excerpt,
        "char_offset": excerpt_offset,
        "excerpt_chars": len(excerpt),
        "boundary": boundary,
        "truncated": boundary != "sentence",
    }


def _citation_id(ticker: str, form: str, accession: str, section_key: str) -> str:
    return f"SRC_{ticker}_{form.replace('/', '-')}_{accession}_{section_key}"


def _filing_date(filing: dict[str, Any]) -> str | None:
    return filing.get("filing_date") or filing.get("filingDate")


def _report_date(filing: dict[str, Any]) -> str | None:
    return filing.get("report_date") or filing.get("reportDate")


def _not_evaluable(ticker: str, spec: SectionSpec, form: str, filing: dict[str, Any],
                   urls: dict[str, Any], reason: str, *, detail: dict[str, Any] | None = None,
                   error: str | None = None) -> dict[str, Any]:
    """인용을 만들 수 없을 때의 객체 — **가짜 발췌를 만들지 않는다.**"""
    return {
        "citation_id": _citation_id(ticker, form, urls.get("accession") or "NA", spec.key),
        "ticker": ticker,
        "form": form,
        "accession": urls.get("accession"),
        "filing_date": _filing_date(filing),
        "report_date": _report_date(filing),
        "section": spec.key,
        "section_label": spec.label,
        "section_heading": None,
        "excerpt": None,
        "excerpt_chars": None,
        "char_offset": None,
        "boundary": None,
        "short_section": None,
        "sec_url": urls.get("sec_url"),
        "filing_index_url": urls.get("filing_index_url"),
        "status": SOURCE_STATUS_NOT_EVALUABLE,
        "reason": reason,
        "detail": detail or {},
        "verification": {"method": "verbatim_slice_check", "checked": False,
                         "offset_matches": None, "text_sha256": None},
        "error": error,
    }


def citations_for_document(ticker: str, filing: dict[str, Any], cik: int,
                           document: dict[str, Any], *, max_sections: int | None = None) -> list[dict[str, Any]]:
    """한 공시 문서에서 섹션별 인용 객체를 만든다(찾은 섹션만 ``verified``)."""
    form = filing.get("form") or ""
    urls = filing_urls(cik, filing)
    document_hash = hashlib.sha256(document["text"].encode("utf-8")).hexdigest()
    specs = [s for s in SECTION_SPECS if s.matches_form(form)]
    specs.sort(key=lambda s: s.priority)
    max_sections = config.SOURCE_MAX_SECTIONS_PER_FILING if max_sections is None else max_sections
    citations: list[dict[str, Any]] = []
    for spec in specs:
        if len([c for c in citations if c["status"] == SOURCE_STATUS_VERIFIED]) >= max_sections:
            break
        section = find_section(document, spec)
        if section is None:
            citations.append(_not_evaluable(ticker, spec, form, filing, urls,
                                            "section_not_found",
                                            detail={"searched_title": spec.title_pattern}))
            continue
        section["spec_key"] = spec.key
        start = _body_start(document, section, spec)
        limit = (None if start is None
                 else min(config.SOURCE_EXCERPT_MAX_CHARS,
                          max(0, section["section_end"] - start)))
        cut = (cut_excerpt(document["text"], start, max_chars=limit)
               if start is not None and limit and limit >= config.SOURCE_EXCERPT_ACCEPT_CHARS
               else None)
        if cut is None:
            citations.append(_not_evaluable(ticker, spec, form, filing, urls,
                                            "section_body_too_short",
                                            detail={"block_index": section["block_index"],
                                                    "heading": section["heading"]}))
            continue
        excerpt = cut["excerpt"]
        offset = cut["char_offset"]
        offset_matches = document["text"][offset:offset + len(excerpt)] == excerpt
        citations.append({
            "citation_id": _citation_id(ticker, form, urls.get("accession") or "NA", spec.key),
            "ticker": ticker,
            "form": form,
            "accession": urls.get("accession"),
            "filing_date": _filing_date(filing),
            "report_date": _report_date(filing),
            "section": spec.key,
            "section_label": spec.label,
            "section_heading": section["heading"],
            "excerpt": excerpt,
            "excerpt_chars": len(excerpt),
            "char_offset": offset,
            "boundary": cut["boundary"],
            "short_section": len(excerpt) < config.SOURCE_EXCERPT_MIN_CHARS,
            "sec_url": urls.get("sec_url"),
            "filing_index_url": urls.get("filing_index_url"),
            "status": (SOURCE_STATUS_VERIFIED if offset_matches else SOURCE_STATUS_NOT_EVALUABLE),
            "reason": None if offset_matches else "offset_check_failed",
            "detail": {"block_index": section["block_index"],
                       "body_run_chars": section["body_run"],
                       "section_chars": max(0, section["section_end"]
                                            - (start if start is not None else 0)),
                       "truncated": cut["truncated"],
                       "short_section": len(excerpt) < config.SOURCE_EXCERPT_MIN_CHARS},
            "verification": {
                "method": "verbatim_slice_check",
                "checked": True,
                "offset_matches": offset_matches,
                "text_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
                "document_sha256": document_hash,
                "document_chars": len(document["text"]),
                "text_normalization": text_normalization_note(),
            },
            "error": None,
        })
    return citations


# ---------------------------------------------------------------------------
# 4) 공시 원문 받기 · 인용 캐시
# ---------------------------------------------------------------------------
def load_filing_document(cik: int, filing: dict[str, Any], *,
                         refresh: bool = False) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """공시 원문 HTML → 정제 문서. 실패면 (None, status)."""
    urls = filing_urls(cik, filing)
    accession = urls.get("accession") or ""
    observed_at = now_iso()
    status = {"accession": accession, "api_status": STATUS_OK, "source_url": urls.get("sec_url"),
              "fetched_at": None, "observed_at": observed_at, "error": None}
    text_path = _filing_text_path(accession)
    html_path = _filing_html_path(accession)
    document: dict[str, Any] | None = None
    if text_path.exists() and not refresh:
        meta = _read_json(_text_meta_path(accession)) or {}
        if meta.get("extract_version") == config.SOURCE_EXTRACT_VERSION:
            raw_text = text_path.read_text(encoding="utf-8")
            blocks = raw_text.split("\n") if raw_text else []
            document = {"blocks": blocks, "text": raw_text,
                        "block_offsets": _offsets_of(blocks)}
            status["api_status"] = STATUS_CACHED
            status["fetched_at"] = meta.get("fetched_at") or _mtime_iso(text_path)
            return document, status
    if not urls.get("sec_url"):
        status["api_status"] = STATUS_ERROR
        status["error"] = "primary_document_missing"
        return None, status

    raw_html: str | None = None
    if html_path.exists() and not refresh:
        try:
            raw_html = html_path.read_text(encoding="utf-8")
            status["api_status"] = STATUS_CACHED
            status["fetched_at"] = _mtime_iso(html_path)
        except Exception:  # noqa: BLE001
            raw_html = None
    if raw_html is None:
        try:
            raw = edgar.http_get_bytes(urls["sec_url"], timeout=90, accept="text/html")
            raw_html = raw.decode("utf-8", "replace")
        except edgar.SecError as exc:
            status["api_status"] = STATUS_ERROR
            status["error"] = str(exc)
            return None, status
        try:
            html_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = html_path.with_suffix(html_path.suffix + ".tmp")
            tmp.write_text(raw_html, encoding="utf-8")
            os.replace(tmp, html_path)
        except Exception:  # noqa: BLE001 - 캐시 실패는 조회를 막지 않는다
            pass
        status["fetched_at"] = observed_at
        status["api_status"] = STATUS_OK

    document = extract_document(raw_html)
    try:
        text_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = text_path.with_suffix(text_path.suffix + ".tmp")
        tmp.write_text(document["text"], encoding="utf-8")
        os.replace(tmp, text_path)
        _write_json(_text_meta_path(accession),
                    {"extract_version": config.SOURCE_EXTRACT_VERSION,
                     "fetched_at": status.get("fetched_at") or observed_at,
                     "chars": len(document["text"]), "lines": len(document["blocks"])})
    except Exception:  # noqa: BLE001
        pass
    return document, status


def _offsets_of(blocks: list[str]) -> list[int]:
    offsets: list[int] = []
    cursor = 0
    for block in blocks:
        offsets.append(cursor)
        cursor += len(block) + 1
    return offsets


def _mtime_iso(path: Path) -> str | None:
    try:
        return dt.datetime.fromtimestamp(path.stat().st_mtime, CENTRAL).isoformat(timespec="seconds")
    except OSError:
        return None


def cached_citations(accession: str) -> list[dict[str, Any]] | None:
    """이미 추출해 둔 인용(같은 추출기 버전일 때만)."""
    payload = _read_json(_citations_cache_path(accession))
    if not isinstance(payload, dict):
        return None
    if payload.get("extract_version") != config.SOURCE_EXTRACT_VERSION:
        return None
    citations = payload.get("citations")
    return citations if isinstance(citations, list) else None


def _store_citations(accession: str, citations: list[dict[str, Any]]) -> None:
    _write_json(_citations_cache_path(accession),
                {"extract_version": config.SOURCE_EXTRACT_VERSION,
                 "generated_at": now_iso(), "citations": citations})


def citations_for_filing(ticker: str, cik: int, filing: dict[str, Any], *,
                         refresh: bool = False, allow_network: bool = True
                         ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """한 공시의 인용 목록(캐시 우선). 반환: (citations, status)."""
    urls = filing_urls(cik, filing)
    accession = urls.get("accession") or ""
    if not refresh:
        cached = cached_citations(accession)
        if cached is not None:
            return cached, {"accession": accession, "api_status": STATUS_CACHED,
                            "source_url": urls.get("sec_url"), "error": None}
    if allow_network or _filing_text_path(accession).exists():
        document, status = load_filing_document(cik, filing, refresh=refresh)
    else:
        document, status = None, {"accession": accession, "api_status": STATUS_ERROR,
                                  "source_url": urls.get("sec_url"), "error": "cached_only"}
    if document is None:
        spec_citations = [_not_evaluable(ticker, spec, filing.get("form") or "", filing, urls,
                                         "document_unavailable", error=status.get("error"))
                          for spec in SECTION_SPECS if spec.matches_form(filing.get("form") or "")][:2]
        _store_citations(accession, spec_citations)
        return spec_citations, status
    citations = citations_for_document(ticker, filing, cik, document)
    _store_citations(accession, citations)
    return citations, status


# ---------------------------------------------------------------------------
# 5) 엔드포인트용 응답 · 분석용 경량 요약
# ---------------------------------------------------------------------------
def _filing_block(cik: int, row: dict[str, Any] | None,
                  status: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if row is None:
        return None
    urls = filing_urls(cik, row)
    filed = row.get("filing_date") or row.get("filingDate")
    period = row.get("report_date") or row.get("reportDate")
    return {
        "accession": urls["accession"],
        "form": row.get("form"),
        "filing_date": filed,
        "report_date": period,
        # 4단계: 제출일과 대상 기간을 화면에서 분리 표시한다(날짜만이면 시각을 지어내지 않는다).
        "filed_display": freshness.filed_display(filed),
        "period_display": freshness.period_display(period),
        "primary_document": urls["primary_document"],
        "sec_url": urls["sec_url"],
        "filing_index_url": urls["filing_index_url"],
        "api_status": (status or {}).get("api_status"),
        "error": (status or {}).get("error"),
    }


def build_sources(ticker: str, cik: int, company_name: str | None = None, *,
                  as_of: str | None = None, refresh: bool = False,
                  allow_network: bool = True) -> dict[str, Any]:
    """``GET /api/sources/{ticker}`` 응답 본문."""
    generated_at = now_iso()
    endpoint = f"/api/sources/{ticker}" + (f"?as_of={as_of}" if as_of else "")
    rows_payload, submissions_status = load_submissions(cik, refresh=refresh,
                                                        allow_network=allow_network)
    rows = _submissions_from_payload(rows_payload) if rows_payload else []
    chosen = latest_major_filings(rows, as_of=as_of)

    citations: list[dict[str, Any]] = []
    filing_status: dict[str, Any] = {}
    errors: list[str] = []
    for slot, form in (("latest_10k", "10-K"), ("latest_10q", "10-Q")):
        row = chosen.get(slot)
        if row is None:
            filing_status[slot] = {"api_status": "unavailable",
                                   "reason": ("as_of 이전 제출된 10-K/10-Q 없음" if as_of
                                              else "10-K/10-Q 없음")}
            continue
        items, status = citations_for_filing(ticker, cik, row, refresh=refresh,
                                             allow_network=allow_network)
        citations.extend(items)
        filing_status[slot] = status
        if status.get("api_status") == STATUS_ERROR:
            errors.append(f"{form} {row.get('accession')}: {status.get('error')}")

    verified = [c for c in citations if c["status"] == SOURCE_STATUS_VERIFIED]
    not_evaluable = [c for c in citations if c["status"] == SOURCE_STATUS_NOT_EVALUABLE]
    verified_by_form: dict[str, int] = {}
    for citation in citations:
        form_key = citation.get("form") or "?"
        verified_by_form.setdefault(form_key, 0)
        verified_by_form[form_key] += 1 if citation["status"] == SOURCE_STATUS_VERIFIED else 0
    # api_status: 공시 목록·원문 자체를 못 받으면 error, 한 서식이라도 원문 발췌를 전혀 못 만들면
    # partial, 그 외(일부 보조 섹션만 NOT_EVALUABLE)는 ok — NOT_EVALUABLE 은 citations/summary 에 남는다.
    if submissions_status.get("api_status") == STATUS_ERROR or not citations:
        api_status = "error"
    elif errors or any(count == 0 for count in verified_by_form.values()):
        api_status = "partial"
    else:
        api_status = "ok"

    filings = {
        "latest_10k": _filing_block(cik, chosen.get("latest_10k"), filing_status.get("latest_10k")),
        "latest_10q": _filing_block(cik, chosen.get("latest_10q"), filing_status.get("latest_10q")),
        "as_of_filter": {
            "as_of": as_of,
            "basis": ("SEC submissions 의 filingDate <= as_of 인 10-K/10-Q 만 사용" if as_of
                      else "필터 없음(가장 최근 제출 공시)"),
            "major_filing_count": len(major_filings(rows, as_of=as_of)),
        },
    }
    return {
        "schema_version": config.SCHEMA_VERSION,
        "extract_version": config.SOURCE_EXTRACT_VERSION,
        "ticker": ticker,
        "company_name": company_name,
        "cik": cik,
        "as_of": as_of,
        "generated_at": generated_at,
        "sources_endpoint": endpoint,
        "policy": {
            "primary_source": "SEC EDGAR submissions API (data.sec.gov) + 공시 원문 HTML(primary document)",
            "not_used": "웹 검색 요약·2차 기사·생성 요약 — 인용은 원문에서 그대로 잘라낸 문자열만 쓴다",
            "excerpt_chars": {"min": config.SOURCE_EXCERPT_MIN_CHARS,
                              "target_max": config.SOURCE_EXCERPT_MAX_CHARS,
                              "accept_min": config.SOURCE_EXCERPT_ACCEPT_CHARS},
            "status_enum": [SOURCE_STATUS_VERIFIED, SOURCE_STATUS_NOT_EVALUABLE],
            "no_fabrication": "공시·섹션을 확보하지 못하면 excerpt=null, status=NOT_EVALUABLE (요약·추정 금지)",
            "char_offset_basis": "정제된 문서 텍스트(줄바꿈으로 이은 문단 블록) 안의 위치",
            "text_normalization": text_normalization_note(),
            "sec_policy": {"user_agent_required": True,
                           "max_requests_per_second": config.SEC_MAX_REQUESTS_PER_SECOND},
        },
        "filings": filings,
        "documents": {slot: filing_status.get(slot) for slot in ("latest_10k", "latest_10q")},
        "citations": citations,
        "summary": {
            "total": len(citations),
            "verified": len(verified),
            "not_evaluable": len(not_evaluable),
            "verified_by_form": verified_by_form,
            "sections": [c["section"] for c in citations],
            "forms": sorted({c["form"] for c in citations if c.get("form")}),
        },
        "submissions": submissions_status,
        "api_status": api_status,
        "null_fields": [f"citations[{i}].excerpt" for i, c in enumerate(citations)
                        if c.get("excerpt") is None] + ([] if submissions_status.get("api_status")
                                                        != STATUS_ERROR else ["filings"]),
        "errors": errors,
    }


def summary_for(ticker: str, cik: int, *, as_of: str | None = None,
                allow_network: bool = True, refresh: bool = False) -> dict[str, Any]:
    """``/api/analyze`` 응답에 붙는 **경량** ``sources_summary`` (계약 §16-3).

    공시 목록(submissions)만 보고(6시간 캐시), 인용 건수는 **이미 추출해 둔 캐시가 있을 때만**
    센다. 원문 HTML 을 분석 요청마다 받아오지 않는다(화면 스캔 50종목 보호).
    캐시가 없으면 ``citation_count = null`` + ``citations_status = "not_generated"`` 이고,
    실제 발췌는 ``sources_endpoint`` 로 받는다(없는 값을 0 으로 채우지 않는다).
    """
    endpoint = f"/api/sources/{ticker}" + (f"?as_of={as_of}" if as_of else "")
    payload, status = load_submissions(cik, refresh=refresh, allow_network=allow_network)
    rows = _submissions_from_payload(payload) if payload else []
    chosen = latest_major_filings(rows, as_of=as_of)
    counts = {"total": 0, "verified": 0, "not_evaluable": 0}
    found_any_cache = False
    for slot in ("latest_10k", "latest_10q"):
        row = chosen.get(slot)
        if row is None:
            continue
        accession = row.get("accession") or ""
        cached = cached_citations(accession)
        if cached is None:
            continue
        found_any_cache = True
        counts["total"] += len(cached)
        counts["verified"] += sum(1 for c in cached if c.get("status") == SOURCE_STATUS_VERIFIED)
        counts["not_evaluable"] += sum(1 for c in cached
                                       if c.get("status") == SOURCE_STATUS_NOT_EVALUABLE)
    if found_any_cache:
        citations_status = "ready"
    elif chosen["latest_10k"] or chosen["latest_10q"]:
        citations_status = "not_generated"
    else:
        citations_status = "no_filing"
    return {
        "sources_endpoint": endpoint,
        "as_of": as_of,
        "latest_10k": _filing_block(cik, chosen.get("latest_10k"),
                                    {"api_status": status.get("api_status")}),
        "latest_10q": _filing_block(cik, chosen.get("latest_10q"),
                                    {"api_status": status.get("api_status")}),
        "citation_count": counts["total"] if citations_status == "ready" else None,
        "verified_count": counts["verified"] if citations_status == "ready" else None,
        "not_evaluable_count": counts["not_evaluable"] if citations_status == "ready" else None,
        "citations_status": citations_status,
        "primary_source": "SEC EDGAR submissions API + 공시 원문 HTML",
        "submissions_api_status": status.get("api_status"),
        # 4단계: submissions(6시간 TTL) 캐시 시각 — 분석 응답의 "방금 조회"와 구분한다.
        "submissions_fetched_at": status.get("fetched_at"),
        "submissions_observed_at": status.get("observed_at"),
        "submissions_ttl_seconds": config.TTL_SUBMISSIONS,
        "submissions_source_url": status.get("source_url"),
        "note": ("인용 건수는 /api/sources 로 원문 발췌를 만들어 둔 경우에만 채운다"
                 "(분석 요청마다 원문 HTML 을 받지 않는다). 발췌 원문은 sources_endpoint 에서 조회."),
    }


def latest_filing_summary(ticker: str, cik: int, *, as_of: str | None = None,
                          refresh: bool = False, allow_network: bool = True) -> dict[str, Any]:
    """워치용 — 최신 10-K/10-Q 의 filing_date·accession 만(공시 목록 캐시 사용)."""
    payload, status = load_submissions(cik, refresh=refresh, allow_network=allow_network)
    rows = _submissions_from_payload(payload) if payload else []
    chosen = latest_major_filings(rows, as_of=as_of)
    latest = max((r for r in (chosen["latest_10k"], chosen["latest_10q"]) if r),
                 key=lambda r: (r.get("filing_date") or "", r.get("accession") or ""), default=None)
    return {
        "latest": (None if latest is None else {
            "form": latest.get("form"), "accession": latest.get("accession"),
            "filing_date": latest.get("filing_date"), "report_date": latest.get("report_date"),
        }),
        "latest_10k": (None if chosen["latest_10k"] is None else {
            "form": "10-K", "accession": chosen["latest_10k"].get("accession"),
            "filing_date": chosen["latest_10k"].get("filing_date")}),
        "latest_10q": (None if chosen["latest_10q"] is None else {
            "form": "10-Q", "accession": chosen["latest_10q"].get("accession"),
            "filing_date": chosen["latest_10q"].get("filing_date")}),
        "api_status": status.get("api_status"),
        "source_url": status.get("source_url"),
        "error": status.get("error"),
        "as_of": as_of,
    }
