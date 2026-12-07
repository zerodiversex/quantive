from datetime import date, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from quantive.api import create_app
from quantive.assemble import build_features
from quantive.data.cache import JsonCache
from quantive.data.fx import FxRates
from quantive.data.parse import statements_from_frames
from quantive.data.provider import AsOfNotSupported
from quantive.data.statements import RawFinancials
from quantive.data.yahoo import YahooProvider
from quantive.filings import FilingText
from quantive.manager import TASKS, manage
from quantive.models import StepStatus, Story
from quantive.pipeline import run_classification
from quantive.runs import Run


def _growing(rate: float = 0.12) -> list[float]:
    start = 1.0
    values = [start]
    for _ in range(3):
        values.append(values[-1] * (1 + rate))
    values.reverse()
    return values


def test_three_year_cagr_and_euro_market_cap():
    series = _growing(0.10)
    raw = RawFinancials(
        ticker="SAP.DE",
        currency="EUR",
        market_cap=20_000_000_000,
        industry="Software - Application",
        diluted_eps=series,
        total_revenue=[value * 100 for value in series],
        operating_income=[11, 9, 12, 10],
        net_income=[8, 7, 6, 5],
        cash=30,
        total_debt=10,
        equity=50,
        dividends_paid=2,
        dividend_yield=0.02,
        trailing_pe=20,
    )
    snapshot = build_features(raw, eur_per_unit=1)
    assert snapshot.annual_years == 4
    assert snapshot.eps_cagr_3y == pytest.approx(0.10)
    assert snapshot.revenue_cagr_3y == pytest.approx(0.10)
    assert snapshot.market_cap_eur == 20_000_000_000
    assert snapshot.net_cash_to_market_cap == pytest.approx(20 / 20_000_000_000)
    assert snapshot.payout_ratio == pytest.approx(0.25)
    assert snapshot.fx_missing is False


def test_missing_fx_rate_leaves_size_blank():
    raw = RawFinancials(ticker="SHEL.L", currency="GBP", market_cap=10_000_000_000, diluted_eps=[1, 1, 1, 1])
    snapshot = build_features(raw, eur_per_unit=None)
    assert snapshot.market_cap_eur is None
    assert snapshot.fx_missing is True


def test_parser_reads_statement_names_most_recent_first():
    columns = [
        datetime(2024, 12, 31),
        datetime(2021, 12, 31),
        datetime(2023, 12, 31),
        datetime(2022, 12, 31),
    ]
    income = pd.DataFrame(
        [
            [1.3, 1.0, 1.2, 1.1],
            [130.0, 100.0, 120.0, 110.0],
            [20.0, 14.0, 18.0, 16.0],
            [8.0, 5.0, 7.0, 6.0],
        ],
        index=["Diluted EPS", "Total Revenue", "Operating Income", "Net Income"],
        columns=columns,
    )
    balance = pd.DataFrame(
        [[30.0], [10.0], [50.0], [4.0], [6.0]],
        index=[
            "Cash And Cash Equivalents",
            "Total Debt",
            "Stockholders Equity",
            "Inventory",
            "Receivables",
        ],
        columns=[columns[0]],
    )
    cashflow = pd.DataFrame([[-2.0]], index=["Cash Dividends Paid"], columns=[columns[0]])
    raw = statements_from_frames(
        "SAP.DE",
        {
            "shortName": "SAP",
            "industry": "Software - Application",
            "dividendYield": 2.0,
            "trailingPE": 20,
            "currency": "EUR",
        },
        income,
        balance,
        cashflow,
        {"market_cap": 20_000_000_000, "currency": "EUR"},
    )
    assert raw.name == "SAP"
    assert raw.diluted_eps == [1.3, 1.2, 1.1, 1.0]
    assert raw.dividends_paid == 2
    assert raw.dividend_yield == pytest.approx(0.02)
    assert raw.cash == 30


def test_eps_is_derived_when_the_statement_has_no_eps_row():
    columns = [datetime(2024, 12, 31), datetime(2023, 12, 31), datetime(2022, 12, 31), datetime(2021, 12, 31)]
    income = pd.DataFrame(
        [[8.0, 7.0, 6.0, 5.0], [80.0, 70.0, 60.0, 50.0]],
        index=["Net Income", "Total Revenue"],
        columns=columns,
    )
    balance = pd.DataFrame(
        [[2.0, 2.0, 2.0, 2.0]],
        index=["Ordinary Shares Number"],
        columns=columns,
    )
    raw = statements_from_frames("SAP.DE", {"currency": "EUR"}, income, balance, None, {"currency": "EUR"})
    assert raw.diluted_eps == [4.0, 3.5, 3.0, 2.5]


