from datetime import date

from quantive.data.statements import RawFinancials
from quantive.dossier import NEWS_FAILED, headlines_from_payload, read_news, read_record, read_statements, write_statements
from quantive.models import ClassificationRow, Story
from quantive.pipeline import run_classification


def _growing(rate: float = 0.12) -> list[float]:
    start = 1.0
    values = [start]
    for _ in range(3):
        values.append(values[-1] * (1 + rate))
    values.reverse()
    return values


def _raw() -> RawFinancials:
    return RawFinancials(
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


class _Provider:
    def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
        raw = _raw()
        raw.ticker = ticker
        return raw


class _Fx:
    def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
        return 1


def _story(row) -> Story:
    return Story(status="skipped", note="No classification to explain.")


def test_the_earnings_series_is_saved_and_the_category_stays(tmp_path):
    raw = _raw()
    row = ClassificationRow(ticker="OR.PA", category="stalwart", category_label="Stalwart")
    write_statements(tmp_path, raw, date(2026, 12, 6))
    saved = read_statements(tmp_path, "OR.PA")
    assert saved["diluted_eps"] == raw.diluted_eps
    assert saved["total_revenue"] == raw.total_revenue
    assert saved["currency"] == "EUR"
    assert saved["pulled_on"] == "2026-12-06"
    assert row.category == "stalwart"


def test_headlines_are_saved_and_a_settled_name_is_not_filed(tmp_path):
    filed: list[str] = []

    def reader(row):
        filed.append(row.ticker)
        from quantive.filings import FilingText

        return FilingText(text="The company sells only paint.", period_end="2024-12-31", entity="L'Oreal")

    def news(ticker: str):
        return [
            {
                "title": "Paint demand holds",
                "publisher": "Reuters",
                "link": "https://example.test/paint",
                "providerPublishTime": 1_760_000_000,
            }
        ]

    run = run_classification(
        ["OR.PA"],
        _Provider(),
        _Fx(),
        tmp_path,
        narrator=_story,
        reader=reader,
        examiner=lambda prompt: {"observations": []},
        news=news,
    )
    row = run.rows[0]
    assert filed == ["OR.PA"]
    assert row.category == "stalwart"
    assert row.research is not None
    assert row.research.status == "read"
    assert row.research.source == "esef annual report"
    assert row.research.headlines == ["Paint demand holds"]
    saved = read_news(tmp_path, "OR.PA")
    assert saved["headlines"][0]["title"] == "Paint demand holds"
    assert saved["headlines"][0]["publisher"] == "Reuters"
    assert saved["headlines"][0]["link"] == "https://example.test/paint"
    assert read_statements(tmp_path, "OR.PA")["diluted_eps"] == _raw().diluted_eps
    assert row.scores is not None
    assert row.scores.financials.score is not None
    record = read_record(tmp_path, "OR.PA")
    assert record["category"] == "stalwart"
    assert record["scores"]["financials"]["evidence"] == row.scores.financials.evidence
    assert record["research"]["headlines"] == ["Paint demand holds"]
    assert record["statements"] == "companies/OR.PA/statements.json"
    assert record["news"] == "companies/OR.PA/news.json"
    assert record["formula_version"] == "2026.12"
    assert record["evidence"] == "companies/OR.PA/evidence.json"
    assert record["issuer"]["exchange"] == "Euronext Paris"
    assert record["issuer"]["isin"] is None


def test_a_news_failure_leaves_the_category_and_the_scores(tmp_path):
    def news(ticker: str):
        raise RuntimeError("down")

    def reader(row):
        raise AssertionError(row.ticker)

    run = run_classification(
        ["OR.PA"],
        _Provider(),
        _Fx(),
        tmp_path,
        narrator=_story,
        reader=reader,
        news=news,
    )
    row = run.rows[0]
    assert row.category == "stalwart"
    assert row.scores is not None
    assert row.scores.financials.score is not None
    assert row.research is not None
    assert row.research.news_note == NEWS_FAILED
    assert row.research.headlines == []
    assert read_statements(tmp_path, "OR.PA")["net_income"] == [8, 7, 6, 5]
    record = read_record(tmp_path, "OR.PA")
    assert record["category"] == row.category
    assert record["scores"]["financials"]["score"] == row.scores.financials.score
    assert record["statements"] == "companies/OR.PA/statements.json"
    assert record["news"] is None


def test_both_yahoo_news_shapes_become_headlines():
    current = headlines_from_payload(
        [
            {
                "content": {
                    "title": "A current headline",
                    "pubDate": "2026-12-01T00:00:00Z",
                    "canonicalUrl": {"url": "https://example.test/current"},
                    "provider": {"displayName": "Desk"},
                }
            }
        ]
    )
    older = headlines_from_payload(
        [{"title": "An older headline", "publisher": "Wire", "link": "https://example.test/old"}]
    )
    assert current[0].title == "A current headline"
    assert current[0].publisher == "Desk"
    assert current[0].link == "https://example.test/current"
    assert older[0].title == "An older headline"
    assert older[0].publisher == "Wire"
