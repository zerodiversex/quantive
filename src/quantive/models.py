from datetime import datetime
from enum import Enum
from typing import Any, Literal, get_args

from pydantic import BaseModel, Field


class StepStatus(str, Enum):
    pending = "pending"
    in_progress = "in_progress"
    completed = "completed"
    failed = "failed"


class Todo(BaseModel):
    id: str
    title: str
    status: StepStatus = StepStatus.pending
    detail: str | None = None


class ScorePart(BaseModel):
    score: float | None = None
    formula: str
    evidence: list[str] = Field(default_factory=list)
    source: str


FORMULA_VERSION = "2026.12"


class PriceScenarios(BaseModel):
    """Share prices from the category formula. Bull is the higher price."""

    bull: float | None = None
    base: float | None = None
    bear: float | None = None
    formula: str
    evidence: list[str] = Field(default_factory=list)


class CompanyScores(BaseModel):
    quality: ScorePart
    financials: ScorePart
    valuation: ScorePart
    formula_version: str = FORMULA_VERSION
    scenarios: PriceScenarios | None = None


class EvidenceQuote(BaseModel):
    kind: str
    quote: str
    source: str
    period_end: str | None = None


class FilingResearch(BaseModel):
    status: str
    note: str
    headlines: list[str] = Field(default_factory=list)
    news_note: str | None = None
    source: str | None = None
    period_end: str | None = None
    quotes: list[EvidenceQuote] = Field(default_factory=list)
    half_year_note: str | None = None
    presentation_note: str | None = None


class Issuer(BaseModel):
    ticker: str
    isin: str | None = None
    exchange: str | None = None
    currency: str | None = None


class BusinessRead(BaseModel):
    status: str
    sells: str
    customers: str
    moat: str
    risks: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    source: str = "record"
    draft: str | None = None


class GrowthRead(BaseModel):
    status: str
    historical: str
    guidance: str
    execution: str
    claim_ids: list[str] = Field(default_factory=list)
    source: str = "record"
    draft: str | None = None


class ForensicRead(BaseModel):
    """Interpretation of stored ratios. It does not carry a recomputed figure."""

    status: str
    earnings_quality: str
    flags: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    metric_keys: list[str] = Field(default_factory=list)
    source: str = "record"
    draft: str | None = None


class ReviewNote(BaseModel):
    status: str
    checks: list[str] = Field(default_factory=list)
    bear_note: str | None = None
    confidence_before: str | None = None
    confidence_after: str | None = None


class ReportSection(BaseModel):
    title: str
    body: str


class ResearchReport(BaseModel):
    sections: list[ReportSection] = Field(default_factory=list)


class ScreenLine(BaseModel):
    rank: int
    ticker: str
    category: str | None = None
    valuation: float | None = None
    financials: float | None = None
    pegy: float | None = None
    pegy_band: str | None = None


class Story(BaseModel):
    """Explanation written after the category exists. It does not carry a category of its own."""

    status: str
    model: str | None = None
    headline: str | None = None
    story: str | None = None
    split: str | None = None
    note: str | None = None
    draft: str | None = None


class RecordState(str, Enum):
    resolved = "resolved"
    ingested = "ingested"
    normalized = "normalized"
    blocked = "blocked"
    researched = "researched"
    classified = "classified"
    valued = "valued"
    challenged = "challenged"
    published = "published"
    decided = "decided"
    stale = "stale"


class Claim(BaseModel):
    """One accepted qualitative statement. A page is null when the document has none."""

    claim_id: str
    statement: str
    source_id: str
    source_type: str
    period: str | None = None
    page: int | None = None
    quote: str
    verified: bool = False


class FundDecision(BaseModel):
    """Fund output. It does not carry a Lynch category or a weight."""

    action: str
    allowed: list[str] = Field(default_factory=list)
    thesis: str = ""
    kill_criteria: list[str] = Field(default_factory=list)
    conviction: str | None = None
    status: str = "recorded"
    source: str = "record"


class BookLine(BaseModel):
    ticker: str
    weight: float
    category: str | None = None
    action: str | None = None
    note: str | None = None


class BookRecord(BaseModel):
    status: str
    cash: float
    lines: list[BookLine] = Field(default_factory=list)


class IndustryDecision(BaseModel):
    """Statement shape and the Lynch metrics for this description. It does not carry a category."""

    playbook: str
    industry: str
    sub_industry: str
    end_market: str
    basis: str
    description_hash: str
    metrics: list[str] = Field(default_factory=list)
    source: str = "fallback"
    conflict: str | None = None


class StyleRead(BaseModel):
    """The one strategy that ran. Other registered strategies are not written here."""

    style: str
    label: str
    verdict: str | None = None
    verdict_label: str | None = None
    score: float | None = None
    formula: str = ""
    evidence: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)


class AgentRun(BaseModel):
    """Which implementation handled one slot. The model does not choose the next slot."""

    slot: str
    agent_id: str
    kind: str
    runner: str
    status: str = "completed"
    attempt: int = 1
    registry_version: str = "1.0"
    steps: list[str] = Field(default_factory=list)


