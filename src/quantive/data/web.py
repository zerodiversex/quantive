"""Copy published annual figures from a web search. A blank field was not on the page."""

import logging
import re
from collections.abc import Callable
from datetime import date

import httpx
from pydantic import BaseModel, ConfigDict

from quantive.data.cache import JsonCache
from quantive.data.statements import RawFinancials
from quantive.story import (
    ANTHROPIC_URL,
    ANTHROPIC_VERSION,
    STORY_MODEL,
    StoryUnavailable,
    _parse_message,
    read_api_key,
    strict_schema,
)

log = logging.getLogger("quantive.run")

_SYSTEM = (
    "Search, then open the annual report, the universal registration document, "
    "or the financial-statements PDF. A search snippet is not the statement. "
    "Copy four annual years when that document prints them. Use the longest stated "
    "annual table, not a two-year headline. If the full document is too large to open, "
    "open the key-figures page that prints the longer table. "
    "For a bank, total_revenue is net banking income (produit net bancaire) and "
    "diluted_eps is diluted earnings per share (BNPA dilué). Copy those stated lines. "
    "When the page states millions or billions, write the full number that scale states. "
    "Do not invent a missing year, annualize a quarter, or convert currency. "
    "Put the most recent year first, and keep at most four annual years. "
    "Cite every page you opened, as an https address."
)
_MAX_YEARS = 4
_MAX_TOKENS = 16000
_MAX_CONTINUATIONS = 3
_URL = re.compile(r"https?://[^\s)>\"]+")


class FoundStatements(BaseModel):
    """Figures a search copied. An empty list means the page did not state that series."""

    model_config = ConfigDict(extra="ignore")

    name: str = ""
    currency: str = ""
    diluted_eps: list[float] = []
    total_revenue: list[float] = []
    operating_income: list[float] = []
    net_income: list[float] = []
    market_cap: float | None = None
    dividend_yield: float | None = None
    trailing_pe: float | None = None
    cash: float | None = None
    total_debt: float | None = None
    equity: float | None = None
    business_summary: str = ""
    pages: list[str] = []


class WebProvider:
    def __init__(
        self,
        searcher: Callable[[str], FoundStatements] | None = None,
        cache: JsonCache | None = None,
        today=None,
    ) -> None:
        self.searcher = searcher or search_statements
        self.cache = cache
        self._today = today or date.today

    def snapshot(self, ticker: str, as_of=None) -> RawFinancials:
        del as_of
        today = self._today() if callable(self._today) else self._today
        if self.cache is not None:
            cached = self.cache.load(ticker, today)
            if cached is not None:
                log.info("ticker=%s web_search cache=hit", ticker)
                return cached
        found = self.searcher(ticker)
        raw = statements_from_search(ticker, found)
        if self.cache is not None:
            self.cache.store(ticker, today, raw)
        eps_years = len(raw.diluted_eps or [])
        revenue_years = len(raw.total_revenue or [])
        years = max(eps_years, revenue_years)
        log.info(
            "ticker=%s web_search eps_years=%s revenue_years=%s pages=%s",
            ticker,
            eps_years,
            revenue_years,
            len(_pages(found.pages)),
        )
        if years < _MAX_YEARS:
            log.warning("ticker=%s web_search short_series years=%s", ticker, years)
        return raw


def search_statements(ticker: str) -> FoundStatements:
    key = read_api_key()
    if not key:
        raise LookupError("ANTHROPIC_API_KEY is not set.")
    headers = {
        "x-api-key": key,
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json",
    }
    user = {
        "role": "user",
        "content": (
            f"Ticker {ticker}. Open the latest annual report and copy the four-year table."
        ),
    }
    payloads: list[dict] = []
    try:
        with httpx.Client(timeout=120) as client:
            response, payloads = _complete(client, headers, [user], direct_only=False)
            if _needs_direct_call(response):
                response, payloads = _complete(client, headers, [user], direct_only=True)
        found = FoundStatements.model_validate(_parse_message(response))
    except StoryUnavailable as exc:
        searches, fetches, stop = _trace(payloads)
        log.warning(
            "ticker=%s web_search failed stop=%s searches=%s fetches=%s error=%s",
            ticker,
            stop,
            searches,
            fetches,
            exc,
        )
        raise LookupError(str(exc)) from exc
    cited = _pages(list(found.pages))
    found.pages = cited or _pages(_harvest(payloads))
    searches, fetches, stop = _trace(payloads)
    log.info(
        "ticker=%s web_search stop=%s searches=%s fetches=%s",
        ticker,
        stop,
        searches,
        fetches,
    )
    return found


