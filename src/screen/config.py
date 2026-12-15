"""Fixed scope, sample, and formula constants for the filing screen (stage 1).

Every constant in this module was frozen before any metric was computed.
Changing anything here changes formula_version identifiers in the output, so a
result file always states which rule set produced it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SCHEMA_VERSION = "1.0.0"
RULE_VERSION = "screen-rules-v1.0.0"
FORMULA_VERSION = "metric-formulas-v1.0.0"

USER_AGENT_ENV = "EDGAR_IDENTITY"
# Placeholder shown only when the environment variable is missing. It is never
# used to make a request: the client refuses to run without a real identity.
USER_AGENT_EXAMPLE = "Junseo Team <hanjo2952@gmail.com>"


@dataclass(frozen=True)
class ObservationDate:
    """One reproduction date: A or B, with the exact cutoff instant."""

    label: str
    trading_date: str            # US regular-session close date
    as_of: str                   # ISO 8601 instant, timezone included
    note: str = ""


# A and B are US regular-session closes. 16:00 America/New_York.
OBSERVATION_DATES: tuple[ObservationDate, ...] = (
    ObservationDate(
        label="A",
        trading_date="2023-04-28",
        as_of="2023-04-28T16:00:00-04:00",
        note="2023-04-28 미국 정규장 마감 (EDT, UTC-4)",
    ),
    ObservationDate(
        label="B",
        trading_date="2024-04-30",
        as_of="2024-04-30T16:00:00-04:00",
        note="2024-04-30 미국 정규장 마감 (EDT, UTC-4)",
    ),
)

# Stage 2 only: the follow-up observation used for the post-B outcome record
# (the first annual filing after B is fully accepted).  It is deliberately NOT
# part of OBSERVATION_DATES, so it never enters the A/B replay, the decisions
# fingerprint or the frozen screen rule.  The rule applied there is the frozen
# one; only the data is newer.
FOLLOW_UP_OBSERVATION = ObservationDate(
    label="C_FY2024",
    trading_date="2025-04-01",
    as_of="2025-04-01T16:00:00-04:00",
    note=("B 이후 첫 연차공시(FY2024 10-K: HD accepted 2025-03-20, LOW accepted 2025-03-24)가 "
          "모두 접수된 뒤의 사후 평가 시점. 판단 규칙은 동결본 그대로 적용한다."),
)

PRIMARY_FORM = "10-K"
AMENDMENT_FORM = "10-K/A"
ACCEPTED_FORMS = (PRIMARY_FORM, AMENDMENT_FORM)


@dataclass(frozen=True)
class Company:
    ticker: str
    cik: int
    name: str
    fiscal_year_end_note: str
    ir_url: str = ""


COMPANIES: tuple[Company, ...] = (
    Company(
        ticker="HD",
        cik=354950,
        name="The Home Depot, Inc.",
        fiscal_year_end_note="1월 말에 가장 가까운 일요일 (52주/53주 회계연도)",
        ir_url="https://ir.homedepot.com/",
    ),
    Company(
        ticker="LOW",
        cik=60667,
        name="Lowe's Companies, Inc.",
        fiscal_year_end_note="1월 말에 가장 가까운 금요일 (52주/53주 회계연도)",
        ir_url="https://ir.lowes.com/",
    ),
)


# ---------------------------------------------------------------------------
# Concept resolution.  Each metric input names an ordered fallback list of
# US-GAAP concepts; the first concept present with an undimensioned fact for
# the period wins, and the chosen concept is written into the record so the
# number can be traced back to the original tag.
# ---------------------------------------------------------------------------
CONCEPTS: dict[str, tuple[str, ...]] = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ),
    "operating_income": ("OperatingIncomeLoss",),
    "operating_cash_flow": (
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ),
    "capex": (
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
        "PaymentsForCapitalImprovements",
        "PaymentsToAcquireOtherPropertyPlantAndEquipment",
    ),
    "diluted_shares": ("WeightedAverageNumberOfDilutedSharesOutstanding",),
    "net_income": (
        "NetIncomeLoss",
        "NetIncomeLossAvailableToCommonStockholdersDiluted",
    ),
    # supplementary (ROIC)
    "pretax_income": (
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ),
    "income_tax": ("IncomeTaxExpenseBenefit",),
    "equity": ("StockholdersEquity",),
    "cash": ("CashAndCashEquivalentsAtCarryingValue",),
    "debt_total": ("LongTermDebtAndCapitalLeaseObligations",),
    "debt_noncurrent": ("LongTermDebtNoncurrent", "LongTermDebt"),
    "debt_current": (
        "LongTermDebtAndCapitalLeaseObligationsCurrent",
        "LongTermDebtCurrent",
    ),
    "lease_liability_operating": ("OperatingLeaseLiability",),
    "lease_liability_operating_current": ("OperatingLeaseLiabilityCurrent",),
    "lease_liability_operating_noncurrent": ("OperatingLeaseLiabilityNoncurrent",),
    "lease_liability_finance": ("FinanceLeaseLiability",),
    "lease_liability_finance_current": ("FinanceLeaseLiabilityCurrent",),
    "lease_liability_finance_noncurrent": ("FinanceLeaseLiabilityNoncurrent",),
    # --- v2 보조 지표 (research/methodology.md §6.3 GP/A · §6.6 Owner Earnings) ---
    # v1 판정에는 쓰이지 않는다. 값은 별도 metric_id(gp_to_assets,
    # owner_earnings_range)로만 병기되고 동결 지문(decisions.json)에 들어가지 않는다.
    "gross_profit": ("GrossProfit",),
    "cost_of_revenue": ("CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"),
    "total_assets": ("Assets",),
    "depreciation_amortization": (
        "DepreciationDepletionAndAmortization",
        "DepreciationAmortizationAndAccretionNet",
        "Depreciation",
    ),
    # --- v2.0.1 현금 기준 주주환원 (#70·#78·#83 합의) ---
    # 현금흐름표의 실제 현금 유출 행만 쓴다. 발생주의 배당 선언액·이익잉여금 처분이 아니다.
    "dividends_paid": (
        "PaymentsOfDividendsCommonStock",
        "PaymentsOfDividends",
    ),
    "share_repurchase": (
        "PaymentsForRepurchaseOfCommonStock",
        "PaymentsForRepurchaseOfEquity",
    ),
}

# Concepts that must be fetched from a filing for the engine to run at all.
REQUIRED_CONCEPTS: tuple[str, ...] = tuple(CONCEPTS.keys())

# Duration facts used as a fiscal year: 52-week or 53-week year.
FY_MIN_DAYS = 350
FY_MAX_DAYS = 380

# Unit scaling to absolute units.
UNIT_SCALE: dict[str, float] = {
    "USD": 1.0,
    "USD_thousands": 1_000.0,
    "USD_millions": 1_000_000.0,
    "shares": 1.0,
    "shares_thousands": 1_000.0,
    "shares_millions": 1_000_000.0,
    "USD/shares": 1.0,
    "pure": 1.0,
}

# Rounding tolerance of the displayed values.  A difference inside this band is
# reported as a boundary case (경계) and is NOT counted as an improvement.
TOLERANCE_OP_MARGIN_PP = 0.01        # margin is displayed to 0.01 pp
TOLERANCE_DILUTED_FCF_USD = 0.01     # $/share is displayed to $0.01

STATUTORY_TAX_RATE = 0.21
MIN_HISTORY_YEARS = 3

# ---------------------------------------------------------------------------
# v2 철학 가설 규칙 (research/methodology.md §6, 2026-12-15 피클·뮤즈 합의)
#
# 동결 원칙: v1 1차 게이트(C1·C2·C3)와 그 판정은 소급 변경하지 않는다. v2 값은
# 모두 보조 필드·별도 metric_id로 병기되며, 아래 V1_GATE_METRIC_IDS만이
# decisions.json(동결 지문)에 들어간다. 이 목록에 v2 지표를 넣으면 B 판정 동결이
# 깨지므로 테스트(test_v2_philosophy.py)가 막는다.
# ---------------------------------------------------------------------------
V2_SUPPLEMENT_VERSION = "v2-philosophy-supplement-1.1.0"
FORMULA_VERSION_V2 = "metric-formulas-v2.0.1"

V1_GATE_METRIC_IDS: tuple[str, ...] = (
    "operating_margin",
    "free_cash_flow",
    "diluted_fcf_per_share",
    "cash_conversion_3y",
    "roic",
)
V2_METRIC_IDS: tuple[str, ...] = ("gp_to_assets", "owner_earnings_range", "shareholder_return")

# v2.0.1 현금 기준 배당·자사주 주주환원율의 고정 문구.
# 계산 정의가 바뀌면 V2_SUPPLEMENT_VERSION·FORMULA_VERSION_V2도 함께 올린다.
SHAREHOLDER_RETURN_BASIS = "현금흐름표 기준(Cash basis)"
SHAREHOLDER_RETURN_FCF_DEFINITION = (
    "FCF = 영업활동현금흐름(NetCashProvidedByUsedInOperatingActivities) "
    "− |설비투자 현금지출(CapEx)|. 투자활동현금흐름 전체는 차감하지 않는다(v1 FCF와 같은 정의)."
)

# §6.4 해자 방향 라벨
MOAT_WIDENING = "확대"
MOAT_STABLE = "유지"
MOAT_NARROWING = "축소"
MOAT_HOLD = "보류"

# §6.3·§6.7 근거의 성격 구분 — XBRL로 직접 검증되는 항목과 MD&A 원문 대조가
# 필요한 항목을 같은 칸에 섞지 않는다.
EVIDENCE_XBRL = "XBRL 검증 가능"
EVIDENCE_MDA = "MD&A 대조 필요"

STATUS_CANDIDATE = "정량 검토 후보"
# 사례 카드 enum에 쓰는 정량 라벨 허용값(§7.2). 값이 늘면 ENUMS와 스키마 문서를 함께 고친다.
QUANT_STATUS_VALUES: tuple[str, ...] = (
    "정량 검토 후보",
    "혼재",
    "관찰",
    "보류",
)
STATUS_MIXED = "혼재"
STATUS_WATCH = "관찰"
STATUS_HOLD = "보류"

CHANGE_IMPROVED = "개선"
CHANGE_WORSENED = "악화"
CHANGE_FLAT = "동률"

TRANSITION_NEW_CANDIDATE = "비후보→후보"
TRANSITION_MAINTAIN = "유지"
TRANSITION_DROPPED = "탈락"
TRANSITION_HOLD = "보류"

LIMITATION_STANDING: tuple[str, ...] = (
    "현재 시점의 사실을 알고 수행한 역사적 재현이다. A·B 판정에는 규칙 버전 "
    f"{RULE_VERSION}만 적용했고, B 이후 공시는 별도 outcome 레코드로 분리했다.",
    "두 미국 주택개량 소매업체만 비교했다. 업종 전체 순위·백분위·매수 확률은 "
    "산출하지 않으며 이 표본으로 초과수익이나 예측력을 입증하지 않는다.",
    "판정 규칙은 팀의 1차 연구 가설이며 검증된 투자 전략이 아니다.",
    "가격은 관측일 종가만 교차 검증해 FCF 수익률(단순 비율)로 쓴다. 할인율·성장률을 "
    "가정한 역산(DCF)과 시장 컨센서스 비교는 범위 밖이며 보류다.",
)
