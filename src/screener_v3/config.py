"""v3 실시간 버핏 스크리너 — 동결된 상수·임계치·데이터 원천 등록부.

이 모듈의 숫자는 '시장 데이터'가 아니라 **규칙(rule)** 이다. 시장 데이터(재무제표·주가·금리)는
전부 `data.py` / `market.py` 가 실제 원천 API에서 받아 오고, 이 파일에는 그 값을 어떻게
판정할지만 적는다. 규칙을 바꾸면 `RULE_VERSION` / `FORMULA_VERSION` 도 같이 올린다.

원칙
----
* 없는 값을 0으로 채우지 않는다. 조회·추출 실패는 ``None`` 이고, 출력에서 ``null`` (N/A) 이다.
* 유료 API 키·결제를 쓰지 않는다. SEC EDGAR 는 공개 XBRL API(무료), 시세·금리는 Yahoo
  Finance 공개 chart 엔드포인트와 미 재무부(US Treasury) 공개 CSV(무료)만 쓴다.
* SEC 정책: 요청자를 식별하는 User-Agent 필수, 초당 8요청 이하.
"""
from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# 버전
# ---------------------------------------------------------------------------
# 3.2.0 — Source 원문 인용(/api/sources, 분석 응답의 sources_summary), /api/watch(조건 발화 워치) 추가
# 3.3.0 — 배포 패키징(CORS 환경변수·GET / 대시보드 UI·Docker)·환경변수 기본값 명세
# 3.3.1 — 공개 배포 전 보안 보강: 로컬 바인딩(127.0.0.1)·CORS 기본값(로컬 origin)·쓰기 토큰
#          (SCREENER_WRITE_TOKEN, 미설정 시 읽기 전용)·EDGAR_IDENTITY 상태 표기·Journal 오류 UI.
# 3.3.2 — 결함 2건 수정(ROIC 표준편차 페널티 스케일 0.08 통일, 커버리지 하한 미만 시
#          WATCH 이하 제한 + LOW_COVERAGE) + 수치별 source_lineage(tag·accn·form·filed·period_end).
#          기존 필드는 유지하고 source_lineage/accn/coverage_* 를 더했다.
# 3.3.3 — P0 2건(뮤즈 #194): ① 주식수 기준일 경과(MAX_SHARES_AGE_DAYS)·다중 클래스 환산 불가 시
#          시총/안전마진 N/A + PASS 차단(STALE_SHARES/MARKET_CAP_NA), ② evidence verification_status 를
#          verified / value_present / mismatch / NOT_EVALUABLE 로 분리하고 핵심 입력 결측 시
#          MISSING_CORE_INPUT + PASS 보류.
# 3.5.0 — 2단계 PASS 신뢰성(피클 단독 구현): 판정용 현금흐름을 1986 Owner Earnings(공시 근거
#          있는 유지 CapEx·유지 운전자본)로 바꾸고, 근거가 없으면 OE=N/A → PASS 보류(HOLD).
#          판정에 HOLD 범주(근거 부족/가정 민감도)·스트레스 5종·A·B 교차검증·기간 비교를 노출하고
#          dcf.oe·stress_checks·cross_check·period_checks·hold_category 필드를 더했다.
# 3.6.0 — 2단계 Dot 검수 지적 2건: ① OE 공시 근거 4중 검증(제출일·회계연도·단위 USD·필수 출처)과
#          거부 사유 필드(financials.years[].maintenance_evidence.rejected/reasons,
#          financials.oe_evidence.rejection_counts) ② 현금 값-출처 일치(evidence.metrics.cash 의
#          lineage_status·source_basis, latest_bs.cash_source, 연차 레코드의 {field}__accn/__form).
# 3.7.0 — 4단계 최신화(피클 단독 구현, 뮤즈 설계 daff755): 응답에 `freshness` 블록을 더해
#          가격 거래 시각(price_as_of)·공시 기간/제출일(period_end/filed)·계산 시각(generated_at)을
#          서로 대체하지 않고 따로 표시하고, 항목별 stale(기존 TTL 상수·거래일 비교만)과
#          시각 누락 미확인 배지를 구분한다. 판정·점수·DCF 계산은 바꾸지 않는다.
SCHEMA_VERSION = "3.7.0"
# 1.1.0 — ① 같은 최신 시점이면 개념 우선순위(영업이익 > 세전이익)가 이기도록 태그 선택 교정
#          ② 재무상태표 항목(EV·부채상환연수·자기자본)을 최신 10-Q 스냅샷 기준으로 계산
# 1.2.0 — ROIC 표준편차 페널티를 소수 단위(0.08)로 바로잡고(기존 8.0 은 100배 축소),
#          moat 커버리지 하한(잠정 0.60) 미만이면 PASS 를 막고 WATCH 이하로 제한.
# 1.5.0 — DCF 입력을 1986 OE 5년 평균(공시 근거 있는 해만)으로 고정, 민감도 5종·교차검증·
#          기간 비교를 계산하고 GP/A 설명에서 외부 원전 귀속 문구를 제거.
FORMULA_VERSION = "v3-math-1.5.0"
# 1.2.0 — PASS: base ≥ 20% + 스트레스 5종 ≥ 0% + A·B 교차검증. HOLD: 근거 부족/가정 민감도 분류.
#          확인된 게이트 FAIL 은 근거가 비어 있어도 FAIL 유지.
# 1.3.0 — OE 근거는 제출일(as_of 이전)·대상 회계연도·USD 단위·필수 출처(accn/form/filed/source)를
#          모두 통과해야 계산에 넣는다(하나라도 어긋나면 OE=N/A, FAIL 은 FAIL 유지).
# 1.4.0 — OE 근거는 **회사 일치**까지 통과해야 한다. 회사 키·CIK·티커 매칭 없는 최상위 목록은
#          전면 거부, 레코드의 `cik`(10자리 0패딩)·`ticker` 가 분석 회사와 다르면 그 레코드 거부.
#          엔진 재검증(_evidenced)도 같은 회사 대조를 다시 한다.
RULE_VERSION = "v3-rules-1.4.0"
# 1.4.0 — latest_instant_series·shares 반환에 accn 추가(수치별 출처 계보 연결).
# 1.6.0 — 운전자본 구성(매출채권·재고·매입채무) 잔액과 유지투자 근거(maintenance_evidence)를
#          연차 레코드에 붙인다. 근거 파일(SCREENER_MAINTENANCE_EVIDENCE)은 선택 입력이다.
# 1.7.0 — 잔액 값-출처 짝: 같은 기간 말 잔액이 여러 공시에 실리면 연간 공시(10-K·10-K/A)를 먼저
#          고르고(_prefer_instant), 연차 레코드에 {field}__period_end/__filed/__accn/__form 을 남긴다.
#          latest_bs.cash_source 로 현금 값의 공시(기간·서식·접수번호)를 노출한다.
DATA_VERSION = "v3-data-1.7.0"
# 공시 원문 인용 추출기 버전. 추출 규칙(섹션 탐색·발췌 절단)을 바꾸면 올린다(인용 캐시 무효화 키).
SOURCE_EXTRACT_VERSION = "sources-extract-1.3.0"

