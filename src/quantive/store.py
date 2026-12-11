"""Rows that match the running app. The local file is already written."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert

from quantive.tables import (
    Artifact,
    CatalogAgent,
    CatalogSource,
    CatalogStyle,
    Company,
    Evidence,
    Headline,
    ListingQuote,
    ListingSearch,
    ResearchRun,
    StatementSnapshot,
)

_STATEMENT_SOURCES = {
    "statements": "loaded",
    "yahoo_statements": "yahoo",
    "web_statements": "web",
}


@dataclass(frozen=True)
class Upsert:
    model: type
    values: dict
    keys: tuple[str, ...]


@dataclass(frozen=True)
class Clear:
    model: type
    column: str
    value: object


@dataclass(frozen=True)
class Insert:
    row: object


def save_payload(session, kind: str, key: str, body: dict) -> None:
    for step in changes(kind, key, body):
        if isinstance(step, Upsert):
            _upsert(session, step.model, step.values, step.keys)
        elif isinstance(step, Clear):
            column = getattr(step.model, step.column)
            session.execute(step.model.__table__.delete().where(column == step.value))
        else:
            session.add(step.row)


def changes(kind: str, key: str, body: dict) -> list[Upsert | Clear | Insert]:
    if kind in _STATEMENT_SOURCES:
        return _statement(_STATEMENT_SOURCES[kind], key, body)
    if kind == "record":
        return _company(key, body)
    if kind == "news":
        return _headlines(key, body)
    if kind == "evidence":
        return _evidence(key, body)
    if kind == "run":
        return _run(key, body)
    if kind == "listing_search":
        return _search(key, body)
    if kind == "listing_quote":
        return _quote(key, body)
    return _artifact(kind, key, body)


def sync_rows(session) -> None:
    """Replace the catalog with the agents, styles, and sources this process loaded."""
    session.execute(CatalogAgent.__table__.delete())
    for row in agent_rows():
        session.add(row)
    session.execute(CatalogStyle.__table__.delete())
    for row in style_rows():
        session.add(row)
    session.execute(CatalogSource.__table__.delete())
    for row in source_rows():
        session.add(row)


def agent_rows() -> list[CatalogAgent]:
    from quantive.agents import DEFAULT

    rows: list[CatalogAgent] = []
    for slot, table in DEFAULT.agents.items():
        for spec in table.values():
            prompts = spec.prompts
            rows.append(
                CatalogAgent(
                    slot=slot,
                    id=spec.id,
                    kind=spec.kind,
                    model=spec.model,
                    prompt_name=spec.prompt_name,
                    steps=list(spec.steps),
                    tools=list(spec.tools),
                    system_prompt=prompts.system if prompts else None,
                    base_prompt=prompts.base if prompts else None,
                    rewrite_prompt=prompts.rewrite if prompts else None,
                )
            )
    return rows


def style_rows() -> list[CatalogStyle]:
    from quantive.agents import DEFAULT

    return [
        CatalogStyle(
            id=style.id,
            label=style.label,
            classify_agent=style.classify,
            valuation_agent=style.valuation,
            drafts=[{"slot": slot, "agent": agent_id} for slot, agent_id in style.drafts],
        )
        for style in DEFAULT.styles.values()
    ]


def source_rows() -> list[CatalogSource]:
    from quantive.data.sources import SOURCES

    return [
        CatalogSource(
            id=card.id,
            label=card.label,
            current_only=card.current_only,
            credential=card.credential,
            note=card.note,
        )
        for card in SOURCES.cards()
    ]


def _upsert(session, model, values: dict, keys: tuple[str, ...]) -> None:
    statement = pg_insert(model).values(**values)
    excluded = statement.excluded
    updates = {name: getattr(excluded, name) for name in values if name not in keys}
    if "updated_at" in model.__table__.c:
        updates["updated_at"] = func.now()
    session.execute(statement.on_conflict_do_update(index_elements=list(keys), set_=updates))


def _statement(source: str, key: str, body: dict) -> list[Upsert]:
    if source == "loaded":
        ticker = str(body.get("ticker") or key)
        as_of = _day(body.get("pulled_on")) or date.today()
    else:
        ticker, as_of = _keyed_day(key)
        if ticker is None or as_of is None:
            return []
    return [
        Upsert(
            StatementSnapshot,
            {
                "ticker": ticker,
                "source": source,
                "as_of": as_of,
                "name": _text(body.get("name")),
                "currency": _text(body.get("currency")),
                "market_cap": _number(body.get("market_cap")),
                "dividend_yield": _number(body.get("dividend_yield")),
                "trailing_pe": _number(body.get("trailing_pe")),
                "diluted_eps": body.get("diluted_eps") or [],
                "total_revenue": body.get("total_revenue") or [],
                "operating_income": body.get("operating_income") or [],
                "net_income": body.get("net_income") or [],
                "cash": _number(body.get("cash")),
                "total_debt": _number(body.get("total_debt")),
                "equity": _number(body.get("equity")),
                "business_summary": _text(body.get("business_summary")),
                "body": body,
            },
            ("ticker", "source", "as_of"),
        )
    ]


def _company(key: str, body: dict) -> list[Upsert]:
    return [
        Upsert(
            Company,
            {
                "ticker": _text(body.get("ticker")) or key,
                "name": _text(body.get("name")),
                "state": _text(body.get("state")),
                "category": _text(body.get("category")),
                "category_label": _text(body.get("category_label")),
                "active_style": _text(body.get("active_style")),
                "block_reason": _text(body.get("block_reason")),
                "confidence": _number(body.get("confidence")),
                "peg": _number(body.get("peg")),
                "pegy": _number(body.get("pegy")),
                "pegy_band": _text(body.get("pegy_band")),
                "weight": _number(body.get("weight")),
                "sector": _text(body.get("sector")),
                "country": _text(body.get("country")),
                "record": body,
            },
            ("ticker",),
        )
    ]


def _headlines(key: str, body: dict) -> list[Clear | Insert]:
    ticker = _text(body.get("ticker")) or key
    steps: list[Clear | Insert] = [Clear(Headline, "ticker", ticker)]
    headlines = body.get("headlines")
    if not isinstance(headlines, list):
        return steps
    for position, item in enumerate(headlines):
        if not isinstance(item, dict):
            continue
        title = _text(item.get("title"))
        if not title:
            continue
        steps.append(
            Insert(
                Headline(
                    ticker=ticker,
                    position=position,
                    title=title,
                    publisher=_text(item.get("publisher")),
                    link=_text(item.get("link")),
                    published=_text(item.get("published")),
                )
            )
        )
    return steps


def _evidence(key: str, body: dict) -> list[Upsert]:
    return [
        Upsert(
            Evidence,
            {
                "ticker": key,
                "source": _text(body.get("source")),
                "period_end": _text(body.get("period_end")),
                "body": body,
            },
            ("ticker",),
        )
    ]


def _run(key: str, body: dict) -> list[Upsert]:
    tickers = body.get("tickers")
    if not isinstance(tickers, list):
        tickers = []
    return [
        Upsert(
            ResearchRun,
            {
                "id": key,
                "status": _text(body.get("status")) or "in_progress",
                "tickers": [str(item) for item in tickers],
                "created_at": _moment(body.get("created_at")),
                "record": body,
            },
            ("id",),
        )
    ]


def _search(key: str, body: dict) -> list[Upsert]:
    query_key, day = _keyed_day(key)
    if query_key is None or day is None:
        return []
    quotes = body.get("quotes")
    return [
        Upsert(
            ListingSearch,
            {
                "query_key": query_key,
                "day": day,
                "query": _text(body.get("query")),
                "quotes": quotes if isinstance(quotes, list) else [],
            },
            ("query_key", "day"),
        )
    ]


def _quote(key: str, body: dict) -> list[Upsert]:
    ticker, day = _keyed_day(key)
    if ticker is None or day is None:
        return []
    info = body.get("info")
    return [
        Upsert(
            ListingQuote,
            {
                "ticker": ticker,
                "day": day,
                "miss": bool(body.get("miss")),
                "info": info if isinstance(info, dict) else None,
            },
            ("ticker", "day"),
        )
    ]


def _artifact(kind: str, key: str, body: dict) -> list[Upsert]:
    return [Upsert(Artifact, {"kind": kind, "item_key": key, "body": body}, ("kind", "item_key"))]


def _keyed_day(key: str) -> tuple[str | None, date | None]:
    ticker, separator, raw = key.rpartition(":")
    if not separator:
        return None, None
    return ticker, _day(raw)


def _day(value: object) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _moment(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def _number(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None