def test_fx_cache_and_pence_label(tmp_path):
    calls = {"n": 0}

    def getter(code: str) -> float:
        calls["n"] += 1
        assert code == "GBP"
        return 1.2

    fx = FxRates(tmp_path, getter=getter)
    day = date(2026, 12, 6)
    assert fx.eur_per_unit("GBP", day=day) == 1.2
    assert fx.eur_per_unit("GBp", day=day) == 1.2
    assert fx.eur_per_unit("EUR", day=day) == 1.0
    assert calls["n"] == 1


def test_yahoo_cache_and_rejected_history(tmp_path):
    calls = {"n": 0}

    def download(ticker: str) -> RawFinancials:
        calls["n"] += 1
        return RawFinancials(ticker=ticker, currency="EUR", market_cap=5, industry="Chemicals")

    provider = YahooProvider(
        cache=JsonCache(tmp_path),
        downloader=download,
        today=lambda: date(2026, 12, 6),
    )
    with pytest.raises(AsOfNotSupported):
        provider.snapshot("BAS.DE", as_of=date(2020, 1, 1))
    assert calls["n"] == 0
    assert provider.snapshot("BAS.DE").industry == "Chemicals"
    assert provider.snapshot("BAS.DE").market_cap == 5
    assert calls["n"] == 1


def test_pipeline_rejects_a_past_date_before_fetching(tmp_path):
    class Boom:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            raise AssertionError("should not fetch")

    class Fx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    with pytest.raises(AsOfNotSupported):
        run_classification(["SAP.DE"], Boom(), Fx(), tmp_path, as_of=date(2019, 1, 1))


def test_api_classifies_with_a_fake_provider(tmp_path):
    template = RawFinancials(
        ticker="OR.PA",
        name="L'Oreal",
        industry="Household & Personal Products",
        currency="EUR",
        market_cap=20_000_000_000,
        dividend_yield=0.03,
        trailing_pe=10,
        price_to_book=4,
        diluted_eps=_growing(0.12),
        total_revenue=[value * 100 for value in _growing(0.10)],
        operating_income=[12, 11, 10, 9],
        net_income=[8, 7, 6, 5],
        cash=10,
        total_debt=4,
        equity=80,
    )

    class FakeProvider:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            if ticker == "BROKEN.PA":
                raise LookupError("no statements")
            return RawFinancials(**{**template.to_dict(), "ticker": ticker})

    class FakeFx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    def narrator(row):
        if row.error:
            return Story(status="skipped", note="No classification to explain.")
        return Story(
            status="written",
            model="claude-sonnet-5-5",
            headline="This should be a fast grower.",
            story="The classifier already decided.",
        )

    def reader(row):
        return FilingText(text="The company sells cosmetics.", period_end="2024-12-31", entity="L'Oreal")

    client = TestClient(
        create_app(
            provider=FakeProvider(),
            fx=FakeFx(),
            output_dir=tmp_path,
            narrator=narrator,
            reader=reader,
            examiner=lambda prompt: {"observations": []},
            news=lambda ticker: [],
        )
    )
    health = client.get("/health")
    assert health.status_code == 200
    empty = client.post("/classify", json={"tickers": []})
    assert empty.status_code == 400

    response = client.post("/classify", json={"tickers": ["or.pa", "BROKEN.PA"]})
    assert response.status_code == 200
    rows = {row["ticker"]: row for row in response.json()["rows"]}
    assert rows["OR.PA"]["category"] == "stalwart"
    assert rows["OR.PA"]["scores"]["quality"]["score"] is None
    assert rows["OR.PA"]["scores"]["valuation"]["score"] is not None
    assert rows["OR.PA"]["research"]["status"] == "read"
    assert rows["OR.PA"]["research"]["source"] == "esef annual report"
    assert rows["OR.PA"]["category"] == "stalwart"
    assert rows["BROKEN.PA"]["scores"] is None
    assert rows["OR.PA"]["story"]["headline"] == "This should be a fast grower."
    assert rows["OR.PA"]["story"]["status"] == "written"
    assert rows["OR.PA"]["pegy_band"] == "okay"
    assert rows["OR.PA"]["pegy"] == pytest.approx(10 / 15)
    assert rows["BROKEN.PA"]["error"] == "no statements"
    assert rows["BROKEN.PA"]["category"] is None
    assert (tmp_path / "classifications.csv").exists()
    saved = (tmp_path / "classifications.csv").read_text(encoding="utf-8")
    assert "OR.PA" in saved
    body = response.json()
    todos = {todo["id"]: todo for todo in body["todos"]}
    assert todos["classify"]["status"] == "completed"
    assert todos["score"]["status"] == "completed"
    assert todos["research"]["status"] == "completed"
    assert todos["research"]["detail"] == "1 read, 0 missing, 0 not applicable"
    assert todos["story"]["status"] == "completed"
    assert todos["review"]["status"] == "completed"
    assert todos["review"]["detail"] == "1 flagged"
    assert rows["OR.PA"]["review"]["status"] == "flagged"
    assert rows["OR.PA"]["retries"] == 1
    assert rows["OR.PA"]["category"] == "stalwart"
    assert todos["report"]["status"] == "completed"
    assert len(rows["OR.PA"]["report"]["sections"]) == 11
    assert todos["save"]["status"] == "completed"
    assert todos["screen"]["status"] == "completed"
    assert todos["screen"]["detail"] == "1 ranked"
    assert todos["backtest"]["status"] == "completed"
    assert "point-in-time" in todos["backtest"]["detail"]
    assert (tmp_path / "logs" / "quantive.log").read_text(encoding="utf-8").find(body["id"]) >= 0
    stored = client.get(f"/runs/{body['id']}")
    assert stored.status_code == 200
    assert {row["ticker"] for row in stored.json()["rows"]} == {"OR.PA", "BROKEN.PA"}
    catalog = client.get("/tools")
    assert catalog.status_code == 200
    names = {tool["name"] for tool in catalog.json()}
    assert {"parse_tickers", "classify_listing", "classify_run", "explain_listing"} <= names


