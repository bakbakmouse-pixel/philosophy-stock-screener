"""4단계 최신화 — 세 시각 구분·항목별 stale·시각 누락 미확인 고정 입력 재현 테스트.

뮤즈 설계 표(`daff7554fe860057e46b1674fa8e29e82108f066`, `docs/reviews/stage4_freshness_design.md`)
§2 의 기대 동작을 그대로 검증한다. 입력은 전부 **가상 고정 입력**(TEST_FIXTURE)이며
실제 시세·공시가 아니다. 판정·점수·DCF 는 이 단계에서 바뀌면 안 되므로 함께 확인한다.

  ① 정상
  ② 주말·휴장 (토요일 고정 입력 → 가격 stale 배지 없음, 거래일은 금요일, 휴장 note)
  ③ 캐시 재조회 (캐시/신규 두 번 조회에서 세 시각 유지, 캐시 표시만 구분)
  ④ 날짜만 있는 공시 (00:00 을 붙이지 않고 `(시각 미제공)`)
  ⑤ 하나만 오래된 경우 (가격만 TTL 경과 → 공시·계산에는 배지 없음)
  ⑥ 시각 누락 (price_as_of 없음 → 조회 시각 대체 없이 `가격 시각 미확인`)
"""
from __future__ import annotations

import copy
import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient

import v3_factories as F
from api_v3.app import app
from screener_v3 import cache as cache_module
from screener_v3 import config, freshness, math_engine, service

UTC = dt.timezone.utc
KST = dt.timezone(dt.timedelta(hours=9))


# ---------------------------------------------------------------------------
# 고정 입력
# ---------------------------------------------------------------------------
def _friday_close(reference: dt.datetime) -> dt.datetime:
    """기준 시각에서 가장 최근 완료 거래일 16:00 ET 를 UTC 로 돌려준다."""
    day = freshness.most_recent_completed_trading_day(reference)
    et = dt.datetime.combine(day, dt.time(16, 0), dt.timezone(dt.timedelta(hours=-5)))
    return et.astimezone(UTC)


def fixed_bundle(*, price_as_of: str | None = None, observed_at: str | None = None,
                 sec_api_status: str = "cached", sec_fetched_at: str | None = None,
                 rf_quote_date: str | None = None, is_delayed: bool = True,
                 price: float | None = 100.0) -> dict:
    """세 시각을 마음대로 고정한 가상 회사 번들(TEST_FIXTURE)."""
    bundle = F.company_bundle()
    bundle["ticker"] = "TEST"
    now_iso = observed_at or "2026-12-18T00:00:00+00:00"
    bundle["status"]["market_price"].update({
        "api_status": "ok" if price is not None else "error",
        "observed_at": now_iso, "as_of": price_as_of,
        "is_delayed": is_delayed,
        "note": "TEST_FIXTURE — 가상 시세(실제 시세 아님)",
    })
    bundle["status"]["sec_companyfacts"].update({
        "api_status": sec_api_status, "observed_at": now_iso,
        "fetched_at": sec_fetched_at or "2026-12-17T00:00:00+00:00", "error": None,
    })
    bundle["status"]["risk_free_10y"].update({
        "api_status": "ok", "observed_at": now_iso,
        "as_of": rf_quote_date, "quote_date": rf_quote_date, "is_delayed": is_delayed,
    })
    bundle["market"].update({
        "price": price, "price_as_of": price_as_of, "price_is_delayed": is_delayed,
        "risk_free_10y": 0.045, "risk_free_as_of": rf_quote_date,
    })
    return bundle


def analyse(bundle: dict, *, now: str | None = None, as_of: str | None = None) -> dict:
    """``math_engine.analyze`` 를 고정 시각으로 돌린다(생성 시각도 고정)."""
    stamp = now or "2026-12-18T00:00:00+00:00"
    real_analyze = math_engine.analyze

    def patched(company: dict) -> dict:
        result = real_analyze(company)
        # 생성 시각만 고정 입력으로 바꾼다(계산 결과 자체는 그대로).
        result["generated_at"] = stamp
        result["freshness"] = freshness.build_freshness(
            company, stamp, as_of=company.get("as_of_requested"),
            meta_is_delayed=(result.get("meta") or {}).get("is_delayed"),
            filings=[], now=dt.datetime.fromisoformat(stamp))
        return result

    return patched(bundle)


def badge_texts(freshness_block: dict, item: str) -> list[str]:
    return [b.get("text") for b in ((freshness_block.get(item) or {}).get("badges") or [])]