class ClassificationRow(BaseModel):
    ticker: str
    name: str | None = None
    category: str | None = None
    category_label: str | None = None
    flags: list[str] = Field(default_factory=list)
    confidence: str | None = None
    peg: float | None = None
    pegy: float | None = None
    pegy_band: str | None = None
    trace: list[str] = Field(default_factory=list)
    inputs: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    story: Story | None = None
    scores: CompanyScores | None = None
    research: FilingResearch | None = None
    issuer: Issuer | None = None
    business: BusinessRead | None = None
    growth: GrowthRead | None = None
    review: ReviewNote | None = None
    report: ResearchReport | None = None
    state: RecordState | None = None
    block_reason: str | None = None
    claims: list[Claim] = Field(default_factory=list)
    research_confidence: str | None = None
    forensic: ForensicRead | None = None
    classification_note: str | None = None
    filing_quality: ScorePart | None = None
    fund: FundDecision | None = None
    weight: float | None = None
    retries: int = 0
    material: bool = False
    sector: str | None = None
    country: str | None = None
    industry_decision: IndustryDecision | None = None
    active_style: str = "lynch"
    styles: list[StyleRead] = Field(default_factory=list)
    agent_ids: list[AgentRun] = Field(default_factory=list)


class RunRecord(BaseModel):
    id: str
    created_at: datetime
    status: StepStatus
    tickers: list[str]
    todos: list[Todo]
    rows: list[ClassificationRow] = Field(default_factory=list)
    screen: list[ScreenLine] = Field(default_factory=list)
    book: BookRecord | None = None


class DocumentInput(BaseModel):
    ticker: str
    source_id: str
    text: str
    period: str | None = None


class DocumentOutput(BaseModel):
    claims: list[Claim] = Field(default_factory=list)


class SectionInput(BaseModel):
    """What one specialist may see. Another specialist's draft is not on it."""

    ticker: str
    claim_ids: list[str] = Field(default_factory=list)
    metric_keys: list[str] = Field(default_factory=list)


class BusinessOutput(BaseModel):
    status: str
    sells: str
    customers: str
    moat: str
    risks: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)


class ForensicOutput(BaseModel):
    status: str
    earnings_quality: str
    flags: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    metric_keys: list[str] = Field(default_factory=list)


class GrowthOutput(BaseModel):
    status: str
    historical: str
    guidance: str
    execution: str
    claim_ids: list[str] = Field(default_factory=list)


class RedTeamOutput(BaseModel):
    """The challenge. It does not carry checks, a ratio, or a category."""

    material: bool
    bear_note: str


# Sorted, so the wire enum matches the set the industry agent already sends.
PlaybookName = Literal["bank", "operating", "other_financial"]
EndMarketName = Literal["cyclical", "mixed", "stable"]
MetricName = Literal[
    "eps_cagr_3y",
    "revenue_cagr_3y",
    "dividend_yield",
    "payout_ratio",
    "trailing_pe",
    "roic",
    "operating_margin",
    "fcf_to_ebitda",
    "inventory_days",
    "earnings_cv",
    "net_debt_to_ebitda",
    "debt_to_equity",
    "price_to_book",
    "net_cash_to_market_cap",
    "cet1",
    "tangible_equity",
    "bad_loan_ratio",
    "cost_of_risk",
    "take_rate",
]
CommitteeAction = Literal["pass", "watch", "initiate"]
KillCriterion = Literal[
    "debt_increase",
    "dividend_uncovered",
    "quality_drop",
    "pegy_leaves_attractive",
    "review_flag",
    "share_count_increase",
]
ConvictionLevel = Literal["low", "medium", "high"]

PLAYBOOK_NAMES = get_args(PlaybookName)
END_MARKET_NAMES = get_args(EndMarketName)
METRIC_MENU = get_args(MetricName)
KILL_MENU = get_args(KillCriterion)
CONVICTION_LEVELS = get_args(ConvictionLevel)


class IndustryOutput(BaseModel):
    playbook: PlaybookName
    industry: str
    sub_industry: str
    end_market: EndMarketName
    basis: str
    metrics: list[MetricName] = Field(default_factory=list)


class CommitteeOutput(BaseModel):
    action: CommitteeAction
    thesis: str = ""
    kill_criteria: list[KillCriterion] = Field(default_factory=list)
    conviction: ConvictionLevel


class ParseTickersInput(BaseModel):
    text: str


class ParseTickersOutput(BaseModel):
    tickers: list[str]


class ClassifyTickersInput(BaseModel):
    tickers: list[str]


class ExplainListingInput(BaseModel):
    row: ClassificationRow


class SaveStatementsInput(BaseModel):
    ticker: str


class SaveStatementsOutput(BaseModel):
    ticker: str
    path: str


class FetchNewsInput(BaseModel):
    ticker: str


class FetchNewsOutput(BaseModel):
    ticker: str
    path: str
    headlines: list[str] = Field(default_factory=list)


class ToolDescription(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
