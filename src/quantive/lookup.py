"""European listing lookup. A model may rewrite a search. It does not choose the symbol."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from quantive.filings import ticker_suffix
from quantive.issuer import EXCHANGES

log = logging.getLogger("quantive.run")
LOOKUP_MODEL = "claude-haiku-4-5"
_LISTING_SCHEMA = 1
_BATCH = re.compile(r"^(?:batch|classify\s+--batch|classify)\b", re.IGNORECASE)
_REWRITE_SYSTEM = (
    "Turn the words into a short company name for a European stock search. "
    "Use the company name only. Do not include a ticker or an exchange code."
)


class SearchRewrite(BaseModel):
    query: str


class Unconfirmed(Exception):
    """The symbol is not one confirmed European listing."""


@dataclass(frozen=True)
class Candidate:
    symbol: str
    name: str
    exchange: str


@dataclass(frozen=True)
class QueryGroup:
    input: str
    status: str
    candidates: tuple[Candidate, ...]


def split_queries(line: str) -> list[str]:
    """Comma-separated names stay phrases. Spaced symbols such as ENEL.MI OR.PA split."""
    rest = _BATCH.sub(" ", line.strip())
    found: list[str] = []
    for chunk in re.split(r"[,;\n]+", rest):
        text = " ".join(chunk.split())
        if not text:
            continue
        words = text.split(" ")
        if len(words) > 1 and all(_known_symbol(word) for word in words):
            found.extend(words)
        else:
            found.append(text)
    return found


def lookup_line(
    text: str,
    searcher: Callable[[str], list[dict]] | None = None,
    quoter: Callable[[str], dict | None] | None = None,
    rewriter: Callable[[str], str | None] | None = None,
) -> list[QueryGroup]:
    """One group per name or ticker. This does not start a run."""
    queries = split_queries(text)
    if not queries:
        raise ValueError("Provide a name or a ticker.")
    search = searcher or yahoo_search
    quote = quoter or quote_symbol
    revise = rewrite_query if rewriter is None else rewriter
    return [resolve_query(query, search, quote, revise) for query in queries]


def resolve_query(
    text: str,
    searcher: Callable[[str], list[dict]],
    quoter: Callable[[str], dict | None] | None = None,
    rewriter: Callable[[str], str | None] | None = None,
) -> QueryGroup:
    raw = " ".join(text.split())
    token = raw.upper()
    quote = quoter or quote_symbol
    revise = rewrite_query if rewriter is None else rewriter
    if _known_symbol(raw):
        found = confirm_listing(token, quoter=quote)
        if found is not None:
            return QueryGroup(input=raw, status="exact", candidates=(found,))
    candidates = candidates_from_quotes(_quotes(searcher, raw))
    if len(candidates) == 1 and candidates[0].symbol == token:
        return QueryGroup(input=raw, status="exact", candidates=tuple(candidates))
    if candidates:
        return QueryGroup(input=raw, status="choose", candidates=tuple(candidates))
    if _known_symbol(raw):
        return QueryGroup(input=raw, status="none", candidates=())
    rewritten = _rewritten(raw, revise)
    if rewritten:
        again = candidates_from_quotes(_quotes(searcher, rewritten))
        if again:
            return QueryGroup(input=raw, status="choose", candidates=tuple(again))
    return QueryGroup(input=raw, status="none", candidates=())


def confirm_tickers(
    tickers: list[str],
    quoter: Callable[[str], dict | None] | None = None,
) -> list[Candidate]:
    confirmed: list[Candidate] = []
    missed: list[str] = []
    for ticker in tickers:
        found = confirm_listing(ticker, quoter=quoter)
        if found is None:
            missed.append(ticker)
        else:
            confirmed.append(found)
    if missed:
        raise Unconfirmed(f"No confirmed European listing for {', '.join(missed)}.")
    return confirmed


def confirm_listing(
    symbol: str,
    quoter: Callable[[str], dict | None] | None = None,
) -> Candidate | None:
    """A quote for this exact symbol. A different symbol is not a confirmation."""
    token = symbol.strip().upper()
    exchange = EXCHANGES.get(ticker_suffix(token))
    if not token or exchange is None or any(char.isspace() for char in symbol.strip()):
        return None
    read = quoter or quote_symbol
    try:
        info = read(token)
    except Exception:
        return None
    if not isinstance(info, dict) or not _equity(info):
        return None
    returned = str(info.get("symbol") or token).strip().upper()
    if returned != token:
        return None
    return Candidate(symbol=token, name=_name(info, token), exchange=exchange)


def candidates_from_quotes(quotes: list[dict]) -> list[Candidate]:
    found: list[Candidate] = []
    seen: set[str] = set()
    for quote in quotes:
        if not isinstance(quote, dict) or not _equity(quote):
            continue
        symbol = str(quote.get("symbol") or "").strip().upper()
        exchange = EXCHANGES.get(ticker_suffix(symbol))
        if not symbol or exchange is None or symbol in seen:
            continue
        seen.add(symbol)
        found.append(Candidate(symbol=symbol, name=_name(quote, symbol), exchange=exchange))
        if len(found) == 8:
            break
    return found


def rewrite_query(text: str) -> str | None:
    """One light rewrite into search words. A ticker in the reply is dropped."""
    from quantive.story import anthropic_json, read_api_key

    key = read_api_key()
    if not key:
        return None
    try:
        found = anthropic_json(
            _REWRITE_SYSTEM,
            SearchRewrite,
            text.strip(),
            api_key=key,
            name=LOOKUP_MODEL,
        )
    except Exception:
        return None
    query = " ".join(found.query.split())
    if not query or _symbol_like(query):
        return None
    return query


def yahoo_search(query: str) -> list[dict]:
    try:
        import yfinance as yf

        try:
            found = yf.Search(query, max_results=8, news_count=0, lists_count=0)
        except TypeError:
            found = yf.Search(query)
        quotes = getattr(found, "quotes", None) or []
    except Exception:
        return []
    return [item for item in quotes if isinstance(item, dict)]


def quote_symbol(symbol: str) -> dict | None:
    try:
        import yfinance as yf

        info = yf.Ticker(symbol).info
    except Exception:
        return None
    if not isinstance(info, dict):
        return None
    if not info.get("symbol") and not info.get("shortName") and not info.get("longName"):
        return None
    return info


def _quotes(searcher: Callable[[str], list[dict]], query: str) -> list[dict]:
    try:
        quotes = searcher(query)
    except Exception:
        return []
    return list(quotes or [])


def _rewritten(text: str, rewriter: Callable[[str], str | None]) -> str | None:
    try:
        raw = rewriter(text)
    except Exception:
        return None
    if raw is None:
        return None
    query = " ".join(str(raw).split())
    if not query or query.casefold() == text.strip().casefold() or _symbol_like(query):
        return None
    return query


def _known_symbol(text: str) -> bool:
    token = text.strip().upper()
    if not token or any(char.isspace() for char in text.strip()):
        return False
    return ticker_suffix(token) in EXCHANGES


def _symbol_like(text: str) -> bool:
    return any(ticker_suffix(token) in EXCHANGES for token in text.replace(",", " ").split())


def _equity(payload: dict) -> bool:
    kind = str(payload.get("quoteType") or payload.get("typeDisp") or "").upper()
    return kind == "EQUITY"


class ListingCache:
    """Ticker searches and quotes for one day. The next day asks again."""

    def __init__(self, root: Path, *, output_dir: Path | None = None, today=None) -> None:
        self.root = root
        self.output_dir = output_dir or root
        self._today = today or date.today

    def searches(self, searcher: Callable[[str], list[dict]]) -> Callable[[str], list[dict]]:
        def search(query: str) -> list[dict]:
            folded = " ".join(query.split())
            name = _query_name(folded)
            cached = self._read("searches", name)
            if cached is not None:
                log.info("query=%s listing_search cache=hit", folded[:80])
                quotes = cached.get("quotes")
                if not isinstance(quotes, list):
                    return []
                return [item for item in quotes if isinstance(item, dict)]
            found = list(searcher(query) or [])
            quotes = [_plain(item) for item in found if isinstance(item, dict)]
            self._write(
                "searches",
                name,
                {"query": folded, "quotes": quotes},
                kind="listing_search",
                key=name,
            )
            return quotes

        return search

    def quotes(self, quoter: Callable[[str], dict | None]) -> Callable[[str], dict | None]:
        def read(symbol: str) -> dict | None:
            token = symbol.strip().upper()
            cached = self._read("quotes", _safe(token))
            if cached is not None:
                log.info("ticker=%s listing_quote cache=hit", token)
                if cached.get("miss"):
                    return None
                info = cached.get("info")
                return info if isinstance(info, dict) else None
            info = quoter(symbol)
            stored = _plain(info) if isinstance(info, dict) else None
            self._write(
                "quotes",
                _safe(token),
                {"miss": stored is None, "info": stored},
                kind="listing_quote",
                key=token,
            )
            return stored

        return read

    def _read(self, folder: str, name: str) -> dict | None:
        path = self._path(folder, name)
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict) or payload.get("schema") != _LISTING_SCHEMA:
            return None
        return payload

    def _write(self, folder: str, name: str, body: dict, *, kind: str, key: str) -> None:
        day = self._day()
        path = self._path(folder, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"schema": _LISTING_SCHEMA, **body}
        path.write_text(json.dumps(payload), encoding="utf-8")
        from quantive.db import copy_saved

        copy_saved(kind, f"{key}:{day.isoformat()}", path, payload, self.output_dir)

    def _path(self, folder: str, name: str) -> Path:
        return self.root / folder / name / f"{self._day().isoformat()}.json"

    def _day(self) -> date:
        today = self._today() if callable(self._today) else self._today
        return today


def _query_name(query: str) -> str:
    folded = " ".join(query.casefold().split())
    return hashlib.sha256(folded.encode()).hexdigest()[:16]


def _safe(token: str) -> str:
    return token.replace("/", "_").replace("\\", "_")


def _plain(value):
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    item = getattr(value, "item", None)
    if callable(item):
        try:
            return _plain(item())
        except Exception:
            return str(value)
    return str(value)


def _name(payload: dict, fallback: str) -> str:
    for key in ("longName", "longname", "shortName", "shortname"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return fallback
