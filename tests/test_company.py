from dataclasses import fields
from datetime import date

from fastapi.testclient import TestClient

from quantive.api import create_app
from quantive.data.statements import RawFinancials
from quantive.dossier import read_record, write_record
from quantive.features import FeatureSnapshot
from quantive.filings import FilingText
from quantive.models import ClassificationRow, Story
from quantive.score import EMPHASIS, emphasis_for


def _growing(rate: float = 0.12) -> list[float]:
    start = 1.0
    values = [start]
    for _ in range(3):
        values.append(values[-1] * (1 + rate))
    values.reverse()
    return values


def test_emphasis_uses_only_stored_inputs():
    allowed = {item.name for item in fields(FeatureSnapshot)} - {"ticker"}
    fast = emphasis_for("fast_grower")
    asset = emphasis_for("asset_play")
    assert fast
    assert asset
    assert set(fast) != set(asset)
    assert emphasis_for(None) == ()
    assert emphasis_for("unclassified") == ()
    for keys in EMPHASIS.values():
        assert set(keys) <= allowed
        assert "peg" not in keys
        assert "pegy" not in keys


def test_a_later_save_keeps_the_run_snapshot(tmp_path):
    row = ClassificationRow(ticker="OR.PA", category="stalwart", category_label="Stalwart")
    write_record(
        tmp_path,
        row,
        last_run={"id": "abc", "created_at": "2026-12-06T00:00:00+00:00", "todos": []},
    )
    write_record(tmp_path, row)
    assert read_record(tmp_path, "OR.PA")["last_run"]["id"] == "abc"


def test_company_page_reads_the_folder_and_a_miss_stays_404(tmp_path):
    series = _growing(0.12)
    template = RawFinancials(
        ticker="OR.PA",
        name="L'Oreal",
        industry="Household & Personal Products",
        currency="EUR",
        market_cap=20_000_000_000,
        dividend_yield=0.03,
        trailing_pe=10,
        price_to_book=4,
        diluted_eps=series,
        total_revenue=[value * 100 for value in series],
        operating_income=[12, 11, 10, 9],
        net_income=[8, 7, 6, 5],
        cash=10,
        total_debt=4,
        equity=80,
    )

    class FakeProvider:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            return RawFinancials(**{**template.to_dict(), "ticker": ticker})

    class FakeFx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    def narrator(row):
        return Story(status="written", model="test", headline="Paint", story="The classifier already decided.")

    client = TestClient(
        create_app(
            provider=FakeProvider(),
            fx=FakeFx(),
            output_dir=tmp_path,
            narrator=narrator,
            reader=lambda row: FilingText(text="The company sells cosmetics.", period_end="2024-12-31", entity="L'Oreal"),
            examiner=lambda prompt: {"observations": []},
            news=lambda ticker: [],
        )
    )
    saved = client.post("/classify", json={"tickers": ["or.pa"]})
    assert saved.status_code == 200
    run_id = saved.json()["id"]

    page = client.get("/companies/or.pa")
    assert page.status_code == 200
    body = page.json()
    assert body["ticker"] == "OR.PA"
    assert body["category"] == "stalwart"
    assert body["scores"]["quality"]["formula"]
    assert body["scores"]["financials"]["formula"]
    assert body["scores"]["valuation"]["formula"]
    assert isinstance(body["statements"]["diluted_eps"], list)
    assert body["statements"]["pulled_on"]
    assert "roic" in body["emphasis"]
    assert "price_to_book" not in body["emphasis"]
    assert body["last_run"]["id"] == run_id
    assert body["last_run"]["todos"][-1]["id"] == "backtest"
    assert body["last_run"]["todos"][-1]["status"] == "completed"
    assert {item["status"] for item in body["thesis"]} <= {"flagged", "not flagged", "not on the record"}

    cache = tmp_path / "cache" / "GONE.PA"
    cache.mkdir(parents=True)
    (cache / "2026-12-06.json").write_text("{}", encoding="utf-8")
    missing = client.get("/companies/GONE.PA")
    assert missing.status_code == 404
    assert not (tmp_path / "companies" / "GONE.PA").exists()
    assert client.get("/companies/..").status_code == 404
