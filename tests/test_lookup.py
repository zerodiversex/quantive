"""Listing lookup stays in front of the walk. A model cannot mint a symbol."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from quantive.api import create_app
from quantive.data.statements import RawFinancials
from quantive.lookup import (
    LOOKUP_MODEL,
    Unconfirmed,
    confirm_listing,
    confirm_tickers,
    lookup_line,
    resolve_query,
    rewrite_query,
)
from quantive.models import StepStatus
from quantive.pipeline import run_classification

ENEL = {
    "symbol": "ENEL.MI",
    "quoteType": "EQUITY",
    "longname": "Enel SpA",
}
BMW = {
    "symbol": "BMW.DE",
    "quoteType": "EQUITY",
    "shortname": "Bayerische Motoren Werke AG",
}


def _quote(symbol: str, name: str = "Enel SpA") -> dict:
    return {"symbol": symbol, "quoteType": "EQUITY", "shortName": name}


def test_an_exact_symbol_is_confirmed_without_a_search():
    calls: list[str] = []

    def searcher(query: str) -> list[dict]:
        calls.append(query)
        return []

    group = resolve_query("enel.mi", searcher, quoter=lambda symbol: _quote(symbol))
    assert calls == []
    assert group.status == "exact"
    assert group.candidates[0].symbol == "ENEL.MI"
    assert group.candidates[0].name == "Enel SpA"
    assert group.candidates[0].exchange == "Borsa Italiana"


def test_a_name_is_a_choice_even_when_one_listing_matches():
    group = resolve_query("enel", lambda query: [ENEL], quoter=lambda symbol: None)
    assert group.status == "choose"
    assert [item.symbol for item in group.candidates] == ["ENEL.MI"]
    assert group.candidates[0].exchange == "Borsa Italiana"


def test_us_listings_and_funds_are_not_candidates():
    quotes = [
        {"symbol": "ENLAY", "quoteType": "EQUITY", "shortname": "Enel Americas"},
        {"symbol": "AAPL", "quoteType": "EQUITY", "shortname": "Apple"},
        {"symbol": "ENEL.MI", "quoteType": "ETF", "longname": "Enel fund"},
        ENEL,
    ]
    group = resolve_query("enel", lambda query: quotes)
    assert [item.symbol for item in group.candidates] == ["ENEL.MI"]


def test_no_european_listing_stays_empty(monkeypatch):
    monkeypatch.setattr("quantive.story.read_api_key", lambda: None)
    calls: list[str] = []

    def searcher(query: str) -> list[dict]:
        calls.append(query)
        return [{"symbol": "ENLAY", "quoteType": "EQUITY", "shortname": "Enel Americas"}]

    group = resolve_query("italian utility", searcher)
    assert group.status == "none"
    assert group.candidates == ()
    assert calls == ["italian utility"]


def test_a_missing_symbol_does_not_ask_the_model():
    calls: list[str] = []

    def searcher(query: str) -> list[dict]:
        calls.append(query)
        return []

    def rewriter(text: str) -> str:
        calls.append(f"model:{text}")
        return "Enel"

    group = resolve_query("ZZZZ.PA", searcher, quoter=lambda symbol: None, rewriter=rewriter)
    assert group.status == "none"
    assert calls == ["ZZZZ.PA"]


def test_a_rewritten_name_is_searched_and_the_symbol_comes_from_the_tool():
    calls: list[str] = []

    def searcher(query: str) -> list[dict]:
        calls.append(query)
        if query == "Enel":
            return [ENEL]
        return []

    group = resolve_query("that italian utility", searcher, rewriter=lambda text: "Enel")
    assert group.status == "choose"
    assert group.candidates[0].symbol == "ENEL.MI"
    assert calls == ["that italian utility", "Enel"]


def test_the_model_cannot_invent_a_symbol():
    calls: list[str] = []

    def searcher(query: str) -> list[dict]:
        calls.append(query)
        if query == "ENEL.MI":
            return [ENEL]
        return []

    group = resolve_query("that italian utility", searcher, rewriter=lambda text: "ENEL.MI")
    assert group.status == "none"
    assert group.candidates == ()
    assert calls == ["that italian utility"]


def test_rewrite_drops_a_ticker(monkeypatch):
    monkeypatch.setattr("quantive.story.read_api_key", lambda: "test-key")

    def fake_json(system, model, prompt, api_key, client=None, name=""):
        assert name == LOOKUP_MODEL
        return model(query="ENEL.MI")

    monkeypatch.setattr("quantive.story.anthropic_json", fake_json)
    assert rewrite_query("that italian utility") is None


def test_rewrite_keeps_a_company_name(monkeypatch):
    monkeypatch.setattr("quantive.story.read_api_key", lambda: "test-key")

    def fake_json(system, model, prompt, api_key, client=None, name=""):
        return model(query="Enel")

    monkeypatch.setattr("quantive.story.anthropic_json", fake_json)
    assert rewrite_query("that italian utility") == "Enel"


def test_a_different_symbol_is_not_confirmation():
    info = {"symbol": "ENEL.MC", "quoteType": "EQUITY", "shortName": "Enel"}
    assert confirm_listing("ENEL.MI", quoter=lambda symbol: info) is None
    assert confirm_listing("AAPL", quoter=lambda symbol: _quote("AAPL", "Apple")) is None


def test_several_names_share_one_lookup():
    def searcher(query: str) -> list[dict]:
        return {"enel": [ENEL], "bmw": [BMW]}[query]

    groups = lookup_line("batch enel, bmw", searcher=searcher, quoter=lambda symbol: None)
    assert [group.input for group in groups] == ["enel", "bmw"]
    assert [group.status for group in groups] == ["choose", "choose"]
    assert [group.candidates[0].symbol for group in groups] == ["ENEL.MI", "BMW.DE"]


def test_spaced_symbols_resolve_without_a_menu():
    groups = lookup_line("ENEL.MI OR.PA")
    assert [group.status for group in groups] == ["exact", "exact"]
    assert [group.candidates[0].symbol for group in groups] == ["ENEL.MI", "OR.PA"]


def test_confirm_tickers_names_the_misses():
    with pytest.raises(Unconfirmed, match="No confirmed European listing for ENEL"):
        confirm_tickers(["ENEL"])


def test_lookup_returns_a_choice_and_does_not_start_a_run(tmp_path):
    app = create_app(output_dir=tmp_path)
    app.state.searcher = lambda query: [ENEL]
    app.state.quoter = lambda symbol: None
    client = TestClient(app)
    response = client.post("/lookup", json={"text": "enel"})
    assert response.status_code == 200
    group = response.json()["groups"][0]
    assert group["status"] == "choose"
    assert group["candidates"][0]["symbol"] == "ENEL.MI"
    assert group["candidates"][0]["exchange"] == "Borsa Italiana"
    assert not (tmp_path / "runs").exists()
    blank = client.post("/lookup", json={"text": "  "})
    assert blank.status_code == 400


def test_ticker_search_and_quote_are_reused_the_same_day(tmp_path, monkeypatch):
    from quantive.lookup import ListingCache

    copied: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "quantive.db.copy_saved",
        lambda *args: copied.append((args[0], args[1])),
    )
    calls = {"search": 0, "quote": 0}

    def search(query: str) -> list[dict]:
        calls["search"] += 1
        return [{"symbol": "GLE.PA", "quoteType": "EQUITY", "longName": "Societe Generale"}]

    def quote(symbol: str) -> dict:
        calls["quote"] += 1
        return {"symbol": symbol, "quoteType": "EQUITY", "shortName": "Societe Generale"}

    cache = ListingCache(tmp_path, output_dir=tmp_path, today=lambda: date(2026, 12, 9))
    searcher = cache.searches(search)
    quoter = cache.quotes(quote)
    first = lookup_line("Societe Generale", searcher=searcher, quoter=quoter, rewriter=lambda text: None)
    second = lookup_line("societe generale", searcher=searcher, quoter=quoter, rewriter=lambda text: None)
    assert first[0].candidates[0].symbol == "GLE.PA"
    assert second[0].candidates[0].name == "Societe Generale"
    assert confirm_listing("GLE.PA", quoter=quoter).name == "Societe Generale"
    assert confirm_listing("GLE.PA", quoter=quoter).symbol == "GLE.PA"
    assert calls == {"search": 1, "quote": 1}
    assert copied[0][0] == "listing_search"
    assert copied[1] == ("listing_quote", "GLE.PA:2026-12-09")


def test_a_missing_quote_is_reused_the_same_day(tmp_path):
    from quantive.lookup import ListingCache

    calls = {"n": 0}

    def quote(symbol: str) -> None:
        calls["n"] += 1
        return None

    cache = ListingCache(tmp_path, today=lambda: date(2026, 12, 9))
    quoter = cache.quotes(quote)
    assert confirm_listing("GLE.PA", quoter=quoter) is None
    assert confirm_listing("GLE.PA", quoter=quoter) is None
    assert calls["n"] == 1


def test_lookup_accepts_an_exact_symbol(tmp_path):
    app = create_app(output_dir=tmp_path)

    def searcher(query: str) -> list[dict]:
        raise AssertionError(query)

    app.state.searcher = searcher
    client = TestClient(app)
    response = client.post("/lookup", json={"text": "ENEL.MI"})
    assert response.status_code == 200
    group = response.json()["groups"][0]
    assert group["status"] == "exact"
    assert group["candidates"][0]["name"] == "ENEL.MI"
    assert group["candidates"][0]["exchange"] == "Borsa Italiana"


def test_resolve_stops_before_load(tmp_path, monkeypatch):
    monkeypatch.setattr("quantive.lookup.quote_symbol", lambda symbol: None)
    loaded: list[str] = []

    class Provider:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            loaded.append(ticker)
            raise AssertionError("load")

    run = run_classification(["ENEL.MI"], Provider(), object(), tmp_path, depth="screen")
    assert loaded == []
    assert run.status == StepStatus.failed
    todos = {todo.id: todo for todo in run.todos}
    assert todos["resolve"].status == StepStatus.failed
    assert todos["resolve"].detail == "No confirmed European listing for ENEL.MI."
    assert todos["load"].status == StepStatus.pending


def test_resolve_records_the_confirmed_name(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "quantive.lookup.quote_symbol",
        lambda symbol: {"symbol": symbol, "quoteType": "EQUITY", "shortName": "Enel SpA"},
    )

    class Provider:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            return _listed(ticker)

    class Fx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    run = run_classification(
        ["ENEL.MI"],
        Provider(),
        Fx(),
        tmp_path,
        narrator=lambda row: (_ for _ in ()).throw(AssertionError("story")),
        depth="screen",
    )
    assert run.status == StepStatus.completed
    details = {todo.id: todo.detail for todo in run.todos}
    assert details["resolve"] == "ENEL.MI Enel SpA"


def _listed(ticker: str) -> RawFinancials:
    series = [1.4, 1.25, 1.12, 1.0]
    return RawFinancials(
        ticker=ticker,
        name=ticker,
        industry="Utilities - Regulated Electric",
        currency="EUR",
        market_cap=20_000_000_000,
        dividend_yield=0.03,
        trailing_pe=12,
        diluted_eps=series,
        total_revenue=[value * 100 for value in series],
        operating_income=[12, 11, 10, 9],
        cash=10,
        total_debt=4,
        equity=80,
    )
