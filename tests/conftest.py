"""Keep the specialist and committee calls off the network unless a test injects a completer."""

import pytest


@pytest.fixture(autouse=True)
def _no_live_model(monkeypatch):
    monkeypatch.setattr("quantive.specialists.read_api_key", lambda: None)
    monkeypatch.setattr("quantive.committee.read_api_key", lambda: None)
    monkeypatch.setattr("quantive.agents.drafts.read_api_key", lambda: None)
    monkeypatch.setattr("quantive.industry_agent.read_api_key", lambda: None)


@pytest.fixture(autouse=True)
def _no_live_lookup(monkeypatch):
    """Quote checks stay local. A known European suffix stands in for Yahoo."""

    def quote_symbol(symbol: str) -> dict | None:
        from quantive.filings import ticker_suffix
        from quantive.issuer import EXCHANGES

        if ticker_suffix(symbol) not in EXCHANGES:
            return None
        return {"symbol": symbol, "quoteType": "EQUITY", "shortName": symbol}

    def yahoo_search(query: str) -> list[dict]:
        raise AssertionError(f"live listing search: {query}")

    monkeypatch.setattr("quantive.lookup.quote_symbol", quote_symbol)
    monkeypatch.setattr("quantive.lookup.yahoo_search", yahoo_search)


@pytest.fixture(autouse=True)
def _keep_saves_local(monkeypatch):
    """Files stay the saved state. Tests do not write the development database."""
    monkeypatch.setattr("quantive.db.copy_saved", lambda *args, **kwargs: None)
    monkeypatch.setattr("quantive.db.sync_catalog", lambda: None)