ROOT = Path(__file__).resolve().parents[2]

# ---------------------------------------------------------------------------
# 배포 환경변수 (v3.3) — 이름·기본값·필수 여부는 docs/deploy_v3.md 에 명세
# ---------------------------------------------------------------------------
CACHE_DIR_ENV = "SCREENER_CACHE_DIR"     # 선택, 기본 data/v3/cache (공시·분석·스캔 캐시 루트)
CORS_ORIGINS_ENV = "SCREENER_CORS_ORIGINS"  # 선택, 기본 로컬 개발 origin (쉼표 구분 origin 목록)
PORT_ENV = "PORT"                         # 선택, 기본 8000 (uvicorn 바인딩 포트)
HOST_ENV = "HOST"                         # 선택, 기본 127.0.0.1 (외부 노출은 명시적으로만)
WRITE_TOKEN_ENV = "SCREENER_WRITE_TOKEN"  # 선택, 미설정 = 읽기 전용(POST /api/journal 403)
DEFAULT_PORT = 8000
# 기본 바인딩은 루프백. 외부(0.0.0.0 등)로 열려면 HOST 를 명시해야 한다.
DEFAULT_HOST = "127.0.0.1"
# 기본 CORS 는 와일드카드가 아니라 로컬 개발 주소만. 외부 origin 은 SCREENER_CORS_ORIGINS 로 명시.
LOCAL_CORS_HOSTS: tuple[str, ...] = ("http://127.0.0.1", "http://localhost")
DEFAULT_CORS_ORIGINS = "http://127.0.0.1:8000,http://localhost:8000"  # 기본 포트 기준 표기(문서·로그용)
WILDCARD_ORIGIN = "*"
# CORS 허용 메서드·헤더(브라우저 프리플라이트 표준 헤더 + 우리가 실제로 쓰는 것만)
CORS_ALLOW_METHODS: tuple[str, ...] = ("GET", "POST", "OPTIONS")
CORS_ALLOW_HEADERS: tuple[str, ...] = (
    "Accept", "Accept-Language", "Authorization", "Content-Type",
    "Origin", "User-Agent", "X-Requested-With",
)

# ---------------------------------------------------------------------------
# 경로 / 캐시
# ---------------------------------------------------------------------------
_DEFAULT_CACHE_ROOT = ROOT / "data" / "v3" / "cache"


def cache_root() -> Path:
    """캐시 루트. ``SCREENER_CACHE_DIR`` 가 있으면 그 경로(배포·테스트용).

    모듈 상수(``CACHE_ROOT`` 이하 경로들)는 import 시점에 이 값으로 고정되므로
    환경변수는 **서버 프로세스를 띄우기 전에** 설정해야 한다.
    """
    value = os.environ.get(CACHE_DIR_ENV, "").strip()
    return Path(value).expanduser() if value else _DEFAULT_CACHE_ROOT


CACHE_ROOT = cache_root()
SCREEN_CACHE_DIR = CACHE_ROOT / "screen"
ANALYZE_CACHE_DIR = CACHE_ROOT / "analyze"
FACTS_CACHE_DIR = CACHE_ROOT / "companyfacts"
UNIVERSE_CACHE = CACHE_ROOT / "company_tickers.json"
LAST_BATCH_FILE = CACHE_ROOT / "last_batch.json"

# v3.2: SEC 공시 원문(submissions API + 10-K/10-Q HTML) 캐시. 재배포하지 않는다(.gitignore).
SOURCES_CACHE_DIR = CACHE_ROOT / "sources"
SOURCES_FILINGS_DIR = SOURCES_CACHE_DIR / "filings"

# 투자 Journal(판정 고정 저장). 재배포 대상이 아니므로 .gitignore 에 넣고,
# 테스트는 ``SCREENER_JOURNAL_PATH`` 환경변수로 임시 경로를 쓴다.
JOURNAL_FILE = ROOT / "data" / "v3" / "journal.json"
JOURNAL_PATH_ENV = "SCREENER_JOURNAL_PATH"

# as_of 시간축: XBRL companyfacts 는 2009년 이후 공시가 안정적이다.
AS_OF_MIN_DATE = "2009-01-01"

# TTL (초). 재무제표는 분기 단위로 바뀌고, 가격은 장중에 바뀐다.
TTL_COMPANY_FACTS = 7 * 24 * 3600      # SEC companyfacts
TTL_UNIVERSE = 7 * 24 * 3600           # 티커 ↔ CIK 매핑
TTL_PRICE = 10 * 60                    # 시세 (실시간/지연)
TTL_TREASURY = 6 * 3600                # 미 재무부 일별 금리 CSV
TTL_SPLITS = 30 * 24 * 3600            # 주식분할 이벤트(거의 안 바뀜)
TTL_ANALYZE = 6 * 3600                 # 종목 분석 결과
TTL_SCREEN = 30 * 60                   # 유니버스 스캔 결과
TTL_SUBMISSIONS = 6 * 3600             # SEC submissions API(공시 목록) — 워치가 매 주기 본다
TTL_CITATIONS = 30 * 24 * 3600         # 원문 인용(공시 내용은 바뀌지 않으므로 길게)