# ---------------------------------------------------------------------------
# ① 정상
# ---------------------------------------------------------------------------
def test_scenario_01_normal_three_clocks_are_separate():
    now = dt.datetime(2026, 12, 18, 0, 0, tzinfo=UTC)   # 금 09:00 KST = 목 19:00 ET(장 마감 후)
    close = _friday_close(now)                          # 이 시점의 가장 최근 완료 거래일(목) 16:00 ET
    bundle = fixed_bundle(price_as_of=close.isoformat(),
                          rf_quote_date=close.date().isoformat())
    block = analyse(bundle, now=now.isoformat())["freshness"]

    price, compute, treasury = block["price"], block["compute"], block["treasury"]
    assert price["state"] == "ok" and price["badges"] == []
    assert price["trade_display"].startswith("가격 ")
    assert price["trade_display"].endswith("ET (지연/종가)")   # 설계 표 §1 의 표기
    assert price["observed_display"].startswith("조회 ") and "KST" in price["observed_display"]
    # 가격 거래 시각과 조회 시각은 서로 다른 값이어야 한다(대체 금지).
    assert price["price_as_of"] and price["observed_at"] and price["price_as_of"] != price["observed_at"]
    assert compute["display"].startswith("계산 ") and compute["cache_label"] == "신규"
    assert treasury["quote_display"] == f"10년물 {close.date().isoformat()} 고시"
    assert block["filings"]["companyfacts"]["state"] == "ok"


# ---------------------------------------------------------------------------
# ② 주말·휴장 — 토요일 고정 입력에서 가격 stale 배지 없음
# ---------------------------------------------------------------------------
def test_scenario_02_weekend_price_is_friday_close_without_stale_badge():
    saturday = dt.datetime(2026, 12, 19, 12, 0, tzinfo=UTC)      # 토 21:00 KST
    friday = dt.datetime(2026, 12, 18, 21, 0, tzinfo=UTC)        # 금 16:00 ET
    bundle = fixed_bundle(price_as_of=friday.isoformat(),
                          rf_quote_date="2026-12-18",
                          observed_at=saturday.isoformat())
    block = analyse(bundle, now=saturday.isoformat())["freshness"]

    price = block["price"]
    assert freshness.expected_trade_date(now=saturday) == dt.date(2026, 12, 18)
    assert price["expected_trade_date"] == "2026-12-18"
    assert price["trade_date"] == "2026-12-18"
    assert price["stale"] is False
    assert price["state"] == "ok"
    assert "가격 오래됨" not in badge_texts(block, "price")
    # 4단계 보수(Dot 지적 1-2): '직전 종가'라는 문구만으로 휴장으로 넘기지 않는다.
    # 실제 거래일(금 12/18)인데 최신 종가가 빠진 입력이면 stale 이다.
    missing = fixed_bundle(price_as_of="2026-12-17T21:00:00+00:00", observed_at=saturday.isoformat())
    missing["status"]["market_price"]["note"] = "휴장 — 직전 거래일 종가"
    missing_block = analyse(missing, now=saturday.isoformat())["freshness"]
    assert missing_block["price"]["stale"] is True
    assert "데이터 누락" in (missing_block["price"]["stale_reason"] or "")


# ---------------------------------------------------------------------------
# ③ 캐시 재조회 — 세 시각은 그대로, 캐시 표시만 다르다
# ---------------------------------------------------------------------------
class _MemoryCache:
    def __init__(self):
        self.store: dict[str, dict] = {}

    def get(self, key: str, ttl: int):
        payload = self.store.get(key)
        return {**payload, "cached": True} if payload else None

    def set(self, key: str, payload: dict) -> None:
        self.store[key] = payload

    def get_any(self, key: str):
        payload = self.store.get(key)
        if payload is None:
            return None, None
        return {**payload, "cached": True}, freshness.age_seconds(payload.get("generated_at"))

    def age_seconds(self, key: str):
        return 1.0 if key in self.store else None

    def clear(self) -> None:
        self.store.clear()


