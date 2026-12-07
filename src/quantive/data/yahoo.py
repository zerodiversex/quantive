from datetime import date

from quantive.data.cache import JsonCache
from quantive.data.parse import statements_from_frames
from quantive.data.provider import require_current
from quantive.data.statements import RawFinancials


class YahooProvider:
    def __init__(self, cache: JsonCache | None = None, downloader=None, today=None) -> None:
        self.cache = cache
        self.downloader = downloader or download_yahoo
        self._today = today or date.today

    def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
        today = self._today() if callable(self._today) else self._today
        require_current(as_of, today)
        if self.cache is not None:
            cached = self.cache.load(ticker, today)
            if cached is not None:
                return cached
        raw = self.downloader(ticker)
        if self.cache is not None:
            self.cache.store(ticker, today, raw)
        return raw


def download_yahoo(ticker: str) -> RawFinancials:
    import yfinance as yf

    symbol = yf.Ticker(ticker)
    info = _info(symbol)
    fast = _fast(symbol)
    income = _frame(symbol, "income_stmt")
    balance = _frame(symbol, "balance_sheet")
    cashflow = _frame(symbol, "cashflow")
    raw = statements_from_frames(ticker, info, income, balance, cashflow, fast)
    if raw.market_cap is None and not (raw.diluted_eps or raw.total_revenue):
        raise LookupError(f"Yahoo returned no usable statements for {ticker}.")
    return raw


def _info(symbol) -> dict:
    try:
        payload = symbol.info or {}
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _fast(symbol) -> dict:
    try:
        fast = symbol.fast_info
    except Exception:
        return {}
    return {
        "currency": _read(fast, "currency"),
        "market_cap": _read(fast, "market_cap"),
    }


def _frame(symbol, name: str):
    try:
        return getattr(symbol, name)
    except Exception:
        return None


def _read(obj, key: str):
    try:
        return obj[key]
    except Exception:
        return getattr(obj, key, None)