# ---------------------------------------------------------------------------
# SEC EDGAR 접근 정책
# ---------------------------------------------------------------------------
SEC_UA_ENV = "EDGAR_IDENTITY"
# 환경변수가 없을 때 쓰는 기본 식별자. SEC 는 '실제 연락 가능한' 주소를 요구하므로
# 이 저장소의 기존 관례(README·.env.example)와 같은 사용자 주소를 쓴다.
DEFAULT_SEC_IDENTITY = "Investment Screener (configure EDGAR_IDENTITY)"
SEC_MAX_REQUESTS_PER_SECOND = 8          # SEC 공지 상한 (초당 10 → 여유를 둔 8)
SEC_MIN_INTERVAL_SEC = 1.0 / SEC_MAX_REQUESTS_PER_SECOND
SEC_RETRY_ATTEMPTS = 4
SEC_RETRY_BACKOFF_SEC = 2.0

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
# v3.2: 공시 목록(submissions) 과 접수번호별 원문 문서. 접수번호는 하이픈을 뺀 형태로 경로에 쓴다.
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SEC_ARCHIVE_DOC_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession_nodash}/{document}"
SEC_FILING_INDEX_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession_nodash}/{accession}-index.htm"
# 원문 인용: 발췌 목표 길이(문장 경계에서 자른다)와 최소 허용 길이(이보다 짧으면 NOT_EVALUABLE)
SOURCE_EXCERPT_MIN_CHARS = 300
SOURCE_EXCERPT_MAX_CHARS = 600
SOURCE_EXCERPT_ACCEPT_CHARS = 150
SOURCE_MAX_SECTIONS_PER_FILING = 3
# v3.2 조건 발화 워치 기본 임계치(가격 변동률 ±5%)
WATCH_PRICE_THRESHOLD = 0.05

# ---------------------------------------------------------------------------
# 시세 / 금리 원천
# ---------------------------------------------------------------------------
YAHOO_CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?range={range}&interval={interval}&events=div%2Csplits"
)
YAHOO_SPLITS_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?range=10y&interval=3mo&events=split"
)
YAHOO_QUOTE_RANGE = "5d"
YAHOO_QUOTE_INTERVAL = "1d"
# as_of 시간축: 특정 날짜의 종가를 구할 때 쓰는 구간 요청(period1/period2 는 유닉스 초)
YAHOO_HISTORY_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?period1={period1}&period2={period2}&interval=1d&events=div%2Csplits"
)
YAHOO_HISTORY_INTERVAL = "1d"        # as_of 재현은 일별 봉(종가) — 실제 체결 시세와 구분한다
YAHOO_HISTORY_LOOKBACK_DAYS = 10     # as_of 가 휴장일이면 그 직전 거래일 종가를 쓴다
TREASURY_YIELD_CSV_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve"
    "&field_tdr_date_value={year}&page&_format=csv"
)
RISK_FREE_SYMBOL = "^TNX"   # Cboe 10년물 금리 지수 — 값이 곧 % (미 재무부 CSV와 교차 확인)
MARKET_USER_AGENT = "philosophy-stock-screener-v3/1.0 (research)"

# 지연 표시 기준: 마지막 체결 시각이 이보다 오래되면 '지연/종가' 로 표시한다.
DELAY_THRESHOLD_SEC = 15 * 60

# ---------------------------------------------------------------------------
# 유니버스 프리셋 (미국 대형 우량주 50종목)
#   - 금융업(은행·보험)은 매출총이익 태그가 없어 GP/A 가 구조적으로 N/A 이므로 제외했다.
#     (결제 네트워크 V·MA·AXP 는 포함: 영업이익이 공시되어 ROIC·안전마진 계산이 된다.)
#   - 티커는 SEC company_tickers.json 표기 그대로 (BRK-B 처럼 하이픈).
# ---------------------------------------------------------------------------
UNIVERSE_PRESET: tuple[str, ...] = (
    "AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA",
    "COST", "HD", "LOW", "WMT", "TGT",
    "KO", "PEP", "PG", "CL", "KMB", "MDLZ", "GIS", "ADP", "HSY",
    "JNJ", "ABT", "TMO", "MRK", "UNH",
    "MCD", "SBUX", "NKE", "DIS",
    "V", "MA", "AXP",
    "TXN", "QCOM", "ADBE", "ORCL", "CSCO", "CRM", "INTU", "AMAT",
    "CAT", "DE", "ITW", "MMM", "LMT", "GD", "UPS", "FDX", "CSX", "VZ",
)

# Opt-in fixed universe. These groups are research labels, not SEC SIC classifications.
UNIVERSE_EXPANSION: tuple[str, ...] = (
    "FAST", "GWW", "ROK", "EMR", "PH",  # Industrials
    "UNP", "NSC", "ODFL", "WAB", "EXPD",  # Rail / freight
    "XOM", "CVX", "COP", "EOG", "PSX",  # Energy
    "NEE", "SO", "DUK", "AEP", "EXC",  # Utilities
    "MNST", "PPC", "INGR", "HRL", "SJM",  # Food / beverage
    "ORLY", "AZO", "TSCO", "ROST", "TJX",  # Specialty retail
    "EW", "SYK", "BSX", "BDX", "IDXX",  # Medical equipment / diagnostics
    "NOW", "SNPS", "CDNS", "ADSK", "FTNT",  # Software
    "APD", "SHW", "ECL", "NUE", "MLM",  # Materials
    "RSG", "WM", "CTAS", "PAYX", "VRSK",  # Commercial services
)
UNIVERSE_EXPANDED = UNIVERSE_PRESET + UNIVERSE_EXPANSION


# ---------------------------------------------------------------------------
# XBRL 태그 후보 (앞에서부터 시도, 실제 사용한 태그를 출력에 기록)
# ---------------------------------------------------------------------------
FLOW_TAGS: dict[str, tuple[str, ...]] = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
    ),
    "gross_profit": ("GrossProfit",),
    "operating_income": (
        "OperatingIncomeLoss",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
    ),
    "net_income": (
        "NetIncomeLoss",
        "NetIncomeLossAvailableToCommonStockholdersBasic",
    ),
    "ocf": (
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ),
    "capex": (
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
        "PaymentsToAcquireOtherPropertyPlantAndEquipment",
        "PaymentsForCapitalImprovements",
        "PaymentsToAcquireOilAndGasProperty",
    ),
    "dividends": (
        "PaymentsOfDividendsCommonStock",
        "PaymentsOfDividends",
    ),
    "buybacks": (
        "PaymentsForRepurchaseOfCommonStock",
        "PaymentsForRepurchaseOfEquity",
    ),
    "pretax_income": (
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ),
    "tax_expense": ("IncomeTaxExpenseBenefit",),
    "depreciation": ("DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet", "Depreciation"),
    "stock_compensation": ("ShareBasedCompensation",),
    # 희석주식수는 '가중평균'(기간) 개념이라 flow 로 다룬다 (단위: shares).
    "diluted_shares": (
        "WeightedAverageNumberOfDilutedSharesOutstanding",
        "WeightedAverageNumberOfSharesOutstandingBasic",
    ),
}

SHARE_UNIT_CONCEPTS = {"diluted_shares"}

