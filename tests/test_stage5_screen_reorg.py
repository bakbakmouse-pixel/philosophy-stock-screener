"""5단계 PC·모바일 화면 개편 — 정적 UI 계약·라우팅·정직성·사례 카드 API 테스트.

실제 브라우저 조작·넓이 검사는 `scripts/stage5_verify_ui.py`(Playwright)가 담당하고,
이 파일은 pytest 안에서 고정하는 구조 계약만 확인한다(네트워크 없음).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api_v3.app as app_module
from api_v3.app import INDEX_FILE, create_app
from screener_v3 import config

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage5_virtual_inputs as V  # noqa: E402

ROOT = Path(config.ROOT)
HTML = INDEX_FILE.read_text(encoding="utf-8")

EXPECTED_NAV = [
    ("기업 발굴", ["새 후보 찾기", "스캔 결과", "관심목록"]),
    ("기업 분석", ["한눈에 보기", "핵심 재무·연도별 추세", "가격·차트", "원공시·검산", "반대 근거·다음 확인"]),
    ("판단 기록", ["저장한 투자 논지", "새 공시 이후 달라진 점", "과거 사례 2024 HD·LOW", "2026 Q3 스냅샷"]),
    ("도움말", ["검증 등급", "계산 규칙", "라이선스"]),
]


def _nav_html() -> str:
    match = re.search(r'<nav class="side-nav"[^>]*>(.*?)</nav>', HTML, re.S)
    assert match, "side-nav 가 없습니다"
    return match.group(1)


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


# ---------------------------------------------------------------------------
# 1. 메뉴 구조 — PC 좌측 고정 / 모바일 접는 메뉴, 이름·순서 완전 동일
# ---------------------------------------------------------------------------
def test_side_nav_has_exact_groups_names_and_order():
    nav = _nav_html()
    groups = re.findall(r'<div class="nav-group[^"]*"[^>]*aria-labelledby="([^"]+)">(.*?)</div>', nav, re.S)
    assert [g[0] for g in groups] == ["nav-title-discover", "nav-title-analysis", "nav-title-journal", "nav-title-help"]
    for (_, expected), (_, body) in zip(EXPECTED_NAV, groups):
        labels = re.findall(r'data-nav-route="[^"]+"[^>]*>([^<]+)</a>', body)
        assert labels == expected


def test_routes_in_nav_match_expected_screens():
    nav = _nav_html()
    routes = re.findall(r'data-nav-route="([^"]+)"', nav)
    assert routes == [
        "discover/new", "discover/results", "discover/watchlist",
        "analysis/overview", "analysis/financials", "analysis/price", "analysis/evidence", "analysis/counter",
        "journal/saved", "journal/changes", "journal/case2024", "journal/q3-2026",
        "help/verification", "help/calculations", "help/license",
    ]
    # 14개 세부 화면(발굴3·분석5·기록3·도움말3) + 별도 항목 2026 Q3 스냅샷 = 15항목
    assert len(routes) == 15


def test_help_menu_is_visually_separated_secondary_and_ops_has_no_entry_link():
    nav = _nav_html()
    assert 'class="nav-group nav-help"' in nav
    assert "보조 메뉴" in nav
    # 운영 진단은 14개 메뉴 밖 — 사이드 메뉴에 없다
    assert "ops" not in nav and "운영 진단" not in nav
    # Dot 지적 3건-②: 실제 운영자 인증이 없으므로 공개 화면(메뉴·푸터 포함)에 #/ops 진입 링크가 0건이다
    assert 'href="#/ops"' not in HTML and 'data-nav-route="ops"' not in HTML
    assert "footer-ops" not in HTML and "운영 진단(운영자)" not in HTML


def test_pc_sidebar_and_mobile_drawer_controls_exist():
    assert 'id="side-nav"' in HTML and 'id="menu-toggle"' in HTML
    assert 'id="nav-backdrop"' in HTML
    assert 'aria-controls="side-nav"' in HTML and 'aria-expanded="false"' in HTML
    assert "position: sticky" in HTML          # PC 좌측 고정 메뉴·헤더
    assert "translateX(-105%)" in HTML          # 모바일 접는 드로어(기본 닫힘)
    assert "@media (max-width: 900px)" in HTML
    assert "Esc" in HTML or "Escape" in HTML


def test_old_tab_page_and_fixed_banner_removed():
    # 5단계: 선택한 화면만 표시(긴 페이지 탭 전환 금지), 전역 배너는 도움말>계산 규칙으로 이동(AM-01)
    assert 'id="fixed-banner"' not in HTML
    assert 'data-tab="screen"' not in HTML and 'id="panel-screen"' not in HTML
    assert "가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설" in HTML
    # 선택한 화면만 렌더한다(단일 #view 컨테이너)
    assert re.search(r'<main id="view"[^>]*></main>', HTML)


# ---------------------------------------------------------------------------
# 2. History API 라우팅·뒤로 가기 상태 복원·수치 → 원공시·검산
# ---------------------------------------------------------------------------
def test_history_api_routing_without_browser_storage():
    assert "history.pushState" in HTML and "history.replaceState" in HTML
    assert 'window.addEventListener("popstate"' in HTML
    assert "localStorage" not in HTML and "sessionStorage" not in HTML
    assert "Math.random" not in HTML
    assert "<script src=" not in HTML and "cdn." not in HTML


def test_every_route_is_rendered_in_router():
    route_screens = ["discover/new", "discover/results", "discover/watchlist",
                     "analysis/overview", "analysis/financials", "analysis/price", "analysis/evidence", "analysis/counter",
                     "journal/saved", "journal/changes", "journal/case2024", "journal/q3-2026",
                     "help/verification", "help/calculations", "help/license", "ops"]
    for screen in route_screens:
        assert f'"{screen}"' in HTML, screen
        assert f's === "{screen}"' in HTML or f"'{screen}'" in HTML, screen
    # 모든 화면 제목이 SCREEN_TITLES 에 있다
    for title in ["새 후보 찾기", "스캔 결과", "관심목록", "한눈에 보기", "핵심 재무·연도별 추세", "가격·차트",
                  "원공시·검산", "반대 근거·다음 확인", "저장한 투자 논지", "새 공시 이후 달라진 점",
                  "과거 사례 2024 HD·LOW", "2026 Q3 스냅샷", "검증 등급", "계산 규칙", "라이선스", "운영 진단"]:
        assert title in HTML, title


def test_metric_click_deep_links_to_evidence_and_highlights():
    assert "data-metric-key" in HTML and "data-evidence-metric" in HTML
    assert "function openEvidenceMetric" in HTML and "function highlightMetric" in HTML
    assert 'navigate("analysis/evidence"' in HTML
    # 연간 수치는 지표(metric) + 회계연도(fy)를 함께 넘겨 해당 연도 행을 강조한다(Dot 지적 3건-①)
    assert "function annualMetricBtn" in HTML and 'data-metric-year="' in HTML
    assert "data-evidence-row" in HTML and "function annualAccnState" in HTML
    assert "highlightMetric(route.params.metric, route.params.fy)" in HTML
    # 결과 표 행은 마우스·키보드 모두 연다(Dot 2-② 지적 반영)
    assert 'tabindex="0"' in HTML and 'matches("tr.clickable[data-ticker]")' in HTML
    # 뒤로 가기 복원: 필터·정렬·스크롤·마지막 티커를 history state/resultsView 로 보존
    assert "resultsView" in HTML and "resultsRestoreScroll" in HTML and "fromPop" in HTML
    assert "last-viewed" in HTML


# ---------------------------------------------------------------------------
# 3. 화면 규칙·정직성 (한눈에 보기 4블록, 미연결 N/A, 2026 Q3 분리)
# ---------------------------------------------------------------------------
def test_overview_has_exactly_four_blocks():
    for marker in ["id=\"overview-company\"", "id=\"overview-why\"", "id=\"overview-price\"", "id=\"overview-counter\""]:
        assert marker in HTML, marker
    assert "① 무슨 회사" in HTML and "② 왜 후보/관찰" in HTML
    assert "③ 가격 판단 가능 여부" in HTML and "④ 가장 큰 반론·다음 확인" in HTML
    # 정성 반론·다음 확인은 일반 종목 응답에 없으므로 지어내지 않고 N/A 로 표시
    assert "strongest_counterargument 필드가 없습니다" in HTML
    assert "next_quarter_checks 필드는 일반 종목 응답에 없습니다" in HTML


def test_disconnected_features_are_reported_as_not_connected():
    assert "관심목록 — 미연결(" in HTML
    assert "가격 이력·캔들 차트 — 미연결(" in HTML
    assert "임의 종목 발굴(새 아이디어 탐색)은 서버에 전용 API가 없어" in HTML
    # 연간 손익·현금흐름 공시 accn 미제공도 미확인으로 명시
    assert "accn(접수번호)이 없어" in HTML


def test_three_clocks_and_stale_unverified_rules_kept():
    assert "function threeClocksCard" in HTML
    assert "오래됨(stale)" in HTML or "오래됨(stale)은" in HTML
    assert "미확인" in HTML
    assert "가격 시각 미확인" in HTML and "계산 시각 미확인" in HTML
    # 배지 문구는 서버 freshness.badges[].text 를 그대로 렌더한다(하드코딩 아님)
    assert "item && item.text ? item.text" in HTML
    assert "stale_cache" in HTML and "재계산 실패" in HTML
    assert "제출 \" + text.trim() + \" (시각 미제공)" in HTML
    assert "freshBadges" in HTML and "stateBadge" in HTML


def test_q3_snapshot_only_uses_approved_values_and_is_separated():
    # 승인된 10-Q 스냅샷 실측값
    for token in ["43,398M", "22,756M", "5,479M", "2,575M", "12.63%", "11.32%",
                  "12,817M", "7,026M", "996M주", "560M주", "$12.87/주", "$12.55/주",
                  "0001628280-26-075287", "0000060667-26-000130"]:
        assert token in HTML, token
    # 미확인 항목은 표시 대상에서 제외한다고 명시
    assert "비교매출·거래건수/티켓·조정 EPS·연간 가이던스·종가·배수" in HTML
    assert "표시하지 않습니다" in HTML
    # 2024 동결 사례와 분리
    assert "날짜 붙은 별도 스냅샷" in HTML
    assert "2024년 HD·LOW 동결 사례 및 현재 판정과 분리" in HTML


def test_case_2024_screen_uses_single_source_and_marks_frozen_dates():
    assert "/api/case-cards" in HTML
    assert "A(2023-04-28) → B(2024-04-30) 동결 사례" in HTML
    assert "현재 판정이 아닙니다" in HTML
    assert "out/case_cards.json" in HTML
    assert "strongest_counterargument" in HTML and "next_quarter_checks" in HTML


# ---------------------------------------------------------------------------
# 4. 보안·공개 화면 노출 금지
# ---------------------------------------------------------------------------
def test_public_screens_do_not_expose_edgar_contact_or_server_paths():
    # EDGAR_IDENTITY 연락처 원문·서버 절대경로를 공개 화면 텍스트로 넣지 않는다
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", HTML)
    assert "/workspace" not in HTML and "/home/" not in HTML
    # 운영 진단 상세는 렌더 자체를 하지 않는다(차단 안내·상태 카드·서버 정보 없음)
    assert "function renderOps" in HTML and 'id="ops-gate"' in HTML
    assert "운영자 인증 필요" in HTML
    assert "edgar_identity.status" not in HTML and "edgar_identity.warning" not in HTML
    assert "identity.identity" not in HTML and "function maskPath" not in HTML
    assert "Journal 경로(파일명만)" not in HTML and "ops-refresh" not in HTML
    # 미인증 진입을 풀어 주는 버튼/상태가 없다(승인 범위 밖 인증 시스템 미구현)
    assert 'id="ops-unlock"' not in HTML and "opsUnlocked" not in HTML


def test_legacy_security_ui_contract_kept():
    assert 'id="journal-token"' in HTML and 'type="password"' in HTML
    assert 'id="journal-write-mode"' in HTML
    assert 'headers["Authorization"] = "Bearer " + state.writeToken' in HTML
    for text in ("인증 필요", "읽기 전용", "WRITE_READ_ONLY", "서버 오류", "SCREENER_JOURNAL_PATH", "WRITE_AUTH_REQUIRED"):
        assert text in HTML, text
    assert ".badge.value_present" in HTML
    assert "VERIFICATION_STATUS_LABELS" in HTML and "값 있음·미검증" in HTML
    assert "verificationBadge" in HTML and "value_present" in HTML


# ---------------------------------------------------------------------------
# 5. /api/case-cards — 단일 데이터 원본(out/case_cards.json) 읽기 전용
# ---------------------------------------------------------------------------
def test_case_cards_endpoint_returns_single_source(client: TestClient):
    response = client.get("/api/case-cards")
    assert response.status_code == 200
    body = response.json()
    assert body["schema_version"] == "case-cards-2.0.1"
    assert len(body["cards"]) == 2
    symbols = {card["symbol"] for card in body["cards"]}
    assert symbols == {"HD", "LOW"}
    for card in body["cards"]:
        assert card["observation_dates"]["B"]["trading_date"] == "2024-04-30"
        assert "strongest_counterargument" in card and "next_quarter_checks" in card
    # /api 정보 목록에도 추가된 읽기 전용 엔드포인트가 보인다
    info = client.get("/api").json()
    assert "/api/case-cards" in info["endpoints"]


def test_case_cards_endpoint_404_when_file_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "CASE_CARDS_FILE", tmp_path / "missing_case_cards.json")
    with TestClient(create_app()) as test_client:
        response = test_client.get("/api/case-cards")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CASE_CARDS_NOT_FOUND"


# ---------------------------------------------------------------------------
# 6. Dot 지적 3건 회귀 — ① 연간 클릭(지표+회계연도 → 연도 행 강조·원공시 미확인)
# ---------------------------------------------------------------------------
def _annual_card_block() -> str:
    start = HTML.index("const annualDefs = [")
    end = HTML.index("const ttmMetrics = ttm.per_metric", start)
    return HTML[start:end]


def test_annual_value_click_carries_metric_and_fiscal_year_to_evidence_row():
    # 재무 표의 연간 셀은 회계연도(data-metric-year)를 함께 넘긴다
    assert 'data-metric-year="' in HTML
    assert "data-metric-year" in HTML.split("document.addEventListener(\"click\"")[1]
    assert "openEvidenceMetric(key, fy)" in HTML
    assert "if (fy) params.fy = String(fy).slice(0, 10);" in HTML
    # 증거 화면 연도 행: data-evidence-row="<metric>|<fy>" + tabindex + 포커스 가능
    block = _annual_card_block()
    assert 'data-evidence-row="' in block and 'tabindex="-1"' in block
    assert 'String(key + "|" + year)' in HTML
    # 정확한 행 강조: .highlighted + scrollIntoView + focus
    assert 'row.classList.add("highlighted")' in HTML
    assert 'row.scrollIntoView({ block: "center" })' in HTML
    assert 'row.focus({ preventScroll: true })' in HTML
    # 이전 강조는 해제되고, 연도 행이 없으면 다른 행으로 대신 가지 않고 미확인을 남긴다
    assert 'document.querySelectorAll(".highlighted").forEach(function (el) { el.classList.remove("highlighted"); });' in HTML
    assert "이 응답에 해당 연도 행이 없습니다" in HTML


def test_annual_accn_link_only_from_response_annual_filing_or_dropped():
    block = _annual_card_block()
    # 연간 공시 링크 판정은 응답의 값-출처 쌍(__accn·__form·__period_end)만 본다
    for token in ('year[field + "__accn"]', 'year[field + "__form"]', 'year[field + "__period_end"]'):
        assert token in HTML, token
    assert 'const ANNUAL_FORMS = ["10-K", "10-K/A"];' in HTML
    assert "period_mismatch" in HTML and "quarterly_source" in HTML and "unverified" in HTML
    # 접수번호가 없거나 연간 공시가 아니면 '원공시 미확인' — 최신 분기·TTM 공시로 대체하지 않는다
    assert "원공시 미확인" in block and "내렸음" in HTML
    assert "accnLink(state.accn, cik)" in block
    assert "ttmMetrics" not in block and "ttm.per_metric" not in block and "ttmRows" not in block
    # 연간 현금(잔액)도 같은 규칙 + 분기 출처면 링크·검증 배지를 내린다
    assert '"annual_cash", "현금(연도 말)", "cash"' in block
    assert "cash__accn" in block
    assert "cashDowngrade" in HTML
    # 현금 근거 카드의 채택 출처 검증은 §10 규칙(cashSourceState)이 따른다
    assert "cashSourceState" in HTML and "CASH_ANNUAL_BASES.indexOf(basis) >= 0" in HTML
    assert 'badge("내렸음 · 미확인", "mismatch")' in HTML


# ---------------------------------------------------------------------------
# 7. Dot 지적 3건 회귀 — ② 미인증 #/ops 는 차단 안내만
# ---------------------------------------------------------------------------
def test_ops_route_shows_only_block_notice_without_operator_auth():
    start = HTML.index("function renderOps() {")
    end = HTML.index("/* ---------- 원문 인용 (/api/sources) ---------- */")
    body = HTML[start:end]
    for leaked in ("edgar_identity", "write_protection", "maskPath", "ops-refresh", "ops-unlock",
                   "schema_version", "journal_path", "state.health", "JSON.stringify(targets"):
        assert leaked not in body, leaked
    assert "운영자 인증 필요" in body and "운영자 인증은 이번 단계 승인 범위 밖" in body
    # 라우터는 여전히 ops 를 차단 화면으로 렌더한다(주소 직접 진입)
    assert 'else if (s === "ops") html = renderOps();' in HTML


# ---------------------------------------------------------------------------
# 8. Dot 지적 3건 회귀 — ③ FCF 대리지표 / 공시 근거 Owner Earnings / DCF 입력 구분
def test_fcf_proxy_owner_earnings_and_dcf_input_are_distinguished():
    for token in ("FCF 대리지표", "Owner Earnings (공시 근거)", "oe_1986",
                  "OCF TTM − CapEx TTM(1986 Owner Earnings 아님)", "9M FCF 대리지표 (OCF − CapEx)"):
        assert token in HTML, token
    # OCF−CapEx 를 'Owner Earnings' 또는 'FCF' 단독으로 부르지 않는다
    assert "Owner Earnings (OCF−CapEx)" not in HTML
    assert '"Owner Earnings(TTM)"' not in HTML
    # 공시 근거를 갖춘 Owner Earnings 는 별도 행(응답의 oe_1986)으로만 표시한다
    assert "[\"Owner Earnings (공시 근거)\"" in HTML
    assert "유지 CapEx·유지 운전자본의 공시 근거" in HTML


# ---------------------------------------------------------------------------
# 9. 기준 DCF 입력 = valuation.dcf.cash_flow_inputs.oe_1986_5y_average
#    (OCF−CapEx TTM 은 참고용 FCF 대리지표 — DCF 입력 아님)
# ---------------------------------------------------------------------------
def _screen_block(start_marker: str, end_marker: str) -> str:
    start = HTML.index(start_marker)
    return HTML[start:HTML.index(end_marker, start)]


def test_dcf_base_input_is_oe_1986_5y_average_in_all_four_screens():
    assert "기준 DCF 입력: 1986 OE 5년 평균" in HTML
    assert "참고용 FCF 대리지표: OCF−CapEx TTM" in HTML
    assert "valuation.dcf.cash_flow_inputs.oe_1986_5y_average" in HTML
    # 없는 구버전 필드(assumptions.owner_earnings_ttm)를 기준 DCF 입력으로 쓰지 않는다
    assert not re.search(r"fmtMoney\(assumptions\.owner_earnings_ttm\)", HTML)
    old_field = [m.start() for m in re.finditer(r"assumptions\.owner_earnings_ttm(?!_proxy)", HTML)]
    assert old_field, "구버전 필드 미사용 사실을 화면에 밝혀야 함"
    for pos in old_field:
        # 남은 언급은 모두 설명(<code>…</code>)이며 값 참조가 아니다
        assert HTML.rfind("<code>", 0, pos) > HTML.rfind("</code>", 0, pos), HTML[pos - 80:pos + 40]
    assert "assumptions.owner_earnings_ttm_proxy_a" in HTML
    # DCF 입력을 FCF 대리지표로 부르던 문구를 남기지 않는다
    for wrong in (
        "DCF 입력 — FCF 대리지표 TTM(OCF TTM − CapEx TTM)",
        "DCF 입력 = FCF 대리지표(TTM)",
        "FCF 대리지표 (TTM) · DCF 입력",
        "FCF 대리지표 (TTM · DCF 입력)",
        "FCF 대리지표(TTM) · DCF 입력",
        "외부 입력 2개(DCF 입력 FCF 대리지표 TTM",
    ):
        assert wrong not in HTML, wrong
    # 네 화면 모두 같은 기준 입력 경로를 표시한다
    price = _screen_block("function renderPrice(", "function renderEvidence(")
    financials = _screen_block("function renderFinancials(", "function renderPrice(")
    evidence = _screen_block("function renderEvidence(", "function renderCounter(")
    help_calc = _screen_block("function renderHelpCalculations(", "function renderHelpLicense(")
    for name, block in (("가격·차트", price), ("핵심 재무", financials),
                        ("원공시·검산", evidence), ("도움말", help_calc)):
        assert "valuation.dcf.cash_flow_inputs.oe_1986_5y_average" in block, name
    assert "기준 DCF 입력: 1986 OE 5년 평균" in price
    assert "참고용 FCF 대리지표: OCF−CapEx TTM" in price
    # 도움말(계산 규칙)도 1986 OE 5년 평균을 기준 입력으로 설명한다
    assert "1986 OE 평균" in help_calc and "참고용 FCF 대리지표" in help_calc


# ---------------------------------------------------------------------------
# 10. 일반 현금 근거 카드 — 같은 금액이 아니라 채택 출처로 검증한다
# ---------------------------------------------------------------------------
def test_cash_evidence_card_verifies_adopted_source_not_amount():
    rules = _screen_block("const CASH_ANNUAL_BASES", "function evidenceCardHtml(")
    for token in ("annual_fiscal_year_end_fallback", "latest_fiscal_year_end",
                  "latest_balance_sheet_snapshot", "snapshot_as_of", "snapshot_form",
                  "source_lineage", "lineageStatus", "cash__accn"):
        assert token in rules, token
    # 채택 방식에 맞는 서식·기간·접수번호가 대표 링크와 출처 배열에서 함께 확인될 때만 통과
    assert "CASH_ANNUAL_BASES.indexOf(basis) >= 0" in rules
    assert "ANNUAL_FORMS.indexOf(form) < 0" in rules
    assert "entryForm !== form || entryPeriod !== period" in rules
    assert "String(entryAccn) !== String(accn)" in rules
    # 금액 비교로 출처를 통과시키지 않는다
    assert "item.value ===" not in rules and "item.value !==" not in rules
    # 카드 렌더: 채택 출처를 확인할 수 없으면 대표 링크·출처 배열 링크·검증 배지를 모두 내린다
    assert 'key === "cash" ? cashSourceState(item, annualRows' in HTML
    card = _screen_block("function evidenceCardHtml(", "function renderEvidence(")
    assert '<span class="badge mismatch">원공시 미확인</span>' in card
    assert 'badge("내렸음 · 미확인", "mismatch")' in card
    assert "lineageText(entry, cik, !cashDowngrade)" in card
    assert "lineageText(lineage[0], cik, !cashDowngrade)" in card
    assert "linkAccn === false ? esc(entry.accn || NA) : accnLink(entry.accn, cik)" in HTML


# ---------------------------------------------------------------------------
# 11. 가상 입력/대조군 — 실제 엔진 응답으로 만든 두 경우
# ---------------------------------------------------------------------------
def test_virtual_input_annual_adopted_but_evidence_returns_excluded_quarter():
    real = V.annual_fallback_analysis()["evidence"]["metrics"]["cash"]
    assert real["value"] == pytest.approx(300e6)
    assert real["source_basis"] == "annual_fiscal_year_end_fallback"
    assert real["form"] == "10-K" and real["accn"] == V.ANN_ACCN

    virtual = V.virtual_mismatched_cash_analysis()
    cash = virtual["evidence"]["metrics"]["cash"]
    # 금액은 300 으로 같고, 채택은 연간인데 대표 링크·출처 배열이 제외된 분기(10-Q)를 가리킨다
    assert cash["value"] == pytest.approx(300e6)
    assert cash["source_basis"] == "annual_fiscal_year_end_fallback"
    assert cash["form"] == "10-Q" and cash["accn"] == V.Q_ACCN
    assert [entry["accn"] for entry in cash["source_lineage"]] == [V.Q_ACCN]
    assert all(entry["form"] == "10-Q" for entry in cash["source_lineage"])
    # 연간 시계열의 같은 기간 현금 공시 접수번호는 10-K 이다(가상 오염과 다름)
    year = next(y for y in virtual["financials"]["years"] if y["period_end"] == cash["period"])
    assert year["cash__accn"] == V.ANN_ACCN
    assert year["cash__form"] == "10-K"


def test_control_quarterly_cash_is_adopted_and_source_matches():
    cash = V.quarterly_cash_analysis()["evidence"]["metrics"]["cash"]
    assert cash["value"] == pytest.approx(7e9)
    assert cash["source_basis"] == "latest_balance_sheet_snapshot"
    assert cash["form"] == "10-Q" and cash["accn"] == V.Q_ACCN
    assert cash["period"] == cash["raw_inputs"]["snapshot_as_of"] == V.Q_PERIOD_END
    assert cash["form"] == cash["raw_inputs"]["snapshot_form"]
    assert [entry["accn"] for entry in cash["source_lineage"]] == [V.Q_ACCN]
    assert cash["lineage_status"] == "same_filing"


def test_real_engine_response_has_distinct_oe_1986_5y_average_and_fcf_proxy():
    dcf = V.fixture_analysis()["valuation"]["dcf"]
    assert dcf["status"] == "ok"
    oe = dcf["cash_flow_inputs"]["oe_1986_5y_average"]
    proxy = dcf["assumptions"]["owner_earnings_ttm_proxy_a"]
    assert oe is not None and proxy is not None and oe != proxy
    # 구버전 필드 assumptions.owner_earnings_ttm 은 실제 엔진 응답에도 없다
    assert "owner_earnings_ttm" not in dcf["assumptions"]
    assert len(dcf["oe"]["periods_used"]) == 5


def test_dashboard_is_served_with_stage5_shell(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    for marker in ['id="side-nav"', 'id="company-bar"', 'id="view"', 'id="menu-toggle"', 'id="analyze-ticker"',
                   'id="analyze-asof"', 'id="analyze-run"', 'id="screen-sort"', 'id="screen-limit"',
                   'id="journal-save"', 'id="journal-custom"', 'id="watch-run"', 'id="sources-load"']:
        assert marker in body, marker
