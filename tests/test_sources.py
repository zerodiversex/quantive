"""A statement source is a catalog card. The load step calls the plugged one."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from quantive.api import create_app
from quantive.data.provider import AsOfNotSupported
from quantive.data.sources import SOURCES, SourceCard, SourceCatalog
from quantive.data.statements import RawFinancials
from quantive.models import StepStatus
from quantive.pipeline import run_classification


def test_the_catalog_starts_with_yahoo():
    yahoo = SOURCES.get("yahoo")
    web = SOURCES.get("web")
    assert yahoo is not None
    assert yahoo.label == "Yahoo"
    assert yahoo.current_only is True
    assert web is not None
    assert web.label == "Web search"
    assert web.current_only is True


def test_paid_and_free_sources_are_listed():
    listed = {card.id: card for card in SOURCES.cards()}
    assert listed["yahoo"].credential == "none"
    assert listed["web"].credential == "none"
    assert listed["edgar"].credential == "user_agent"
    assert listed["eodhd"].credential == "api_key"
    assert listed["fmp"].credential == "api_key"
    assert listed["datasets"].credential == "api_key"
    assert listed["shamburg"].credential == "api_key"
    assert listed["openbb"].credential == "connector"
    assert listed["factset"].credential == "connector"
    assert listed["bloomberg"].credential == "connector"
    assert listed["lseg"].credential == "connector"


def test_a_saved_key_waits_for_the_connector(tmp_path):
    bare = SOURCES.build("eodhd", tmp_path)
    with pytest.raises(LookupError, match="needs an API key"):
        bare.snapshot("OR.PA")
    plugged = SOURCES.build("eodhd", tmp_path, key="secret")
    with pytest.raises(LookupError, match="not installed yet"):
        plugged.snapshot("OR.PA")
    edgar = SOURCES.build("edgar", tmp_path)
    with pytest.raises(LookupError, match="name and email"):
        edgar.snapshot("OR.PA")
    factset = SOURCES.build("factset", tmp_path)
    with pytest.raises(LookupError, match="connector address"):
        factset.snapshot("OR.PA")


def test_yahoo_source_rejects_a_past_date(tmp_path):
    provider = SOURCES.build("yahoo", tmp_path)
    with pytest.raises(AsOfNotSupported):
        provider.snapshot("SAP.DE", as_of=date(2019, 1, 1))


def test_a_second_source_can_be_plugged(tmp_path):
    seen: list[str] = []

    def adapter(output_dir):
        assert output_dir == tmp_path

        class Provider:
            def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
                seen.append(ticker)
                return _books(ticker)

        return Provider()

    catalog = SourceCatalog()
    catalog.register(SourceCard("paid", "Paid", True, adapter))
    run = run_classification(
        ["OR.PA"],
        None,
        _Fx(),
        tmp_path,
        depth="screen",
        source="paid",
        sources=catalog,
    )
    assert seen == ["OR.PA"]
    assert run.status == StepStatus.completed
    assert run.rows[0].name == "Paid Books"
    details = {todo.id: todo.detail for todo in run.todos}
    assert details["load"] == "1 statements, 0 failed"


def test_an_injected_provider_is_not_replaced(tmp_path):
    seen: list[str] = []

    class Injected:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            seen.append(ticker)
            return _books(ticker)

    def adapter(output_dir):
        raise AssertionError("catalog")

    catalog = SourceCatalog()
    catalog.register(SourceCard("paid", "Paid", True, adapter))
    run = run_classification(
        ["OR.PA"],
        Injected(),
        _Fx(),
        tmp_path,
        depth="screen",
        source="paid",
        sources=catalog,
    )
    assert seen == ["OR.PA"]
    assert run.rows[0].name == "Paid Books"


def test_an_unknown_source_fails_the_load_task(tmp_path):
    run = run_classification(["OR.PA"], None, object(), tmp_path, depth="screen", source="missing")
    todos = {todo.id: todo for todo in run.todos}
    assert todos["resolve"].status == StepStatus.completed
    assert todos["load"].status == StepStatus.failed
    assert todos["load"].detail is not None
    assert "Unknown source: missing" in todos["load"].detail
    assert todos["normalize"].status == StepStatus.pending


def test_sources_route_lists_yahoo():
    client = TestClient(create_app())
    response = client.get("/sources")
    assert response.status_code == 200
    listed = {item["id"]: item for item in response.json()}
    assert listed["yahoo"]["label"] == "Yahoo"
    assert listed["yahoo"]["current_only"] is True
    assert listed["web"]["label"] == "Web search"
    assert "published annual figures" in listed["web"]["note"]
    assert listed["eodhd"]["credential"] == "api_key"
    assert listed["openbb"]["credential"] == "connector"


def test_classify_uses_the_plugged_source(tmp_path):
    seen: list[str] = []

    def adapter(output_dir):
        class Provider:
            def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
                seen.append(ticker)
                return _books(ticker)

        return Provider()

    SOURCES.register(SourceCard("paid", "Paid", True, adapter))
    try:
        client = TestClient(create_app(output_dir=tmp_path, fx=_Fx()))
        response = client.post(
            "/classify",
            json={"tickers": ["OR.PA"], "source": "paid", "depth": "screen"},
        )
    finally:
        SOURCES.remove("paid")
    assert response.status_code == 200
    body = response.json()
    assert seen == ["OR.PA"]
    assert body["rows"][0]["name"] == "Paid Books"
    todos = {todo["id"]: todo for todo in body["todos"]}
    assert todos["load"]["status"] == "completed"


def test_web_search_copies_only_cited_figures():
    from quantive.data.web import FoundStatements, WebProvider

    def searcher(ticker: str) -> FoundStatements:
        assert ticker == "SAMPLE.PA"
        return FoundStatements(
            name="Sample SA",
            currency="EUR",
            diluted_eps=[4.36, 3.90, 3.48, 3.10],
            total_revenue=[137.0, 123.0, 111.0, 100.0],
            pages=["https://example.com/annual-report"],
        )

    raw = WebProvider(searcher=searcher).snapshot("SAMPLE.PA")
    assert raw.name == "Sample SA"
    assert raw.currency == "EUR"
    assert raw.diluted_eps == [4.36, 3.90, 3.48, 3.10]
    assert raw.total_revenue == [137.0, 123.0, 111.0, 100.0]
    assert raw.operating_income is None


def test_web_search_refuses_a_figure_with_no_page():
    from quantive.data.web import FoundStatements, WebProvider

    def searcher(ticker: str) -> FoundStatements:
        return FoundStatements(diluted_eps=[1.0], total_revenue=[10.0], pages=[])

    with pytest.raises(LookupError, match="did not cite a page"):
        WebProvider(searcher=searcher).snapshot("SAMPLE.PA")


def test_web_search_reuses_the_same_day(tmp_path, monkeypatch):
    from quantive.data.cache import JsonCache
    from quantive.data.web import FoundStatements, WebProvider

    copied: list[str] = []
    monkeypatch.setattr("quantive.db.copy_saved", lambda *args: copied.append(args[0]))
    calls = {"n": 0}

    def searcher(ticker: str) -> FoundStatements:
        calls["n"] += 1
        assert ticker == "SAMPLE.PA"
        return FoundStatements(
            name="Sample SA",
            currency="EUR",
            diluted_eps=[4.0, 3.0, 2.0, 1.0],
            total_revenue=[40.0, 30.0, 20.0, 10.0],
            pages=["https://example.com/annual-report"],
        )

    provider = WebProvider(
        searcher=searcher,
        cache=JsonCache(tmp_path / "web", kind="web_statements", output_dir=tmp_path),
        today=lambda: date(2026, 12, 9),
    )
    assert provider.snapshot("SAMPLE.PA").name == "Sample SA"
    assert provider.snapshot("SAMPLE.PA").total_revenue == [40.0, 30.0, 20.0, 10.0]
    assert calls["n"] == 1
    assert copied == ["web_statements"]
    assert (tmp_path / "web" / "SAMPLE.PA" / "2026-12-09.json").is_file()


def test_web_search_reads_a_percent_yield_as_a_fraction():
    from quantive.data.web import FoundStatements, statements_from_search

    raw = statements_from_search(
        "GLE.PA",
        FoundStatements(
            diluted_eps=[6.8, 4.4, 2.2, 1.1],
            total_revenue=[27.0, 26.0, 25.0, 24.0],
            dividend_yield=2.58,
            pages=["See https://example.com/annual-report.pdf."],
        ),
    )
    assert raw.dividend_yield == 0.0258
    assert raw.diluted_eps == [6.8, 4.4, 2.2, 1.1]


def test_web_search_continues_a_paused_search_and_opens_the_filing(monkeypatch):
    import json

    from quantive.data.web import search_statements

    text = json.dumps(
        {
            "name": "Sample SA",
            "currency": "EUR",
            "diluted_eps": [4.0, 3.0, 2.0, 1.0],
            "total_revenue": [40.0, 30.0, 20.0, 10.0],
            "operating_income": [],
            "net_income": [],
            "market_cap": None,
            "dividend_yield": None,
            "trailing_pe": None,
            "cash": None,
            "total_debt": None,
            "equity": None,
            "business_summary": "",
            "pages": [],
        }
    )
    script = [
        _Reply(
            {
                "stop_reason": "pause_turn",
                "container": {"id": "container_1"},
                "content": [
                    {
                        "type": "server_tool_use",
                        "name": "web_search",
                        "input": {"query": "SAMPLE.PA annual report"},
                    },
                    {
                        "type": "web_search_tool_result",
                        "content": [
                            {
                                "type": "web_search_result",
                                "url": "https://example.com/annual-report.pdf",
                            }
                        ],
                    },
                ],
            }
        ),
        _Reply(
            {
                "stop_reason": "end_turn",
                "content": [
                    {"type": "server_tool_use", "name": "web_fetch", "input": {}},
                    {"type": "text", "text": text},
                ],
            }
        ),
    ]
    client = _ScriptedClient(script)
    monkeypatch.setattr("quantive.data.web.read_api_key", lambda: "test-key")
    monkeypatch.setattr("quantive.data.web.httpx.Client", lambda timeout: client)

    found = search_statements("SAMPLE.PA")

    assert found.pages == ["https://example.com/annual-report.pdf"]
    assert found.diluted_eps == [4.0, 3.0, 2.0, 1.0]
    assert len(client.bodies) == 2
    assert client.bodies[1]["container"] == "container_1"
    assert client.bodies[1]["messages"][1]["role"] == "assistant"
    assert client.bodies[0]["max_tokens"] == 16000
    tool_types = [tool["type"] for tool in client.bodies[0]["tools"]]
    assert tool_types == ["web_search_20260318", "web_fetch_20260318"]


def test_web_search_needs_a_key(monkeypatch):
    from quantive.data.web import WebProvider

    monkeypatch.setattr("quantive.data.web.read_api_key", lambda: None)
    with pytest.raises(LookupError, match="ANTHROPIC_API_KEY"):
        WebProvider().snapshot("SAMPLE.PA")


def test_web_source_rejects_a_past_date(tmp_path):
    provider = SOURCES.build("web", tmp_path)
    with pytest.raises(AsOfNotSupported):
        provider.snapshot("SAP.DE", as_of=date(2019, 1, 1))


class _Reply:
    def __init__(self, payload: dict, status: int = 200) -> None:
        self.status_code = status
        self._payload = payload

    def json(self) -> dict:
        return self._payload


class _ScriptedClient:
    def __init__(self, replies: list[_Reply]) -> None:
        self._replies = list(replies)
        self.bodies: list[dict] = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, headers, json):
        del url, headers
        self.bodies.append(json)
        return self._replies.pop(0)


class _Fx:
    def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
        return 1


def _books(ticker: str) -> RawFinancials:
    series = [2.2, 2.0, 1.8, 1.6]
    return RawFinancials(
        ticker=ticker,
        name="Paid Books",
        industry="Publishing",
        sector="Communication Services",
        currency="EUR",
        market_cap=20_000_000_000,
        dividend_yield=0.02,
        trailing_pe=18,
        diluted_eps=series,
        total_revenue=[value * 100 for value in series],
        operating_income=[20, 18, 16, 14],
        net_income=[12, 11, 10, 9],
        cash=10,
        total_debt=4,
        equity=40,
        business_summary="Paid Books sells books.",
    )
