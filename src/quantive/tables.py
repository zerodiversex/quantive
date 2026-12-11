"""Postgres tables. SQLModel is the schema Alembic applies."""

from datetime import date, datetime

from sqlalchemy import Column, DateTime, Double, Index, Text, desc, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlmodel import Field, SQLModel


def _updated() -> Column:
    return Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class StatementSnapshot(SQLModel, table=True):
    __tablename__ = "statement_snapshot"

    ticker: str = Field(primary_key=True)
    source: str = Field(primary_key=True)
    as_of: date = Field(primary_key=True)
    name: str | None = None
    currency: str | None = None
    market_cap: float | None = Field(default=None, sa_column=Column(Double))
    dividend_yield: float | None = Field(default=None, sa_column=Column(Double))
    trailing_pe: float | None = Field(default=None, sa_column=Column(Double))
    diluted_eps: list | None = Field(default=None, sa_column=Column(JSONB))
    total_revenue: list | None = Field(default=None, sa_column=Column(JSONB))
    operating_income: list | None = Field(default=None, sa_column=Column(JSONB))
    net_income: list | None = Field(default=None, sa_column=Column(JSONB))
    cash: float | None = Field(default=None, sa_column=Column(Double))
    total_debt: float | None = Field(default=None, sa_column=Column(Double))
    equity: float | None = Field(default=None, sa_column=Column(Double))
    business_summary: str | None = None
    body: dict = Field(sa_column=Column(JSONB, nullable=False))
    updated_at: datetime | None = Field(default=None, sa_column=_updated())


class Company(SQLModel, table=True):
    __tablename__ = "company"
    __table_args__ = (
        Index("company_category", "category"),
        Index("company_state", "state"),
    )

    ticker: str = Field(primary_key=True)
    name: str | None = None
    state: str | None = None
    category: str | None = None
    category_label: str | None = None
    active_style: str | None = None
    block_reason: str | None = None
    confidence: float | None = Field(default=None, sa_column=Column(Double))
    peg: float | None = Field(default=None, sa_column=Column(Double))
    pegy: float | None = Field(default=None, sa_column=Column(Double))
    pegy_band: str | None = None
    weight: float | None = Field(default=None, sa_column=Column(Double))
    sector: str | None = None
    country: str | None = None
    record: dict = Field(sa_column=Column(JSONB, nullable=False))
    updated_at: datetime | None = Field(default=None, sa_column=_updated())


class Headline(SQLModel, table=True):
    __tablename__ = "headline"

    ticker: str = Field(primary_key=True)
    position: int = Field(primary_key=True)
    title: str
    publisher: str | None = None
    link: str | None = None
    published: str | None = None


class Evidence(SQLModel, table=True):
    __tablename__ = "evidence"

    ticker: str = Field(primary_key=True)
    source: str | None = None
    period_end: str | None = None
    body: dict = Field(sa_column=Column(JSONB, nullable=False))
    updated_at: datetime | None = Field(default=None, sa_column=_updated())


class ResearchRun(SQLModel, table=True):
    __tablename__ = "research_run"
    __table_args__ = (Index("research_run_created", desc("created_at")),)

    id: str = Field(primary_key=True)
    status: str
    tickers: list[str] = Field(sa_column=Column(ARRAY(Text), nullable=False))
    created_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
    record: dict = Field(sa_column=Column(JSONB, nullable=False))
    updated_at: datetime | None = Field(default=None, sa_column=_updated())


class Artifact(SQLModel, table=True):
    __tablename__ = "artifact"

    kind: str = Field(primary_key=True)
    item_key: str = Field(primary_key=True)
    body: dict = Field(sa_column=Column(JSONB, nullable=False))
    updated_at: datetime | None = Field(default=None, sa_column=_updated())


class ListingSearch(SQLModel, table=True):
    __tablename__ = "listing_search"

    query_key: str = Field(primary_key=True)
    day: date = Field(primary_key=True)
    query: str | None = None
    quotes: list = Field(sa_column=Column(JSONB, nullable=False))
    updated_at: datetime | None = Field(default=None, sa_column=_updated())


class ListingQuote(SQLModel, table=True):
    __tablename__ = "listing_quote"

    ticker: str = Field(primary_key=True)
    day: date = Field(primary_key=True)
    miss: bool
    info: dict | None = Field(default=None, sa_column=Column(JSONB))
    updated_at: datetime | None = Field(default=None, sa_column=_updated())


class CatalogAgent(SQLModel, table=True):
    __tablename__ = "agent"

    slot: str = Field(primary_key=True)
    id: str = Field(primary_key=True)
    kind: str
    model: str | None = None
    prompt_name: str | None = None
    steps: list[str] = Field(sa_column=Column(ARRAY(Text), nullable=False))
    tools: list[str] = Field(sa_column=Column(ARRAY(Text), nullable=False))
    system_prompt: str | None = None
    base_prompt: str | None = None
    rewrite_prompt: str | None = None


class CatalogStyle(SQLModel, table=True):
    __tablename__ = "style"

    id: str = Field(primary_key=True)
    label: str
    classify_agent: str
    valuation_agent: str
    drafts: list = Field(sa_column=Column(JSONB, nullable=False))


class CatalogSource(SQLModel, table=True):
    __tablename__ = "source"

    id: str = Field(primary_key=True)
    label: str
    current_only: bool
    credential: str
    note: str