def statements_from_search(ticker: str, found: FoundStatements) -> RawFinancials:
    eps = _years(found.diluted_eps)
    revenue = _years(found.total_revenue)
    if not eps and not revenue:
        raise LookupError(f"Web search found no usable statements for {ticker}.")
    pages = _pages(found.pages)
    if not pages:
        raise LookupError(f"Web search did not cite a page for {ticker}.")
    summary = " ".join(found.business_summary.split())
    return RawFinancials(
        ticker=ticker,
        name=_text(found.name),
        currency=_text(found.currency),
        market_cap=found.market_cap,
        dividend_yield=_yield(found.dividend_yield),
        trailing_pe=found.trailing_pe,
        diluted_eps=eps,
        total_revenue=revenue,
        operating_income=_years(found.operating_income),
        net_income=_years(found.net_income),
        cash=found.cash,
        total_debt=found.total_debt,
        equity=found.equity,
        business_summary=summary or None,
    )


def _complete(
    client: httpx.Client,
    headers: dict[str, str],
    messages: list[dict],
    *,
    direct_only: bool,
) -> tuple[httpx.Response, list[dict]]:
    """Run the search turn, sending a paused assistant message back unchanged."""
    conversation = list(messages)
    response: httpx.Response | None = None
    payloads: list[dict] = []
    container: str | None = None
    for _ in range(_MAX_CONTINUATIONS + 1):
        response = client.post(
            ANTHROPIC_URL,
            headers=headers,
            json=_body(conversation, direct_only=direct_only, container=container),
        )
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        payloads.append(payload)
        if response.status_code >= 400 or payload.get("stop_reason") != "pause_turn":
            break
        content = payload.get("content")
        if not isinstance(content, list) or not content:
            break
        conversation.append({"role": "assistant", "content": content})
        container = _container_id(payload) or container
    if response is None:
        raise StoryUnavailable("Claude returned no story text.")
    return response, payloads


def _body(messages: list[dict], *, direct_only: bool, container: str | None) -> dict:
    callers = ["direct"] if direct_only else ["direct", "code_execution_20260120"]
    body = {
        "model": STORY_MODEL,
        "max_tokens": _MAX_TOKENS,
        "tools": [
            {
                "type": "web_search_20260318",
                "name": "web_search",
                "max_uses": 5,
                "allowed_callers": callers,
            },
            {
                "type": "web_fetch_20260318",
                "name": "web_fetch",
                "max_uses": 3,
                "max_content_tokens": 20000,
                "allowed_callers": callers,
            },
        ],
        "output_config": {
            "format": {"type": "json_schema", "schema": strict_schema(FoundStatements)},
        },
        "system": _SYSTEM,
        "messages": messages,
    }
    if container:
        body["container"] = container
    return body


def _needs_direct_call(response: httpx.Response) -> bool:
    if response.status_code < 400:
        return False
    try:
        payload = response.json()
    except ValueError:
        return False
    error = payload.get("error") if isinstance(payload, dict) else None
    message = error.get("message") if isinstance(error, dict) else ""
    return "allowed_callers" in str(message)


def _trace(payloads: list[dict]) -> tuple[int, int, str]:
    searches, fetches = _tool_counts(payloads)
    stop = ""
    if payloads:
        stop = str(payloads[-1].get("stop_reason") or "")
    return searches, fetches, stop


def _tool_counts(payloads: list[dict]) -> tuple[int, int]:
    searches = 0
    fetches = 0
    for payload in payloads:
        for block in payload.get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "server_tool_use":
                continue
            if block.get("name") == "web_search":
                searches += 1
            elif block.get("name") == "web_fetch":
                fetches += 1
    return searches, fetches


def _harvest(payloads: list[dict]) -> list[str]:
    urls: list[str] = []
    for payload in payloads:
        for block in payload.get("content") or []:
            if not isinstance(block, dict):
                continue
            content = block.get("content")
            if block.get("type") == "web_search_tool_result" and isinstance(content, list):
                urls.extend(
                    item.get("url", "")
                    for item in content
                    if isinstance(item, dict) and item.get("url")
                )
            elif block.get("type") == "web_fetch_tool_result" and isinstance(content, dict):
                url = content.get("url")
                if isinstance(url, str):
                    urls.append(url)
    return urls


def _container_id(payload: dict) -> str | None:
    container = payload.get("container")
    if isinstance(container, str) and container:
        return container
    if isinstance(container, dict):
        identifier = container.get("id")
        if isinstance(identifier, str) and identifier:
            return identifier
    return None


def _pages(values: list[str]) -> list[str]:
    pages: list[str] = []
    for value in values:
        text = value.strip()
        if text.startswith("www."):
            text = "https://" + text
        match = _URL.search(text)
        if match:
            pages.append(match.group(0).rstrip(".,"))
        elif text.startswith("http"):
            pages.append(text)
    return pages


def _years(values: list[float]) -> list[float] | None:
    series = list(values[:_MAX_YEARS])
    return series or None


def _yield(value: float | None) -> float | None:
    if value is None:
        return None
    # A page states 2.58 for 2.58%. The scorer uses a fraction, as Yahoo does.
    if value > 0.25:
        return value / 100
    return value


def _text(value: str) -> str | None:
    cleaned = " ".join(value.split())
    return cleaned or None