@pytest.fixture()
def memory_client(monkeypatch):
    analyze_cache, screen_cache = _MemoryCache(), _MemoryCache()
    monkeypatch.setattr(cache_module, "analyze_cache", analyze_cache)
    monkeypatch.setattr(cache_module, "screen_cache", screen_cache)
    monkeypatch.setattr(service, "cache", cache_module)
    monkeypatch.setattr(service.edgar, "resolve_ticker",
                        lambda ticker, refresh=False: ({"cik": 999999, "title": "Test Fixture Inc."},
                                                       {"api_status": "cached"}))
    monkeypatch.setattr(service.edgar, "load_ticker_index",
                        lambda refresh=False: ({"TEST": {"cik": 999999, "title": "Test Fixture Inc."}},
                                               {"api_status": "cached", "source": "test"}))
    calls = {"n": 0}

    def build(ticker, refresh=False, **kwargs):
        calls["n"] += 1
        stamp = "2026-12-18T00:00:00+00:00"
        return fixed_bundle(price_as_of="2026-12-18T21:00:00+00:00",
                            rf_quote_date="2026-12-18",
                            observed_at=stamp if calls["n"] == 1 else "2026-12-18T03:00:00+00:00")

    monkeypatch.setattr(service.data, "build_company_data", build)
    monkeypatch.setattr(service.sources, "summary_for",
                        lambda ticker, cik, as_of=None, **kw: {
                            "sources_endpoint": "/api/sources/TEST", "as_of": as_of,
                            "latest_10k": None, "latest_10q": None, "citation_count": None,
                            "verified_count": None, "not_evaluable_count": None,
                            "citations_status": "not_generated",
                            "submissions_api_status": "cached",
                            "submissions_fetched_at": "2026-12-17T21:00:00+00:00",
                            "submissions_observed_at": "2026-12-18T00:00:00+00:00",
                            "submissions_ttl_seconds": config.TTL_SUBMISSIONS,
                            "note": "TEST_FIXTURE"})
    return TestClient(app), calls


def test_scenario_03_cache_hit_keeps_three_clocks(memory_client):
    client, calls = memory_client
    first = client.get("/api/analyze/TEST").json()
    second = client.get("/api/analyze/TEST").json()

    # 세 시각(가격 거래 시각 · 계산 시각)은 그대로, 캐시 표시만 다르다.
    assert first["freshness"]["price"]["price_as_of"] == second["freshness"]["price"]["price_as_of"]
    assert first["generated_at"] == second["generated_at"]
    assert second["cached"] is True
    assert second["freshness"]["compute"]["cache_label"] == "캐시"
    assert first["freshness"]["compute"]["cache_label"] == "신규"
    assert second["freshness"]["price"]["price_as_of"] == "2026-12-18T21:00:00+00:00"
    assert calls["n"] == 1   # 두 번째 호출은 재계산하지 않았다
    # 점수·판정은 완전히 동일하다.
    assert first["verdict"] == second["verdict"]


def test_scenario_03b_companyfacts_cache_time_is_not_observed_time():
    """7일 캐시를 써도 '원본 수신 시각'과 '이번 조회 시각'이 구분돼 보인다."""
    now = dt.datetime(2026, 12, 18, 0, 0, tzinfo=UTC)
    bundle = fixed_bundle(price_as_of="2026-12-18T21:00:00+00:00", rf_quote_date="2026-12-18",
                          sec_api_status="cached",
                          sec_fetched_at="2026-12-15T09:34:05+00:00",
                          observed_at="2026-12-18T00:00:00+00:00")
    block = freshness.build_freshness(bundle, "2026-12-18T00:00:00+00:00", now=now)
    companyfacts = block["filings"]["companyfacts"]
    assert companyfacts["fetched_at"] == "2026-12-15T09:34:05+00:00"
    assert companyfacts["observed_at"] == "2026-12-18T00:00:00+00:00"
    assert companyfacts["fetched_display"] == "원본 수신 12-15 18:34 KST"
    assert companyfacts["observed_display"] == "조회 12-18 09:00 KST · 캐시"
    assert companyfacts["cache"]["expired"] is False       # 7일 이내 → 아직 오래되지 않음


# ---------------------------------------------------------------------------
# ④ 날짜만 있는 공시 — 00:00 을 지어내지 않는다
# ---------------------------------------------------------------------------
def test_scenario_04_date_only_filing_has_no_invented_time():
    assert freshness.filed_display("2026-11-20") == "제출 2026-11-20 (시각 미제공)"
    assert "00:00" not in freshness.filed_display("2026-11-20")
    assert freshness.period_display("2026-09-30") == "기간 2026-09-30"
    # 시각이 있는 값이면 시각을 그대로 보여 준다(ET).
    assert freshness.filed_display("2026-11-20T16:31:59+00:00").startswith("제출 2026-11-20 11:31")
    text = freshness.filing_text("2026-09-30", "2026-11-20", "10-Q", "0000354950-25-000085")
    assert text == "기간 2026-09-30 · 제출 2026-11-20 (시각 미제공) · 10-Q · accn 0000354950-25-000085"

    bundle = fixed_bundle(price_as_of="2026-12-18T21:00:00+00:00", rf_quote_date="2026-12-18")
    block = freshness.build_freshness(
        bundle, "2026-12-18T00:00:00+00:00",
        filings=[{"form": "10-Q", "filed": "2026-11-20", "period_end": "2026-09-30",
                  "accession": "0000354950-25-000085"}],
        now=dt.datetime(2026, 12, 18, tzinfo=UTC))
    item = block["filings"]["items"][0]
    assert item["filed_display"] == "제출 2026-11-20 (시각 미제공)"
    assert item["period_display"] == "기간 2026-09-30"
    assert "00:00" not in json.dumps(item, ensure_ascii=False)
    assert "00:00" not in item["source_display"]


