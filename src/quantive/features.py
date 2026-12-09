from dataclasses import asdict, dataclass, field


@dataclass
class FeatureSnapshot:
    """One ticker, one moment. The classifier sees nothing else."""

    ticker: str
    name: str | None = None
    industry: str | None = None
    sector: str | None = None
    annual_years: int = 0
    eps_cagr_3y: float | None = None
    revenue_cagr_3y: float | None = None
    eps_cagr_5y: float | None = None
    revenue_cagr_5y: float | None = None
    eps_growth_latest: float | None = None
    revenue_growth_latest: float | None = None
    growth_rate_used: float | None = None
    industry_class: str | None = None
    price: float | None = None
    eps_latest: float | None = None
    operating_income_latest: float | None = None
    revenue_latest: float | None = None
    earnings_cv: float | None = None
    market_cap_eur: float | None = None
    fx_missing: bool = False
    currency: str | None = None
    dividend_yield: float | None = None
    trailing_pe: float | None = None
    price_to_book: float | None = None
    net_cash_to_market_cap: float | None = None
    payout_ratio: float | None = None
    # Kept for the later score. classify() does not read these.
    debt_to_equity: float | None = None
    total_cash: float | None = None
    total_debt: float | None = None
    equity: float | None = None
    operating_margin: float | None = None
    inventory: float | None = None
    receivables: float | None = None
    eps_history: list[float | None] = field(default_factory=list)
    revenue_history: list[float | None] = field(default_factory=list)
    operating_income_history: list[float | None] = field(default_factory=list)
    free_cash_flow: float | None = None
    ebitda: float | None = None
    fcf_to_ebitda: float | None = None
    net_debt: float | None = None
    shares: float | None = None
    share_change: float | None = None
    roic: float | None = None
    roic_note: str | None = None
    debt_history: list[float | None] = field(default_factory=list)
    lease_liabilities: float | None = None
    minority_interest: float | None = None
    project_finance_debt: float | None = None
    debt_note: str | None = None
    held_percent_institutions: float | None = None
    held_percent_insiders: float | None = None
    playbook: str | None = None
    end_market: str | None = None
    sub_industry: str | None = None
    selected_metrics: list[str] = field(default_factory=list)
    stated_industry: str | None = None
    net_debt_to_ebitda: float | None = None
    inventory_days: float | None = None
    tangible_equity: float | None = None
    net_income_latest: float | None = None
    cet1: float | None = None
    cost_of_risk: float | None = None
    bad_loan_ratio: float | None = None
    # Chart and market inputs. Empty until a price history plug fills them.
    quarterly_eps_growth: float | None = None
    near_high: bool | None = None
    relative_strength: float | None = None
    market_uptrend: bool | None = None
    price_above_ma50: bool | None = None
    price_above_ma150: bool | None = None
    price_above_ma200: bool | None = None
    ma150_above_ma200: bool | None = None
    ma200_rising: bool | None = None
    above_low_30: bool | None = None
    within_25_of_high: bool | None = None
    volatility_contraction: bool | None = None

    def public_inputs(self) -> dict[str, object]:
        raw = asdict(self)
        raw.pop("ticker")
        return raw
