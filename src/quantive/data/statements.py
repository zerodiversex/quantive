from dataclasses import asdict, dataclass


@dataclass
class RawFinancials:
    ticker: str
    name: str | None = None
    industry: str | None = None
    sector: str | None = None
    currency: str | None = None
    market_cap: float | None = None
    dividend_yield: float | None = None
    trailing_pe: float | None = None
    price_to_book: float | None = None
    held_percent_institutions: float | None = None
    held_percent_insiders: float | None = None
    # Annual figures, most recent year first.
    diluted_eps: list[float | None] | None = None
    total_revenue: list[float | None] | None = None
    operating_income: list[float | None] | None = None
    net_income: list[float | None] | None = None
    cash: float | None = None
    total_debt: float | None = None
    equity: float | None = None
    inventory: float | None = None
    receivables: float | None = None
    dividends_paid: float | None = None
    isin: str | None = None
    # Annual series, most recent year first. Empty when the statement has no row.
    free_cash_flow: list[float | None] | None = None
    ebitda: list[float | None] | None = None
    shares: list[float | None] | None = None
    debt_history: list[float | None] | None = None
    pretax_income: list[float | None] | None = None
    tax_provision: list[float | None] | None = None
    lease_liabilities: float | None = None
    minority_interest: float | None = None
    project_finance_debt: float | None = None
    tangible_equity: float | None = None
    business_summary: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "RawFinancials":
        known = {field for field in cls.__dataclass_fields__}
        return cls(**{key: value for key, value in payload.items() if key in known})