INSTANT_TAGS: dict[str, tuple[str, ...]] = {
    "total_assets": ("Assets",),
    "equity": (
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ),
    "cash": (
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
    ),
    "long_term_debt_noncurrent": (
        "LongTermDebtNoncurrent",
        "LongTermDebtAndCapitalLeaseObligations",
        "LongTermDebt",
    ),
    "long_term_debt_current": ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"),
    "short_term_debt": ("ShortTermBorrowings", "CommercialPaper", "OtherShortTermBorrowings"),
    "accounts_receivable": ("AccountsReceivableNetCurrent", "ReceivablesNetCurrent"),
    "inventory": ("InventoryNet",),
    "accounts_payable": ("AccountsPayableCurrent", "AccountsPayable"),
}

# 재무비율 평균에 쓰는 회계연도 수 (10-K 시계열 상한/하한)
MAX_YEARS = 10
MIN_YEARS_FOR_SCORING = 3

# 태그 후보 간 '최신 시점이 같다'고 볼 허용 오차(일).
#   같은 기간까지 이어지는 복수 태그 중에서는 개념 우선순위가 이긴다(예: 영업이익 > 세전이익).
#   이보다 오래 끊긴 태그는 새 태그로 교체된 것으로 보고 선택에서 뺀다(다음 후보로 폴백).
CONCEPT_FRESHNESS_TOLERANCE_DAYS = 45

# 재무상태표 스냅샷에서 항목별 잔액을 받아들이는 최대 경과일(일).
#   최신 분기(10-Q) 기준일보다 이보다 오래된 잔액(예: 2018년 단기차입, 2022년 장기부채)은
#   현재 부채·현금에 섞지 않고 N/A 로 둔다(오래된 값을 더해 '부채 0' 같은 오류를 막음).
BS_COMPONENT_MAX_AGE_DAYS = 400

# v3.3.3 P0-1: 시총 계산에 쓰는 주식수 '기준일(end) 대비 가격 기준일' 경과 허용 일수(잠정값, 확정 기준 아님).
#   계산 근거: 분기 공시 주기(약 90일) + 제출 지연(통상 45일 이내)이면 최신 주식수는 통상 135일 이내다.
#   한 분기를 건너뛴 경우(약 225일)까지 여유를 두되, 1.5년(540일)을 넘긴 주식수는 "현재 발행주식수"로
#   보지 않고 시총·안전마진을 N/A 로 둔다(예: Visa dei 표지 주식수 end 2010-01-27 → 2026년 가격 기준 약 6,167일).
#   뮤즈 #194 P0-1 은 기준을 config 상수로 분리해 노출하라고 요구했다.
MAX_SHARES_AGE_DAYS = 540

# v3.3.3 P0-2: 핵심 입력 필드 — 판정(가설 3개)의 주 지표를 계산하는 파생 입력.
#   최신 회계연도에서 하나라도 산출하지 못하면 HOLD + MISSING_CORE_INPUT.
#   과거에 값이 있더라도 최신 결측을 0이나 평균으로 메우지 않는다.
#   필드 이름은 math_engine.derive_years() 의 연차 레코드 키와 같다.
CORE_INPUT_FIELDS: tuple[str, ...] = (
    "roic",              # 가설 1 주 지표 — 세후영업이익 / 투하자본
    "gpa",               # 가설 1 보조 — 매출총이익 / 총자산 (금융업 등에서 결측)
    "opm",               # 가설 1 보조 — 영업이익률
    "roe",               # 가설 2 주 지표 — 순이익 / 평균자기자본
    "owner_earnings",    # 가설 3 주 지표 — OCF − CapEx
    "fcf_conversion",    # 가설 3 보조 — Owner Earnings / 순이익
)
CORE_INPUT_LABELS: dict[str, str] = {
    "roic": "ROIC",
    "gpa": "GP/A(매출총이익/총자산)",
    "opm": "영업이익률",
    "roe": "ROE",
    "owner_earnings": "Owner Earnings(OCF−CapEx)",
    "fcf_conversion": "FCF 전환율",
}
ANNUAL_DAYS_MIN = 340      # 52주(364일) 회계연도 허용
ANNUAL_DAYS_MAX = 385      # 53주(371일) 회계연도 허용

# ---------------------------------------------------------------------------
# 하드 필터 (Exclusion Gate) 임계치
# ---------------------------------------------------------------------------
GATE_LOSS_RATIO_MAX = 0.20          # 다년 적자 비율(적자 연수/전체 연수)이 20% 초과면 탈락
GATE_DEBT_PAYBACK_MAX = 5.0         # LongTermDebt / NetIncome > 5 → 탈락
GATE_SHARE_CAGR_MAX = 0.02          # 희석주식수 CAGR > +2%/yr → 탈락
GATE_MIN_YEARS = 5                  # 적자 비율을 판정하려면 최소 5개 회계연도
EQUITY_SHRINK_FLAG_RATIO = 0.50     # 자기자본이 기간 중 50% 넘게 줄고 자사주매입이 순이익을 넘으면 경고

# ---------------------------------------------------------------------------
# 사업의 질(해자) 점수 — 항목별 배점 합계 100
# ---------------------------------------------------------------------------
MOAT_WEIGHTS = {
    "roic": 25,
    "roe": 15,
    "gp_over_assets": 10,
    "margins": 15,
    "owner_earnings": 15,
    "shareholder_returns": 10,
    "balance_sheet": 10,
}

# ROIC 평균(%) → 만점 대비 비율. 선형 보간한다.
ROIC_CURVE = ((0.0, 0.0), (0.08, 0.25), (0.10, 0.40), (0.12, 0.55),
              (0.15, 0.75), (0.20, 0.90), (0.25, 1.0))
ROE_CURVE = ((0.0, 0.0), (0.08, 0.25), (0.12, 0.45), (0.15, 0.60),
             (0.20, 0.85), (0.25, 1.0))
GPA_CURVE = ((0.0, 0.0), (0.10, 0.20), (0.20, 0.50), (0.30, 0.70),
             (0.50, 0.90), (0.80, 1.0))
OPM_CURVE = ((0.0, 0.0), (0.05, 0.20), (0.10, 0.45), (0.15, 0.65),
             (0.20, 0.85), (0.30, 1.0))

ROIC_STDEV_PENALTY_PP = 0.08         # 표준편차(소수 단위, 0.08 = 8%p)가 이만큼이면 감점 최대치
ROIC_STDEV_MAX_PENALTY = 5.0
ROIC_MIN_FLOOR = 0.05                # 최저 ROIC 가 이보다 낮으면 추가 감점
ROIC_MIN_FLOOR_PENALTY = 3.0