# ---------------------------------------------------------------------------
# ⑤ 하나만 오래된 경우 — 그 항목에만 배지
# ---------------------------------------------------------------------------
def test_scenario_05_only_price_is_stale(monkeypatch):
    now = dt.datetime(2026, 12, 18, 0, 0, tzinfo=UTC)
    old_price = "2026-12-06T21:00:00+00:00"        # 10일 전
    bundle = fixed_bundle(price_as_of=old_price, rf_quote_date="2026-12-18",
                          sec_api_status="cached",
                          sec_fetched_at="2026-12-17T12:00:00+00:00")
    block = freshness.build_freshness(bundle, "2026-12-18T00:00:00+00:00",
                                      now=now)
    assert block["price"]["stale"] is True
    assert badge_texts(block, "price") == ["가격 오래됨"]
    # 공시·계산에는 배지가 없어야 한다(전체 화면을 stale 로 칠하지 않는다).
    assert block["filings"]["companyfacts"]["stale"] is False
    assert block["filings"]["companyfacts"]["badges"] == []
    assert block["compute"]["stale"] is False
    assert block["compute"]["badges"] == []
    assert block["treasury"]["stale"] is False

    # 반대로 공시 캐시만 오래된 경우(7일 TTL 경과 + 재조회 실패)는 공시에만 붙는다.
    fresh_price = fixed_bundle(price_as_of="2026-12-18T21:00:00+00:00",
                               rf_quote_date="2026-12-18",
                               sec_api_status="stale_cache",
                               sec_fetched_at="2026-12-01T00:00:00+00:00")
    other = freshness.build_freshness(fresh_price, "2026-12-18T00:00:00+00:00", now=now)
    assert other["price"]["badges"] == []
    assert other["filings"]["companyfacts"]["stale"] is True
    assert "공시 캐시 오래됨" in other["filings"]["companyfacts"]["badges"][0]["text"]


def test_scenario_05b_compute_stale_only_when_recompute_failed():
    now = dt.datetime(2026, 12, 18, 0, 0, tzinfo=UTC)
    old = "2026-12-15T00:00:00+00:00"          # 6시간 TTL 을 넘긴 계산 결과
    fresh_block = freshness.compute_freshness(old, now=now, kind="analyze")
    assert fresh_block["age_seconds"] > config.TTL_ANALYZE
    assert fresh_block["stale"] is False       # TTL 만 지났다고 오래됐다고 하지 않는다
    stale_block = freshness.compute_freshness(
        old, now=now, kind="analyze",
        cache={"hit": True, "recompute_failed": True, "expired": True})
    assert stale_block["stale"] is True
    assert stale_block["cache_label"] == "캐시(재계산 실패)"
    assert stale_block["badges"][0]["text"] == "계산 결과 오래됨"


# ---------------------------------------------------------------------------
# ⑥ 시각 누락 — 다른 시각으로 대체하지 않는다
# ---------------------------------------------------------------------------
def test_scenario_06_missing_price_time_is_unverified_not_substituted():
    bundle = fixed_bundle(price_as_of=None, observed_at="2026-12-18T00:00:00+00:00",
                          rf_quote_date="2026-12-18", price=100.0)
    block = freshness.build_freshness(bundle, "2026-12-18T00:00:00+00:00",
                                      now=dt.datetime(2026, 12, 18, tzinfo=UTC))
    price = block["price"]
    assert price["trade_display"] == "가격 시각 미확인"
    assert price["unverified"] is True
    assert price["stale"] is False                     # 미확인과 오래됨은 다른 상태
    assert badge_texts(block, "price") == ["가격 시각 미확인"]
    # 조회 시각은 따로만 표기되고, 가격 시각 자리에 들어가지 않는다.
    assert price["observed_display"].startswith("조회 12-18")
    assert "12-18" not in price["trade_display"]
    assert price["badges"][0]["kind"] == "unverified"

    # 계산 시각이 없으면 '계산 시각 미확인' — 생성 시각을 지어내지 않는다.
    compute = freshness.compute_freshness(None, now=dt.datetime(2026, 12, 18, tzinfo=UTC))
    assert compute["display"] == "계산 시각 미확인"
    assert compute["badges"][0]["kind"] == "unverified"


