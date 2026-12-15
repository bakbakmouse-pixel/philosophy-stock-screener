"""v3.2 계약 테스트 — `Source` 원문 인용 보존(§16) 과 조건 발화 워치(§17).

네트워크를 쓰지 않는다. SEC submissions JSON·공시 HTML 은 이 파일의 **가상** 문서이고
(실제 공시 아님), 실데이터 검증은 `scripts/run_v3_2_smoke.py` 가 한다.

검증 항목
---------
* HTML 정제 → 문단 블록 → 섹션 탐색에서 **목차가 아니라 본문 제목**을 고른다
* 발췌는 정제 텍스트에서 그대로 잘린 부분 문자열이고 `char_offset` 으로 되짚을 수 있다(300~600자)
* `as_of` 는 그 이후 제출된 공시를 후보에서 배제한다
* 공시를 못 받거나 섹션이 없으면 `excerpt=null` + `status="NOT_EVALUABLE"` (가짜 인용 금지)
* 워치 3종(NEW_FILING·PRICE_MOVE·DRIFT_STATUS_CHANGE) 발화/미발화와 `recommended_action`
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import v3_factories as F
from api_v3.app import app
from screener_v3 import cache as cache_module
from screener_v3 import config, edgar, journal, service, sources, watch

ROOT = Path(__file__).resolve().parents[1]

K10 = "0000999999-24-000010"      # 가상 10-K 접수번호
Q10 = "0000999999-26-000020"      # 가상 10-Q 접수번호


# ---------------------------------------------------------------------------
# 가상 공시 HTML (SEC 재무 프린터 레이아웃 흉내: 목차 표 + 본문 제목 + 본문)
# ---------------------------------------------------------------------------
def _sentences(chars: int, head: str) -> str:
    sentence = ("This is a fabricated paragraph for the parser test and it repeats itself. ")
    body = head + " "
    while len(body) < chars:
        body += sentence
    return body.strip()


def tenk_html(*, with_risk_factors: bool = True) -> str:
    body_7 = _sentences(1800, "The following discussion provides an analysis of results.")
    body_1a = _sentences(1500, "Our business is subject to risks and uncertainties.")
    toc = (
        "<div><table>"
        "<tr><td>Item 1.</td><td>Business</td><td>3</td></tr>"
        "<tr><td>Item 7.</td><td>Management’s Discussion and Analysis of Financial Condition "
        "and Results of Operations</td><td>28</td></tr>"
        "<tr><td>Item 7A.</td><td>Quantitative and Qualitative Disclosures About Market Risk"
        "</td><td>35</td></tr>"
        "<tr><td>Item 8.</td><td>Financial Statements and Supplementary Data</td><td>36</td></tr>"
        "</table></div>"
    )
    risk = (
        "<div>Item 1A. Risk Factors.</div><div>" + body_1a + "</div>"
        if with_risk_factors else ""
    )
    return (
        "<html><head><title>TEST 10-K</title>"
        "<style>body{font:12px}</style><script>var x=1;</script></head><body>"
        + toc
        + "<div>Item 1. Business.</div><div>" + _sentences(700, "We are a retailer.") + "</div>"
        + "<div>Item 6. Reserved.</div>"
        + "<div>Item 7. Management’s Discussion and Analysis of Financial Condition and "
          "Results of Operations.</div>"
        + "<div>Fiscal 2024 Form 10-K 27 Table of Contents</div>"
        + "<div>" + body_7 + "</div>"
        + "<div>For comparison see Part II, Item 7. Management’s Discussion and Analysis of "
          "our Form 10-K for fiscal 2024.</div>"
        + risk
        + "<div>Item 7A. Quantitative and Qualitative Disclosures About Market Risk.</div>"
        + "<div>" + _sentences(400, "We are exposed to interest rate risk.") + "</div>"
        + "<div>Item 8. Financial Statements and Supplementary Data.</div>"
        + "<div>" + _sentences(500, "See the consolidated financial statements.") + "</div>"
        + "</body></html>"
    )


def tenq_html() -> str:
    mda = _sentences(2000, "The following discussion provides an analysis of the quarter.")
    return (
        "<html><body>"
        "<div>Table of Contents</div>"
        "<table><tr><td>Item 2.</td><td>Management’s Discussion and Analysis of Financial "
        "Condition and Results of Operations</td><td>15</td></tr></table>"
        "<div>Part I. Financial Information</div>"
        "<div>Item 1. Financial Statements.</div>"
        + "<div>" + _sentences(600, "CONSOLIDATED BALANCE SHEETS (Unaudited).") + "</div>"
        + "<div>Item 2. Management’s Discussion and Analysis of Financial Condition and "
          "Results of Operations.</div>"
        + "<div>Fiscal Q3 Form 10-Q 15 Table of Contents</div>"
        + "<div>" + mda + "</div>"
        + "<div>Item 1. Legal Proceedings.</div>"  # Part II 의 동일 번호 항목
        + "<div>" + _sentences(300, "We are involved in routine litigation.") + "</div>"
        # 짧은 위험요인 섹션(약 230자) — 발췌는 이 섹션 안에서만 잘려야 한다
        + "<div>Item 1A. Risk Factors.</div>"
        + "<div>There have been no material changes in the risk factors previously disclosed "
          "in our Annual Report. See Item 1A of our Form 10-K for a complete description.</div>"
        + "<div>Item 2. Unregistered Sales of Equity Securities and Use of Proceeds.</div>"
        + "<div>" + _sentences(400, "ISSUER PURCHASES OF EQUITY SECURITIES.") + "</div>"
        + "</body></html>"
    )


def submissions_payload(rows: list[dict]) -> dict:
    fields = ("form", "filingDate", "reportDate", "accessionNumber", "primaryDocument",
              "primaryDocDescription", "items")
    recent = {name: [] for name in fields}
    for row in rows:
        recent["form"].append(row["form"])
        recent["filingDate"].append(row["filingDate"])
        recent["reportDate"].append(row["reportDate"])
        recent["accessionNumber"].append(row["accessionNumber"])
        recent["primaryDocument"].append(row["primaryDocument"])
        recent["primaryDocDescription"].append(row.get("primaryDocDescription"))
        recent["items"].append(row.get("items"))
    return {"cik": "999999", "name": "TEST FIXTURE INC.",
            "filings": {"recent": recent, "files": []}}


DEF_ROWS = [
    {"form": "10-Q", "filingDate": "2026-11-20", "reportDate": "2026-11-01",
     "accessionNumber": Q10, "primaryDocument": "test-20261101.htm"},
    {"form": "10-K", "filingDate": "2026-03-18", "reportDate": "2026-02-01",
     "accessionNumber": K10, "primaryDocument": "test-20260201.htm"},
    {"form": "8-K", "filingDate": "2026-11-17", "reportDate": "2026-11-13",
     "accessionNumber": "0000999999-26-000030", "primaryDocument": "test-8k.htm"},
]


@pytest.fixture()
def sec_env(tmp_path, monkeypatch):
    """캐시를 임시 폴더로 돌리고, SEC 요청을 가상 문서로 바꾼다."""
    monkeypatch.setattr(config, "SOURCES_CACHE_DIR", tmp_path / "sources")
    monkeypatch.setattr(config, "SOURCES_FILINGS_DIR", tmp_path / "sources" / "filings")
    state = {"submissions": submissions_payload(DEF_ROWS),
             "documents": {K10: tenk_html(), Q10: tenq_html()},
             "requests": []}

    def fake_get(url: str, *, timeout: int = 45, accept: str = "application/json") -> bytes:
        state["requests"].append(url)
        if "submissions" in url:
            return json.dumps(state["submissions"]).encode()
        for accession, html_text in state["documents"].items():
            if accession.replace("-", "") in url:
                return html_text.encode()
        raise edgar.SecError(f"HTTP 404 for {url}")

    monkeypatch.setattr(edgar, "http_get_bytes", fake_get)
    return state


# ---------------------------------------------------------------------------
# §16-1. 정제·섹션 탐색
# ---------------------------------------------------------------------------
def test_clean_fragment_strips_tags_and_keeps_words():
    raw = "<div>Item\u00a07.  Management’s&nbsp;Discussion</div><script>x=1</script>"
    assert sources.clean_fragment(raw) == "Item 7. Management’s Discussion"


def test_section_picks_body_heading_not_table_of_contents():
    document = sources.extract_document(tenk_html())
    spec = next(s for s in sources.SECTION_SPECS if s.key == "ITEM_7_MDA")
    section = sources.find_section(document, spec)
    assert section is not None
    assert section["body_run"] > 1000                       # 목차 후보(≈0)가 아니라 본문
    assert "The following discussion" not in section["heading"]
    assert document["blocks"][section["block_index"]].startswith("Item 7. Management’s")


def test_excerpt_is_verbatim_sentence_slice_of_document():
    document = sources.extract_document(tenk_html())
    citations = sources.citations_for_document("TEST", DEF_ROWS[1], 999999, document)
    mda = next(c for c in citations if c["section"] == "ITEM_7_MDA")
    assert mda["status"] == sources.SOURCE_STATUS_VERIFIED
    assert 300 <= mda["excerpt_chars"] <= 600
    text = document["text"]
    offset = mda["char_offset"]
    assert text[offset:offset + mda["excerpt_chars"]] == mda["excerpt"]   # 원문 그대로
    assert mda["excerpt"].startswith("The following discussion")
    assert mda["excerpt"].rstrip().endswith(".")                          # 문장 경계에서 절단
    assert mda["verification"]["offset_matches"] is True
    assert mda["accession"] == K10 and mda["sec_url"].endswith("test-20260201.htm")


def test_tenq_uses_item2_mda_and_ignores_part2_item1():
    document = sources.extract_document(tenq_html())
    citations = sources.citations_for_document("TEST", DEF_ROWS[0], 999999, document)
    mda = next(c for c in citations if c["section"] == "ITEM_2_MDA")
    assert mda["status"] == sources.SOURCE_STATUS_VERIFIED
    assert mda["excerpt"].startswith("The following discussion")
    assert "literature" not in mda["excerpt"]


def test_short_section_excerpt_stays_inside_section():
    document = sources.extract_document(tenq_html())
    citations = sources.citations_for_document("TEST", DEF_ROWS[0], 999999, document)
    risk = next(c for c in citations if c["section"] == "ITEM_1A_RISK_FACTORS")
    # 본문이 짧은 섹션도 원문 그대로 인용하되, 다음 섹션 제목을 끌어오지 않는다
    assert risk["status"] == sources.SOURCE_STATUS_VERIFIED
    assert risk["excerpt"].startswith("There have been no material changes")
    assert "Unregistered Sales" not in risk["excerpt"]
    assert "ISSUER PURCHASES" not in risk["excerpt"]
    assert risk["excerpt_chars"] >= config.SOURCE_EXCERPT_ACCEPT_CHARS
    offset = risk["char_offset"]
    assert document["text"][offset:offset + risk["excerpt_chars"]] == risk["excerpt"]


# ---------------------------------------------------------------------------
# §16-2. as_of · NOT_EVALUABLE 폴백 · 무결성
# ---------------------------------------------------------------------------
def test_as_of_excludes_later_filings(sec_env):
    current = sources.build_sources("TEST", 999999, "TEST FIXTURE INC.")
    assert current["filings"]["latest_10k"]["accession"] == K10
    assert current["filings"]["latest_10q"]["accession"] == Q10

    past = sources.build_sources("TEST", 999999, "TEST FIXTURE INC.", as_of="2024-04-30")
    assert past["filings"]["latest_10k"] is None            # 2026-03-18 제출 → 차단
    assert past["filings"]["latest_10q"] is None
    assert past["citations"] == []
    assert past["filings"]["as_of_filter"]["major_filing_count"] == 0


def test_as_of_keeps_filing_on_or_before_cutoff(sec_env):
    body = sources.build_sources("TEST", 999999, as_of="2026-11-20")   # 10-Q 제출일 당일
    assert body["filings"]["latest_10q"]["accession"] == Q10
    assert body["filings"]["latest_10k"]["accession"] == K10


def test_document_failure_marks_not_evaluable(sec_env):
    sec_env["documents"] = {}          # 원문 HTML 없음 → 404
    body = sources.build_sources("TEST", 999999)
    assert body["citations"], "인용 객체 자체는 남아 있어야 한다(빈 자리를 가짜로 채우지 않는다)"
    for citation in body["citations"]:
        assert citation["status"] == sources.SOURCE_STATUS_NOT_EVALUABLE
        assert citation["excerpt"] is None
        assert citation["char_offset"] is None
        assert citation["reason"] == "document_unavailable"
        assert citation["verification"]["checked"] is False
    assert body["api_status"] == "partial"      # 공시 목록은 받았고 원문만 실패
    assert body["errors"] and body["null_fields"]


def test_missing_section_marks_not_evaluable(sec_env):
    sec_env["documents"] = {K10: tenk_html(with_risk_factors=False), Q10: tenq_html()}
    body = sources.build_sources("TEST", 999999)
    risk = [c for c in body["citations"] if c["section"] == "ITEM_1A_RISK_FACTORS"
            and c["form"] == "10-K"]
    assert risk and risk[0]["status"] == sources.SOURCE_STATUS_NOT_EVALUABLE
    assert risk[0]["reason"] == "section_not_found"
    assert risk[0]["excerpt"] is None
    mda = next(c for c in body["citations"] if c["section"] == "ITEM_7_MDA")
    assert mda["status"] == sources.SOURCE_STATUS_VERIFIED     # 다른 섹션은 정상


def test_sources_response_contract_fields(sec_env):
    body = sources.build_sources("TEST", 999999, "TEST FIXTURE INC.")
    assert body["schema_version"] == config.SCHEMA_VERSION
    assert body["summary"]["total"] == len(body["citations"])
    assert body["summary"]["verified"] >= 2
    required = {"accession", "form", "filing_date", "report_date", "section", "excerpt",
                "char_offset", "sec_url", "status"}
    for citation in body["citations"]:
        assert required <= set(citation)
        assert citation["status"] in {sources.SOURCE_STATUS_VERIFIED,
                                      sources.SOURCE_STATUS_NOT_EVALUABLE}
        if citation["status"] == sources.SOURCE_STATUS_VERIFIED:
            assert citation["excerpt_chars"] >= config.SOURCE_EXCERPT_ACCEPT_CHARS
            if citation["short_section"]:
                # 섹션 본문 자체가 짧으면 확보한 만큼만 인용하고 short_section 으로 밝힌다
                assert citation["excerpt_chars"] < config.SOURCE_EXCERPT_MIN_CHARS
            else:
                assert 300 <= citation["excerpt_chars"] <= 600
    json.dumps(body)          # NaN·직렬화 불가 값 금지


def test_citations_are_cached_and_reused(sec_env):
    sources.build_sources("TEST", 999999)
    first = len(sec_env["requests"])
    second = sources.build_sources("TEST", 999999)
    assert len(sec_env["requests"]) == first                    # 캐시만 사용
    assert second["summary"] == sources.build_sources("TEST", 999999)["summary"]


def test_submissions_cached_only_mode_makes_no_request(sec_env):
    summary = sources.summary_for("TEST", 999999, allow_network=False)
    assert summary["latest_10k"] is None
    assert summary["citations_status"] in {"no_filing", "not_generated"}
    assert summary["citation_count"] is None
    assert sec_env["requests"] == []


def test_summary_counts_generated_citations(sec_env):
    assert sources.summary_for("TEST", 999999)["citation_count"] is None   # 아직 미생성(null)
    sources.build_sources("TEST", 999999)
    summary = sources.summary_for("TEST", 999999)
    assert summary["citations_status"] == "ready"
    assert summary["citation_count"] and summary["verified_count"]
    assert summary["sources_endpoint"] == "/api/sources/TEST"


# ---------------------------------------------------------------------------
# §16-4. HTTP 엔드포인트 + 분석 응답의 sources_summary
# ---------------------------------------------------------------------------
class _MemoryCache:
    def __init__(self):
        self.store: dict[str, dict] = {}

    def get(self, key: str, ttl: int):
        payload = self.store.get(key)
        return {**payload, "cached": True} if payload else None

    def set(self, key: str, payload: dict):
        self.store[key] = payload

    def age_seconds(self, key: str):
        return 1.0 if key in self.store else None

    def clear(self):
        self.store.clear()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv(config.JOURNAL_PATH_ENV, str(tmp_path / "journal.json"))
    monkeypatch.setattr(cache_module, "analyze_cache", _MemoryCache())
    monkeypatch.setattr(cache_module, "screen_cache", _MemoryCache())
    monkeypatch.setattr(service, "cache", cache_module)
    monkeypatch.setattr(service.edgar, "resolve_ticker",
                        lambda ticker, refresh=False: ({"cik": 999999, "title": "Test Fixture Inc."},
                                                       {"api_status": "cached"}))
    monkeypatch.setattr(service.data, "build_company_data",
                        lambda ticker, refresh=False, **kwargs: F.company_bundle())
    return TestClient(app)


def test_sources_endpoint_serves_verbatim_citations(client, sec_env):
    response = client.get("/api/sources/TEST")
    assert response.status_code == 200
    body = response.json()
    assert body["ticker"] == "TEST"
    assert body["filings"]["latest_10k"]["accession"] == K10
    assert body["citations"][0]["sec_url"].startswith("https://www.sec.gov/Archives/edgar/data/")
    assert body["summary"]["verified"] >= 1


def test_sources_endpoint_502_when_submissions_fail(client, sec_env, monkeypatch):
    def boom(url, *, timeout=45, accept="application/json"):
        raise edgar.SecError("HTTP 503")

    monkeypatch.setattr(edgar, "http_get_bytes", boom)
    response = client.get("/api/sources/TEST?refresh=true")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "UPSTREAM_FAILED"


def test_sources_endpoint_rejects_future_as_of(client, sec_env):
    response = client.get("/api/sources/TEST?as_of=2099-01-01")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_analyze_has_sources_summary(client, sec_env):
    body = client.get("/api/analyze/TEST").json()
    summary = body["sources_summary"]
    assert summary["latest_10k"]["accession"] == K10
    assert summary["latest_10q"]["accession"] == Q10
    assert summary["latest_10k"]["sec_url"].endswith("test-20260201.htm")
    assert summary["citation_count"] is None            # 아직 발췌 미생성 → 0 이 아니라 null
    client.get("/api/sources/TEST")                     # 발췌 생성 후
    body = client.get("/api/analyze/TEST?refresh=true").json()
    assert body["sources_summary"]["citation_count"] >= 1
    assert body["sources_summary"]["sources_endpoint"] == "/api/sources/TEST"


def test_screen_rows_do_not_include_sources_summary(client, sec_env, monkeypatch):
    monkeypatch.setattr(service.config, "UNIVERSE_PRESET", ("TEST",))
    row = client.get("/api/screen?limit=1").json()["items"][0]
    assert "sources_summary" not in row
    assert sec_env["requests"] == []                    # 스캔은 공시 원문을 건드리지 않는다


# ---------------------------------------------------------------------------
# §17. 조건 발화 워치
# ---------------------------------------------------------------------------
def _entry(ticker="HD", *, price=100.0, filed="2024-03-13", accession=K10,
           created_at="2024-04-30T20:00:00+00:00", drift_status=None) -> dict:
    entry = {
        "entry_id": f"jrn_TEST_{ticker}",
        "schema_version": journal.JOURNAL_SCHEMA,
        "created_at": created_at,
        "ticker": ticker,
        "verdict": {"label": "WATCH", "total_score": 64.0},
        "price": {"price": price, "price_as_of": "2024-04-30T13:30:00+00:00"},
        "key_metrics": {"owner_earnings_ttm": 1.0e10, "roic_mean": 0.28, "opm_ttm": 0.13},
        "financial_basis": {"as_of": "2024-01-28", "latest_filed": filed,
                            "latest_accession": accession},
        "disproof_conditions": [],
        "hypotheses": [],
    }
    if drift_status:
        entry["drift_check"] = {"status": drift_status}
    return entry


def _analysis(price=100.0, filed="2026-11-20") -> dict:
    bundle = F.company_bundle(price=price)
    analysis = json.loads(json.dumps(__import__("screener_v3.math_engine",
                                                fromlist=["analyze"]).analyze(bundle)))
    analysis["evidence"] = {"metrics": {"revenue": {"filed": filed}}}
    return analysis


def test_new_filing_trigger():
    latest = {"form": "10-Q", "filing_date": "2026-11-20", "accession": Q10}
    triggered = watch.check_new_filing({"filing_date": "2024-03-13", "accession": K10}, latest)
    assert triggered["triggered"] is True
    assert triggered["status"] == "ok"

    quiet = watch.check_new_filing({"filing_date": "2026-11-20", "accession": Q10}, latest)
    assert quiet["triggered"] is False

    same_day = watch.check_new_filing({"filing_date": "2026-11-20", "accession": K10}, latest)
    assert same_day["triggered"] is True           # 같은 날 다른 접수번호 = 새 공시

    unknown = watch.check_new_filing({"filing_date": None}, latest)
    assert unknown["triggered"] is False and unknown["status"] == "unknown"

    assert watch.check_new_filing({"filing_date": "2024-03-13"}, None)["status"] == "unknown"


def test_price_move_trigger_and_threshold():
    current = {"price": 106.0, "as_of": "2026-12-15T21:00:00+00:00", "api_status": "ok"}
    moved = watch.check_price_move(100.0, current, 0.05)
    assert moved["triggered"] is True and moved["status"] == "ok"
    assert moved["detail"]["change"] == pytest.approx(0.06)

    small = watch.check_price_move(100.0, {"price": 102.0, "api_status": "ok"}, 0.05)
    assert small["triggered"] is False

    down = watch.check_price_move(100.0, {"price": 94.0, "api_status": "ok"}, 0.05)
    assert down["triggered"] is True and down["detail"]["direction"] == "하락"

    assert watch.check_price_move(None, current, 0.05)["status"] == "unknown"
    assert watch.check_price_move(100.0, {"price": None, "api_status": "error"}, 0.05)["status"] == "unknown"


def test_drift_status_change_trigger():
    entry = _entry()
    warning = {"status": "warning", "newly_triggered": [], "deterioration": ["opm_down_10pct"],
               "new_filings": [], "current_label": "WATCH", "deltas": {}}
    check = watch.check_drift(entry, drift=warning, ran=True)
    assert check["triggered"] is True and check["status"] == "ok"

    intact = {"status": "intact", "newly_triggered": [], "deterioration": [], "new_filings": []}
    assert watch.check_drift(entry, drift=intact, ran=True)["triggered"] is False

    disproved = {"status": "disproved", "newly_triggered": ["OPM_DECLINE"], "deterioration": []}
    assert watch.check_drift(entry, drift=disproved, ran=True)["triggered"] is True

    skipped = watch.check_drift(entry, drift=None, ran=False)
    assert skipped["triggered"] is False and skipped["status"] == "skipped"
    assert watch.check_drift(None, drift=None, ran=False)["status"] == "not_applicable"
    assert watch.check_drift(entry, drift=None, ran=True)["status"] == "unknown"


def test_check_target_reports_all_three_codes():
    entry = _entry(price=100.0)
    item = watch.check_target(
        "HD", entry,
        price_threshold=0.05,
        filing_fetcher=lambda t: {"latest": {"form": "10-Q", "filing_date": "2026-11-20",
                                             "accession": Q10}},
        price_fetcher=lambda t: {"price": 108.0, "as_of": "2026-12-15T21:00:00+00:00",
                                 "api_status": "ok"},
        analysis_fetcher=lambda t: _analysis(),
        force_drift=True,
    )
    assert item["triggered"] is True
    assert item["recommended_action"] == "REANALYZE"
    # 새 공시가 있으면 drift 대조도 수행되고(저장 시점과 지금의 차이) 함께 발화한다
    assert set(item["trigger_codes"]) == set(watch.TRIGGER_CODES)
    assert item["checks"][watch.TRIGGER_DRIFT_STATUS_CHANGE]["detail"]["drift_status"] == "warning"
    assert len(item["reasons"]) == len(item["trigger_codes"])
    assert set(item["checks"]) == set(watch.TRIGGER_CODES)


def test_check_target_quiet_returns_none_action():
    item = watch.check_target(
        "HD", _entry(price=100.0, filed="2026-11-20", accession=Q10),
        price_threshold=0.05,
        filing_fetcher=lambda t: {"latest": {"form": "10-Q", "filing_date": "2026-11-20",
                                             "accession": Q10}},
        price_fetcher=lambda t: {"price": 101.0, "api_status": "ok"},
        analysis_fetcher=lambda t: _analysis(),
    )
    assert item["triggered"] is False
    assert item["recommended_action"] == "NONE"
    assert item["trigger_codes"] == []
    # 새 공시·가격 변동이 없으므로 drift 대조는 생략된다(경량)
    assert item["checks"][watch.TRIGGER_DRIFT_STATUS_CHANGE]["status"] == "skipped"


def test_check_watch_envelope_summary_and_threshold():
    entries = [_entry("HD"), _entry("LOW", filed="2026-11-20", accession=Q10)]
    result = watch.check_watch(
        targets=[{"ticker": e["ticker"], "entry": e, "baseline_source": "journal"}
                 for e in entries],
        price_threshold=0.05,
        filing_fetcher=lambda t: ({"latest": {"form": "10-Q", "filing_date": "2026-11-20",
                                              "accession": Q10}} if t == "HD"
                                  else {"latest": {"form": "10-Q", "filing_date": "2026-11-20",
                                                   "accession": Q10}}),
        price_fetcher=lambda t: {"price": 100.0 if t == "LOW" else 120.0, "api_status": "ok"},
        analysis_fetcher=lambda t: _analysis(),
    )
    assert result["summary"]["checked"] == 2
    assert result["summary"]["triggered"] == 1
    assert result["triggered_tickers"] == ["HD"]
    assert result["summary"]["by_code"][watch.TRIGGER_NEW_FILING] == 1
    assert result["summary"]["by_code"][watch.TRIGGER_PRICE_MOVE] == 1
    assert result["reanalyze"] == {"HD": ["NEW_FILING", "PRICE_MOVE", "DRIFT_STATUS_CHANGE"]}
    json.dumps(result)


def test_price_threshold_validation():
    assert watch.normalize_price_threshold(None) == config.WATCH_PRICE_THRESHOLD
    assert watch.normalize_price_threshold("0.03") == 0.03
    for bad in (0, -0.1, 5, 1.5, "abc"):
        with pytest.raises(ValueError):
            watch.normalize_price_threshold(bad)


def test_watch_endpoint_contract(client, sec_env, monkeypatch):
    monkeypatch.setattr(service.watch, "check_watch",
                        lambda **kwargs: {"schema_version": config.SCHEMA_VERSION,
                                          "price_threshold": 0.05,
                                          "summary": {"checked": 1, "triggered": 1,
                                                      "not_triggered": 0,
                                                      "by_code": {"NEW_FILING": 1}, "errors": 0},
                                          "items": [], "triggered_tickers": ["HD"],
                                          "reanalyze": {"HD": ["NEW_FILING"]}})
    body = client.get("/api/watch/check?tickers=HD&price_threshold=0.05").json()
    assert body["summary"]["triggered"] == 1

    bad = client.get("/api/watch/check?price_threshold=5")
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_PARAMETER"


def test_watch_cli_exit_codes(monkeypatch, capsys, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "check_watch_triggers", ROOT / "scripts" / "check_watch_triggers.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    triggered = {"schema_version": config.SCHEMA_VERSION, "price_threshold": 0.05,
                 "drift_check_mode": "on_trigger", "summary": {"checked": 1, "triggered": 1,
                                                             "not_triggered": 0, "errors": 0,
                                                             "by_code": {"NEW_FILING": 1,
                                                                         "PRICE_MOVE": 0,
                                                                         "DRIFT_STATUS_CHANGE": 0}},
                 "items": [{"ticker": "HD", "recommended_action": "REANALYZE",
                            "trigger_codes": ["NEW_FILING"],
                            "reasons": ["NEW_FILING: 새 공시 10-Q 2026-11-20 접수"],
                            "checks": {}}],
                 "triggered_tickers": ["HD"], "reanalyze": {"HD": ["NEW_FILING"]}}
    monkeypatch.setattr(watch, "check_watch", lambda **kwargs: triggered)
    assert module.main([]) == 0
    out = capsys.readouterr().out
    assert "HD" in out and "REANALYZE" in out

    quiet = json.loads(json.dumps(triggered))
    quiet["summary"].update({"triggered": 0})
    quiet["items"][0].update({"recommended_action": "NONE", "trigger_codes": []})
    monkeypatch.setattr(watch, "check_watch", lambda **kwargs: quiet)
    assert module.main(["--always-zero"]) == 0
    assert module.main([]) == 3

    monkeypatch.setattr(watch, "check_watch",
                        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("boom")))
    assert module.main([]) == 2


def test_health_reports_sources_and_watch(client, sec_env):
    body = client.get("/api/health").json()
    assert body["sources"]["extract_version"] == config.SOURCE_EXTRACT_VERSION
    assert body["watch"]["price_threshold_default"] == config.WATCH_PRICE_THRESHOLD
    assert set(body["watch"]["trigger_codes"]) == set(watch.TRIGGER_CODES)