MARGIN_STDEV_STABLE = 0.02           # 영업이익률 표준편차 2%p 이하면 안정
MARGIN_STDEV_WIDE = 0.08             # 8%p 이상이면 불안정
MARGIN_STABILITY_POINTS = 3.0
MARGIN_TREND_POINTS = 4.0            # 기울기(연 +0.5%p) 만점
MARGIN_TREND_FULL_SLOPE = 0.005

OE_CONVERSION_FULL = 0.90            # FCF/순이익 90% 이상이면 만점
OE_CAPEX_INTENSITY_FULL = 0.50       # CapEx/순이익 50% 이하면 만점
OE_POSITIVE_ALL_POINTS = 5.0
OE_CONVERSION_POINTS = 5.0
OE_CAPEX_INTENSITY_POINTS = 5.0

SH_RETURN_FULL = 0.50                # (배당+자사주매입)/FCF 50% 이상이면 만점
SH_RETURN_POINTS = 6.0
SH_BUYBACK_RETIRE_POINTS = 4.0       # 주식수 CAGR < -1% (소각) 보너스

BS_DEBT_POINTS = 6.0
BS_CASH_POINTS = 4.0

# ---------------------------------------------------------------------------
# 밸류에이션 (안전마진) — 모델 가정은 데이터가 아니라 '가정'이므로 여기 고정
# ---------------------------------------------------------------------------
DCF_STAGE1_YEARS = 5  # stage1 design: 5y base, 10y sensitivity
DCF_TERMINAL_GROWTH = 0.015          # 장기 성장 상한 (명목 GDP 수준)
DCF_ERP = 0.045                      # 주식 위험 프리미엄 가정
DCF_MIN_DISCOUNT = 0.08              # 할인율 하한
DCF_GROWTH_HAIRCUT = 0.60            # 과거 OE CAGR 중 이 비율만 반영 (보수적)
DCF_MAX_STAGE1_GROWTH = 0.08         # 1단계 성장률 상한
DCF_SCENARIOS = {                    # (성장 배율, 할인율 조정)
    "bear": (0.50, 0.010),
    "base": (1.00, 0.000),
    "bull": (1.25, -0.010),
}
DCF_BULL_GROWTH_CAP = 0.10
STATUTORY_TAX_RATE = 0.21            # 실효세율을 못 구할 때 쓰는 법정세율 (가정, 플래그 기록)
SAFETY_MARGIN_TARGET = 0.20          # PASS 조건 (base 안전마진 하한)

# ---------------------------------------------------------------------------
# 1986 Owner Earnings 입력 — 유지 투자 근거는 '공시에서 확인된 것'만 쓴다
#   1986 서한 정의: (a) 보고이익 + (b) 감가상각·상각 등 비현금비용(SBC 제외)
#                   − (c) 유지에 필요한 평균 연간 설비투자 − 유지에 필요한 추가 운전자본
#   (a)·(b)는 XBRL 태그로 확인된다. (c)는 표준 태그가 없어 MD&A·주석·PP&E 변동표에서
#   '유지'와 '성장'을 구분한 근거가 있을 때만 채운다. 근거가 없으면 0·추정치로 메우지 않고
#   OE = N/A 로 두고 PASS 를 보류한다(발굴 후보는 유지).
# ---------------------------------------------------------------------------
OE_BASE_YEARS = 5                    # 판정 기준 평균 기간 (1986 OE 연도별 산출 후 평균)
OE_COMPARE_YEARS = 3                 # 비교 평균 기간 — 3년·5년 판정이 갈리면 HOLD
OE_STRESS_FLOOR = 0.0                # 스트레스 5종 각각의 안전마진 하한
# 유지 투자 근거 파일(사람이 공시 원문에서 확인한 값). 없거나 비어 있으면 OE = N/A.
MAINTENANCE_EVIDENCE_PATH = "data/v3/maintenance_evidence.json"
MAINTENANCE_EVIDENCE_ENV = "SCREENER_MAINTENANCE_EVIDENCE"
# Company Facts 에서 유지투자 개념을 찾을 때 쓰는 이름 패턴(소문자 비교).
#   표준 us-gaap 태그는 없고, 일부 기업의 custom taxonomy 에만 존재할 수 있다.
MAINTENANCE_CONCEPT_PATTERNS: dict[str, tuple[str, ...]] = {
    "maintenance_capex": (
        "maintenancecapitalexpenditure",
        "maintenancecapitalexpenses",
        "capitalexpendituresformaintenance",
        "maintenancecapex",
        "propertyplantandequipmentmaintenance",
    ),
    "maintenance_working_capital": (
        "maintenanceworkingcapital",
        "workingcapitalformaintenance",
    ),
}
MAINTENANCE_COMPONENTS: tuple[str, ...] = ("maintenance_capex", "maintenance_working_capital")

# 종합 판정 임계치
VERDICT_SCORE_PASS = 75
VERDICT_SCORE_WATCH = 55
VERDICT_SCORE_FAIL = 40
# 해자(moat) 점수의 최소 커버리지 — 산출 가능한 항목의 배점 합 / 100.
# 잠정값(0.60) — 확정 기준이 아니다. 이 값 미만이면 점수는 그대로 보여 주되 PASS 를 막고
# verdict.label 을 WATCH 이하로 제한하며 LOW_COVERAGE 사유 코드를 붙인다.
MIN_MOAT_COVERAGE = 0.60


def sec_identity() -> str:
    """SEC User-Agent 식별자. 환경변수 우선, 없으면 저장소 관례 주소."""
    value = os.environ.get(SEC_UA_ENV, "").strip()
    return value or DEFAULT_SEC_IDENTITY


# 실제 연락처가 아님이 뻔한 값들(기본값·예시 주소·자리표시자). 배포 전 교체 대상.
DUMMY_IDENTITY_MARKERS: tuple[str, ...] = (
    "example.com", "example.org", "example.net", "your-email", "your email",
    "you@", "someone@", "test@", "changeme", "placeholder", "dummy",
)


def _identity_is_dummy(value: str) -> bool:
    lowered = value.strip().lower()
    if not lowered or lowered == DEFAULT_SEC_IDENTITY.strip().lower():
        return True
    if "<" in lowered or ">" in lowered:          # "<이름> <이메일>" 같은 자리표시자
        return True
    if "@" not in lowered:                        # SEC 는 이메일이 있어야 식별된다
        return True
    return any(marker in lowered for marker in DUMMY_IDENTITY_MARKERS)