def test_research_scores_only_an_unsettled_name(tmp_path):
    stalwart = RawFinancials(
        ticker="OR.PA",
        name="L'Oreal",
        industry="Household & Personal Products",
        currency="EUR",
        market_cap=20_000_000_000,
        dividend_yield=0.03,
        trailing_pe=10,
        price_to_book=4,
        diluted_eps=_growing(0.12),
        total_revenue=[value * 100 for value in _growing(0.10)],
        operating_income=[12, 11, 10, 9],
        net_income=[8, 7, 6, 5],
        cash=10,
        total_debt=4,
        equity=80,
    )
    paint = RawFinancials(
        ticker="PAINT.PA",
        name="Paint SA",
        industry="Specialty Chemicals",
        currency="EUR",
        market_cap=1_000_000_000,
        diluted_eps=[1.0, 0.8],
        total_revenue=[10, 9],
        operating_income=[1, 1],
    )

    class FakeProvider:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            return paint if ticker == "PAINT.PA" else RawFinancials(**{**stalwart.to_dict(), "ticker": ticker})

    class FakeFx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    seen: list[str] = []

    def reader(row):
        seen.append(row.ticker)
        return FilingText(text="The company sells only paint.", period_end="2023-12-31", entity="Paint SA")

    def examiner(prompt):
        assert "sells only paint" in prompt
        return {"observations": [{"kind": "single_business", "quote": "sells only paint"}]}

    def narrator(row):
        return Story(status="skipped", note="No classification to explain.")

    run = run_classification(
        ["OR.PA", "PAINT.PA"],
        FakeProvider(),
        FakeFx(),
        tmp_path,
        narrator=narrator,
        reader=reader,
        examiner=examiner,
        news=lambda ticker: [],
    )
    rows = {row.ticker: row for row in run.rows}
    assert seen == ["OR.PA"]
    assert rows["OR.PA"].category == "stalwart"
    assert rows["OR.PA"].research.status == "read"
    assert rows["OR.PA"].scores.quality.score == 6
    assert rows["PAINT.PA"].state.value == "blocked"
    assert rows["PAINT.PA"].category is None
    assert rows["PAINT.PA"].scores is None
    assert rows["OR.PA"].research.quotes[0].source == "esef annual report"
    todos = {todo.id: todo for todo in run.todos}
    assert todos["research"].status.value == "completed"
    assert todos["research"].detail == "1 read, 0 missing, 0 not applicable"
    assert todos["review"].status.value == "completed"
    assert todos["save"].status.value == "completed"
    assert todos["screen"].status.value == "completed"
    assert todos["backtest"].status.value == "completed"


def test_the_manager_stops_after_a_failed_task(tmp_path):
    run = Run(tmp_path, ["SAP.DE"])
    called: list[str] = []

    def worker(task_id: str, fail: bool):
        def run_task() -> str:
            called.append(task_id)
            if fail:
                raise RuntimeError("disk")
            return "ok"

        return run_task

    manage(run, {task.id: worker(task.id, task.id == "load") for task in TASKS})
    assert called == ["resolve", "load"]
    todos = {todo.id: todo for todo in run.record.todos}
    assert todos["resolve"].status == StepStatus.completed
    assert todos["load"].status == StepStatus.failed
    assert todos["load"].detail == "disk"
    assert todos["classify"].status == StepStatus.pending
    assert todos["review"].status == StepStatus.pending


def test_the_manager_does_not_call_a_waiting_task(tmp_path):
    run = Run(tmp_path, ["SAP.DE"])
    called: list[str] = []

    def worker(task_id: str):
        def run_task() -> str:
            called.append(task_id)
            return "ok"

        return run_task

    manage(run, {task.id: worker(task.id) for task in TASKS})
    assert [todo.id for todo in run.record.todos if todo.status == StepStatus.completed] == [
        task.id for task in TASKS
    ]
    assert called == [task.id for task in TASKS]