# ---------------------------------------------------------------------------
# 계약 점검: is_delayed 는 시세·금리 모두 반영, 판정 필드는 불변
# ---------------------------------------------------------------------------
def test_delay_contract_reports_mismatch_without_changing_scores():
    bundle = fixed_bundle(price_as_of="2026-12-18T21:00:00+00:00", rf_quote_date="2026-12-18",
                          is_delayed=False)
    result = analyse(bundle, now="2026-12-18T00:00:00+00:00")
    block = result["freshness"]["is_delayed"]
    assert block["price_is_delayed"] is False
    assert block["contract_match"] is True
    # meta.is_delayed 계약 필드는 그대로 두고, 시세·금리 종합값을 따로 노출한다.
    assert "combined_is_delayed" in block
    assert result["verdict"]["label"] in {"PASS", "WATCH", "HOLD", "FAIL"}


def test_screen_stale_fallback_keeps_previous_rows_only_when_rescan_fails():
    """스캔 30분 TTL 경과 후 재스캔이 전부 실패하면 예전 결과를 `계산 결과 오래됨`으로 돌려준다."""

    class _ScreenCache:
        def __init__(self, payload):
            self.payload = payload

        def get(self, key, ttl):
            return None            # TTL 경과

        def get_any(self, key):
            return dict(self.payload, cached=True), 7200.0

        def set(self, key, payload):
            raise AssertionError("재스캔 전부 실패 시 빈 결과를 캐시에 덮어쓰면 안 된다")

        def age_seconds(self, key):
            return 7200.0

    old_row = {"ticker": "OLD", "label": "HOLD", "total_score": None,
               "quality_score": 81.74, "valuation_score": None, "safety_margin": None,
               "reason_codes": ["OE_UNVERIFIED"], "price": 100.0, "market_cap": 1e11}
    payload = {"generated_at": "2026-12-16T00:00:00+00:00", "formula_version": config.FORMULA_VERSION,
               "universe": ["OLD"], "scanned": 1, "failed": [], "rows": [old_row],
               "as_of_note": "TEST_FIXTURE", "disclaimer": "TEST_FIXTURE"}

    import screener_v3.service as service_module

    monkey = pytest.MonkeyPatch()
    monkey.setattr(service_module.cache, "screen_cache", _ScreenCache(payload))

    def failing(ticker, **kwargs):
        raise service_module.ServiceError("UPSTREAM_FAILED", 502, "TEST_FIXTURE 원천 실패")

    monkey.setattr(service_module, "analyze_ticker", failing)
    try:
        result = service_module.screen_universe(limit=5, sort="score", tickers=["OLD"])
    finally:
        monkey.undo()
    assert result["cached"] is True
    assert [row["ticker"] for row in result["items"]] == ["OLD"]      # 예전 결과 유지
    assert result["freshness"]["compute"]["stale"] is True
    assert result["freshness"]["compute"]["cache_label"] == "캐시(재계산 실패)"
    assert result["freshness"]["compute"]["badges"][0]["text"] == "계산 결과 오래됨"
    assert result["failed"][0]["code"] == "UPSTREAM_FAILED"         # 실패도 함께 남긴다


def test_freshness_block_does_not_change_scores():
    """4단계 블록을 붙여도 판정·점수·DCF 는 같은 입력에서 완전히 동일하다."""
    bundle = fixed_bundle(price_as_of="2026-12-18T21:00:00+00:00", rf_quote_date="2026-12-18")
    baseline = math_engine.analyze(copy.deepcopy(bundle))
    with_block = analyse(copy.deepcopy(bundle))
    for key in ("scores", "verdict", "metrics", "moat", "gate"):
        assert baseline[key] == with_block[key]
    assert baseline["valuation"]["dcf"] == with_block["valuation"]["dcf"]
    # 표시 블록(freshness)과 생성 시각만 다르고 나머지 응답은 같다.
    strip = lambda payload: {k: v for k, v in payload.items()
                             if k not in ("freshness", "generated_at")}
    assert strip(baseline) == strip(with_block)
    assert "freshness" in with_block