def sec_identity_status() -> dict[str, object]:
    """EDGAR_IDENTITY 가 실제 연락처인지 상태로 알려준다(기동 로그·``/api/health`` 표기용).

    status: ``configured`` (실제 값) · ``default`` (미설정 → 저장소 기본 식별자)
    · ``dummy`` (예시·자리표시자 값). 뒤의 두 경우는 SEC 가 요청을 거부할 수 있고
    저장소 기본값은 배포 주체의 연락처가 아니므로 경고를 붙인다.
    """
    raw = os.environ.get(SEC_UA_ENV, "").strip()
    if not raw:
        status = "default"
    elif _identity_is_dummy(raw):
        status = "dummy"
    else:
        status = "configured"
    warnings = {
        "default": (f"{SEC_UA_ENV} 미설정 — 기본 요청자 이름만 전송합니다. "
                    "SEC 정책상 실제 연락 가능한 '이름 이메일'을 설정하세요."),
        "dummy": (f"{SEC_UA_ENV} 가 예시·자리표시자 값으로 보입니다. "
                  "SEC 가 요청을 거부할 수 있으니 실제 연락처로 바꾸세요."),
    }
    return {
        "env": SEC_UA_ENV,
        "status": status,
        "configured": status == "configured",
        "using_default": status == "default",
        "contact_required": True,
        "warning": warnings.get(status),
    }


def write_token() -> str | None:
    """``SCREENER_WRITE_TOKEN`` 값. 미설정·공백이면 ``None`` (= 읽기 전용 모드)."""
    value = os.environ.get(WRITE_TOKEN_ENV, "").strip()
    return value or None


def write_protection() -> dict[str, object]:
    """쓰기 보호 상태. ``/api/health``·``/api`` 와 UI 가 이 값으로 모드를 표시한다.

    토큰이 없으면 서버는 **읽기 전용**이다: 상태를 바꾸는 ``POST /api/journal`` 은
    ``403 WRITE_READ_ONLY`` 로 거부된다(읽기 API 는 그대로 동작). 토큰이 있으면
    ``Authorization: Bearer <token>`` 또는 ``X-Screener-Write-Token: <token>`` 이
    일치할 때만 허용하고, 없거나 틀리면 ``401 WRITE_AUTH_REQUIRED`` 다.
    """
    configured = write_token() is not None
    return {
        "mode": "token" if configured else "read_only",
        "token_configured": configured,
        "env": WRITE_TOKEN_ENV,
        "protected_endpoints": ["POST /api/journal"],
        "accepted_headers": ["Authorization: Bearer <token>", "X-Screener-Write-Token: <token>"],
        "note": ("쓰기 토큰이 설정되어 있습니다." if configured else
                 f"{WRITE_TOKEN_ENV} 미설정 — 읽기 전용 모드입니다. Journal 저장은 403 WRITE_READ_ONLY 로 거부됩니다."),
    }


def security_warnings() -> list[str]:
    """기동 시 운영자에게 보여줄 보안 경고 목록(빈 목록이면 특이사항 없음)."""
    warnings: list[str] = []
    identity = sec_identity_status()
    if identity.get("warning"):
        warnings.append(str(identity["warning"]))
    if write_token() is None:
        warnings.append(f"{WRITE_TOKEN_ENV} 미설정 — 읽기 전용 모드(쓰기 API 403). "
                        "Journal 저장이 필요하면 토큰을 설정하세요.")
    raw_cors = os.environ.get(CORS_ORIGINS_ENV, "").strip()
    if raw_cors == WILDCARD_ORIGIN or WILDCARD_ORIGIN in [p.strip() for p in raw_cors.split(",")]:
        warnings.append(f"{CORS_ORIGINS_ENV}={WILDCARD_ORIGIN} — 모든 사이트의 브라우저 요청을 허용합니다. "
                        "공개 배포에서는 화면 origin 목록으로 좁히세요.")
    host = server_host()
    if host not in (DEFAULT_HOST, "localhost"):
        warnings.append(f"{HOST_ENV}={host} — 루프백 밖으로 바인딩되었습니다. "
                        f"쓰기 API 인증({WRITE_TOKEN_ENV})과 방화벽·리버스 프록시 접근 제한을 함께 확인하세요.")
    return warnings


def server_host(default: str = DEFAULT_HOST) -> str:
    """``HOST`` 환경변수(없거나 공백이면 ``default`` = ``127.0.0.1``).

    기본값이 루프백인 이유: 이 서버는 인증 없는 읽기 API 와 Journal 파일 쓰기를 함께
    제공하므로, 같은 기기의 브라우저에서만 열리도록 두는 것이 안전하다. 외부에 열려면
    ``HOST=0.0.0.0`` 처럼 **명시적으로** 지정한다(그때는 쓰기 토큰·방화벽을 함께 본다).
    """
    raw = os.environ.get(HOST_ENV, "").strip()
    return raw or default


def local_cors_origins(port: int | None = None) -> list[str]:
    """기본 허용 origin — 이 서버가 실제로 바인딩하는 포트의 로컬 주소만."""
    resolved = port if port is not None else server_port()
    return [f"{host}:{resolved}" for host in LOCAL_CORS_HOSTS]


def cors_origins() -> list[str]:
    """``SCREENER_CORS_ORIGINS`` 를 쉼표로 나눈 origin 목록.

    미설정·공백이면 기본값은 **로컬 개발 주소**(``http://127.0.0.1:<PORT>``,
    ``http://localhost:<PORT>``)다. 다른 origin(외부 화면·다른 포트의 개발 서버)은
    ``SCREENER_CORS_ORIGINS`` 로 **명시적으로** 지정할 때만 허용한다. 와일드카드가
    정말 필요하면 ``SCREENER_CORS_ORIGINS="*"`` 로 직접 적는다(공개 배포에는 비권장).
    예: ``SCREENER_CORS_ORIGINS="https://muse.example, https://app.example"``
    """
    raw = os.environ.get(CORS_ORIGINS_ENV, "").strip()
    if not raw:
        return local_cors_origins()
    origins = [part.strip() for part in raw.split(",") if part.strip()]
    return origins or local_cors_origins()


def cors_settings() -> dict[str, object]:
    """CORSMiddleware 인자. ``*`` 일 때는 표준상 ``allow_credentials=False`` 로 고정한다.

    이 API 는 쿠키·세션·Basic 인증을 쓰지 않으므로, 특정 origin 목록을 지정했을 때도
    자격증명은 허용하지 않는다(브라우저가 쿠키를 실어 보내지 않는다). 와일드카드와
    자격증명을 동시에 켜면 브라우저가 응답을 거부하므로 어느 쪽이든 False 가 안전하다.
    """
    origins = cors_origins()
    wildcard = WILDCARD_ORIGIN in origins
    return {
        "allow_origins": [WILDCARD_ORIGIN] if wildcard else origins,
        "allow_credentials": False,
        "allow_methods": list(CORS_ALLOW_METHODS),
        "allow_headers": list(CORS_ALLOW_HEADERS),
    }


def server_port(default: int = DEFAULT_PORT) -> int:
    """``PORT`` 환경변수(없거나 숫자가 아니면 ``default``)."""
    raw = os.environ.get(PORT_ENV, "").strip()
    if not raw:
        return default
    try:
        port = int(raw)
    except ValueError:
        return default
    return port if 1 <= port <= 65535 else default


# ---------------------------------------------------------------------------
# 사유 코드 Enum (뮤즈 #107 요구: 자유 텍스트 금지, 고정 코드 + 설명 매핑)
#   severity: fail = 탈락 사유, warning = 경고, info = 판정 설명
# ---------------------------------------------------------------------------
WATCH_TRIGGER_CODES: dict[str, str] = {
    "NEW_FILING": "저장된 판정 이후 새 10-K/10-Q 가 SEC submissions 에 올라옴",
    "PRICE_MOVE": "판정 시점 가격 대비 변동률이 임계치를 넘음",
    "DRIFT_STATUS_CHANGE": "Journal drift_check 상태가 warning/disproved 로 악화",
}

REASON_CODES: dict[str, dict[str, str]] = {
    # --- 하드 필터 탈락 ---
    "FREQUENT_LOSSES": {"severity": "fail", "label": "최근 다년 적자 비중 20% 초과",
                        "detail": "적자 회계연도 수 / 전체 회계연도 수 > 0.20"},
    "NET_DEBT_OVER_5X_NI": {"severity": "fail", "label": "장기부채가 순이익의 5배 초과",
                            "detail": "장기부채 / TTM 순이익 > 5 (또는 순이익 ≤ 0)"},
    "SHARE_DILUTION": {"severity": "fail", "label": "희석주식수 연 2% 초과 증가",
                       "detail": "희석주식수 CAGR > +0.02"},
    "NEGATIVE_EQUITY": {"severity": "fail", "label": "자기자본 음수",
                        "detail": "최근 분기(10-Q, 없으면 10-K) 말 자기자본 < 0"},
    # --- v3.5 2단계: 1986 Owner Earnings 근거 ---
    "OE_UNVERIFIED": {"severity": "error", "category": "evidence",
                      "label": "OE 미검증 — 유지 CapEx·유지 운전자본 공시 근거 없음",
                      "detail": "1986 OE = 보고이익 + D&A(SBC 제외) − 유지 CapEx − 유지 운전자본. "
                                "유지분을 성장분과 구분한 공시 근거가 없으면 0·추정치로 채우지 않고 OE=N/A → PASS 보류(HOLD)"},
    "AB_INPUT_MISSING": {"severity": "warning", "category": "evidence",
                         "label": "A·B 교차검증 입력 누락 — 판정 보류",
                         "detail": "A=OCF−CapEx, B=OCF−D&A 중 한쪽이 N/A 이면 PASS·WATCH 근거가 부족하므로 HOLD"},
    # --- 데이터 부족 ---
    "INSUFFICIENT_DATA": {"severity": "error", "label": "분석 가능한 재무 시계열 부족",
                          "detail": "회계연도 5개 미만 또는 필수 항목 결측"},
    "VALUATION_INCOMPLETE": {"severity": "warning", "label": "가격 평가 불완전 — 종합점수 N/A",
                             "detail": "안전마진과 오너이익 스프레드를 모두 확인해야 종합점수 산출"},
    "GATE_INPUT_MISSING": {"severity": "warning", "label": "필수 게이트 평가 불가 — 판정 보류",
                          "detail": "확인하지 못한 게이트는 missing_gate_checks 참조"},
    "LOW_COVERAGE": {"severity": "error", "label": "해자 점수 커버리지 부족 — 판정 보류",
                      "detail": "산출 가능한 moat 항목 배점 합 / 100 < MIN_MOAT_COVERAGE(잠정 0.60) → PASS 차단"},
    "MISSING_MARKET_PRICE": {"severity": "warning", "label": "시세 없음 — 안전마진 계산 불가",
                             "detail": "Yahoo 시세 조회 실패 또는 N/A"},
    "MISSING_RISK_FREE": {"severity": "warning", "label": "무위험수익률 없음 — 스프레드·DCF 계산 불가",
                          "detail": "10년물 금리 조회 실패"},
    "MISSING_SHARES": {"severity": "warning", "label": "주식수 없음 — 시총·주당가치 계산 불가",
                       "detail": "희석주식수·표지 발행주식수 모두 N/A"},
    # --- v3.3.3 P0-1: 시총 입력 검증 ---
    "STALE_SHARES": {"severity": "warning",
                     "label": "주식수 기준일 오래됨 — 시총 N/A, PASS 차단",
                     "detail": "주식수 기준일(end)이 가격 기준일보다 MAX_SHARES_AGE_DAYS(잠정 540일)보다 오래됨"},
    "MARKET_CAP_NA": {"severity": "warning", "label": "시총 N/A — 판정 보류",
                      "detail": "가격 × 신뢰 가능한 주식수 산출 불가(오래된 주식수·다중 클래스 환산 불가·시세/주식수 결측) → 안전마진 N/A"},
    # --- v3.3.3 P0-2: 핵심 입력 결측 ---
    "MISSING_CORE_INPUT": {"severity": "warning",
                           "label": "핵심 입력 결측 — 판정 보류",
                           "detail": "CORE_INPUT_FIELDS 중 값이 한 번도 산출되지 않은 필드 있음(0·평균으로 메우지 않음)"}, 
    "MISSING_OWNER_EARNINGS": {"severity": "warning", "label": "Owner Earnings 없음",
                               "detail": "OCF 또는 CapEx 결측"},
    "NEGATIVE_OWNER_EARNINGS": {"severity": "warning", "label": "TTM Owner Earnings 음수 — DCF 생략",
                                "detail": "DCF는 양(+) Owner Earnings에만 적용"},
    # --- 경고 ---
    "EQUITY_SHRED_BY_BUYBACKS": {"severity": "warning",
                                 "label": "자사주매입으로 자기자본 급감(자본잠식 아님, 참고)",
                                 "detail": "자기자본 50% 이상 감소 + 누적 자사주매입 > 누적 순이익 0.5배"},
    "LOW_ROIC": {"severity": "warning", "label": "ROIC 최저치가 5% 미만",
                 "detail": "다년 ROIC 최저값 < 0.05"},
    "VOLATILE_MARGINS": {"severity": "warning", "label": "영업이익률 변동성 큼",
                         "detail": "영업이익률 표준편차 ≥ 0.02"},
    "DECLINING_MARGIN": {"severity": "warning", "label": "영업이익률 추세 하락",
                         "detail": "영업이익률 선형회귀 기울기 < 0"},
    "SLOW_DILUTION": {"severity": "warning", "label": "완만한 주식 희석",
                      "detail": "희석주식수 CAGR 0.5%~2%"},
    "LOW_FCF_CONVERSION": {"severity": "warning", "label": "FCF 전환율 낮음",
                           "detail": "FCF/순이익 평균 < 0.6"},
    "EVIDENCE_MISMATCH": {"severity": "warning",
                          "label": "근거 내부 검산 불일치 — 판정 보류",
                          "detail": "같은 값이 두 출처/산식에서 어긋남 (예: OCF − CapEx ≠ owner_earnings_ttm)"},
    # --- 판정 설명 ---
    "GATE_PASSED": {"severity": "info", "label": "하드 필터 통과", "detail": "탈락 조건 없음"},
    "UNDERVALUED_QUALITY": {"severity": "info", "label": "질 점수·안전마진 조건 충족 (PASS)",
                            "detail": "total_score ≥ 75 이고 안전마진 ≥ 20%"},
    "THIN_SAFETY_MARGIN": {"severity": "info", "category": "assumption",
                           "label": "안전마진 20% 미만 (HOLD)",
                           "detail": "base 안전마진 < 20% — 가격 여유가 부족해 판정 보류"},
    "ASSUMPTION_SENSITIVE": {"severity": "info", "category": "assumption",
                             "label": "가정 민감 — 스트레스에서 판정이 뒤집힘 (HOLD)",
                             "detail": "base ≥ 20% 이지만 스트레스 5종 중 하나라도 0% 미만"},
    "STRESS_FLOOR_NEGATIVE": {"severity": "info", "category": "assumption",
                              "label": "스트레스 안전마진 0% 미만 (HOLD)",
                              "detail": "bear·영구성장 0%·할인율 r0+1%p·A/B 낮은쪽·OE 3년 평균 중 0% 미만 존재"},
    "PROXY_AB_STRADDLE": {"severity": "info", "category": "assumption",
                          "label": "A·B가 20% 문턱을 사이에 둠 (HOLD)",
                          "detail": "A=OCF−CapEx 와 B=OCF−D&A 의 안전마진이 20% 문턱을 걸쳐 판정이 갈림"},
    "OE_PERIOD_SPLIT": {"severity": "info", "category": "assumption",
                        "label": "3년·5년 평균 판정이 갈림 (HOLD)",
                        "detail": "1986 OE 3년 평균과 5년 평균의 안전마진이 문턱(20%·0%)을 사이에 둠"},
    "QUALITY_ONLY_MARGIN_UNKNOWN": {"severity": "info",
                                    "label": "질 점수만 확인, 안전마진 미확인 (WATCH)",
                                    "detail": "시세·금리 결측으로 안전마진 산출 불가"},
    "SCORE_BELOW_PASS": {"severity": "info", "label": "총점이 PASS 기준 미만 (WATCH)",
                         "detail": "55 ≤ total_score < 75"},
    "QUALITY_BELOW_THRESHOLD": {"severity": "info", "label": "총점이 기준 미만 (FAIL)",
                                "detail": "total_score < 55"},
}

# HOLD 사유를 두 갈래로 나눈다(보고서·화면 집계 기준).
#   evidence   = 근거 부족 (공시 근거·입력 결측) — 데이터가 채워져야 풀린다
#   assumption = 가정 민감도 (문턱·스트레스) — 가정이 바뀌면 판정이 바뀐다
HOLD_CATEGORY_LABELS: dict[str, str] = {"evidence": "근거 부족", "assumption": "가정 민감도"}
_EXTRA_HOLD_CODES: dict[str, str] = {
    "INSUFFICIENT_DATA": "evidence",
    "VALUATION_INCOMPLETE": "evidence",
    "GATE_INPUT_MISSING": "evidence",
    "LOW_COVERAGE": "evidence",
    "MISSING_MARKET_PRICE": "evidence",
    "MISSING_RISK_FREE": "evidence",
    "MISSING_SHARES": "evidence",
    "STALE_SHARES": "evidence",
    "MARKET_CAP_NA": "evidence",
    "MISSING_CORE_INPUT": "evidence",
    "MISSING_OWNER_EARNINGS": "evidence",
    "NEGATIVE_OWNER_EARNINGS": "evidence",
    "EVIDENCE_MISMATCH": "evidence",
}
HOLD_REASON_CATEGORY: dict[str, str] = {
    **{code: meta["category"] for code, meta in REASON_CODES.items() if meta.get("category")},
    **_EXTRA_HOLD_CODES,
}

# 뮤즈 #114: 결과 표현 규칙 — 후보 추천이 아니라 '가설 통과 목록', DCF는 '미검증 가설'
SCREEN_DISCLAIMER = (
    "이 목록은 발굴 후보가 아니라 버핏 철학 3개 가설을 통과한 종목 목록입니다. "
    "DCF 내재가치·안전마진은 백테스트 전 미검증 가설입니다. 투자 판단의 근거로 단독 사용하지 마세요."
)
DCF_DISCLAIMER = (
    "내재가치·안전마진은 할인율·성장률 가정에 민감한 미검증 가설입니다(백테스트 전). "
    "판정용 현금흐름은 1986년 서한의 Owner Earnings(보고이익 + D&A(SBC 제외) − 유지 CapEx − 유지 운전자본)이며, "
    "유지 투자의 성장분 구분 근거가 공시에 없으면 OE=N/A 로 두고 PASS 를 보류합니다. "
    "A=OCF−CapEx·B=OCF−D&A 는 판정값이 아니라 교차검증용 대리지표입니다. "
    "가정은 valuation.dcf.assumptions 에 그대로 노출됩니다."
)

GATE_CHECK_LABELS: dict[str, str] = {
    "FREQUENT_LOSSES": "다년 적자 비율",
    "NET_DEBT_OVER_5X_NI": "장기부채 상환연수",
    "SHARE_DILUTION": "지속적 주식 희석",
    "NEGATIVE_EQUITY": "음수 자기자본",
    "EQUITY_SHRED_BY_BUYBACKS": "자사주매입에 의한 자기자본 감소(참고)",
}
