import json

import pytest

from quantive.assemble import build_features
from quantive.classify import classify
from quantive.data.statements import RawFinancials
from quantive.features import FeatureSnapshot
from quantive.filings import EsefReader, FilingMissing, FilingText, html_to_text
from quantive.models import ClassificationRow
from quantive.research import PACK_LIMIT, attach_filing, pack_filing
from quantive.score import FILING_REJECTED, quality_from_observations, score_row


def _row(category: str, confidence: str = "high", flags: list[str] | None = None, **inputs) -> ClassificationRow:
    peg = inputs.pop("peg", None)
    pegy = inputs.pop("pegy", None)
    return ClassificationRow(
        ticker="TEST.PA",
        category=category,
        category_label=category,
        confidence=confidence,
        flags=flags or [],
        peg=peg,
        pegy=pegy,
        inputs=inputs,
    )


def test_quality_stays_blank_and_the_category_is_untouched():
    classified = classify(
        FeatureSnapshot(
            ticker="TEST.PA",
            annual_years=4,
            eps_cagr_3y=0.11,
            revenue_cagr_3y=0.09,
            eps_latest=2,
            operating_income_latest=10,
            revenue_latest=100,
            market_cap_eur=20_000_000_000,
            dividend_yield=0.02,
            trailing_pe=15,
            price_to_book=3,
        )
    )
    label = classified.category.value
    row = ClassificationRow.model_validate(classified.as_dict())
    scores = score_row(row)
    assert row.category == label == "stalwart"
    assert scores.quality.score is None
    assert scores.quality.evidence == ["No filing is attached."]


def test_slow_grower_prefers_a_modest_pe_and_a_dividend():
    cheap = score_row(_row("slow_grower", trailing_pe=12, dividend_yield=0.04))
    dear = score_row(_row("slow_grower", trailing_pe=28, dividend_yield=0.01))
    assert cheap.valuation.score == 9
    assert dear.valuation.score == 1


def test_fast_grower_uses_pegy_only():
    attractive = score_row(_row("fast_grower", peg=0.5, pegy=0.4))
    poor = score_row(_row("fast_grower", peg=2, pegy=1.4))
    assert attractive.valuation.score == 8
    assert poor.valuation.score == 2
    assert "PEG is 0.50" in attractive.valuation.evidence[1]


def test_hot_cyclical_year_is_not_treated_as_cheap():
    hot = score_row(
        _row("cyclical", trailing_pe=8, eps_history=[8, 2, 2, 2])
    )
    steady = score_row(
        _row("cyclical", trailing_pe=10, eps_history=[2, 2, 2, 2])
    )
    assert hot.valuation.score == 3
    assert "not used" in hot.valuation.evidence[1]
    assert steady.valuation.score == 6


def test_turnaround_leaves_pe_blank():
    base = dict(
        operating_income_history=[-1, -5],
        net_cash_to_market_cap=0.1,
        debt_to_equity=0.4,
    )
    low_pe = score_row(_row("turnaround", trailing_pe=4, **base))
    high_pe = score_row(_row("turnaround", trailing_pe=80, **base))
    assert low_pe.valuation.score == high_pe.valuation.score == 7
    assert "left blank" in " ".join(low_pe.valuation.evidence)


def test_asset_play_uses_book_and_states_the_hidden_asset_gap():
    cheap = score_row(_row("asset_play", price_to_book=0.5, net_cash_to_market_cap=0.1))
    dear = score_row(_row("asset_play", price_to_book=3, net_cash_to_market_cap=0.1))
    assert cheap.valuation.score == 8
    assert dear.valuation.score == 2
    assert "Hidden assets" in cheap.valuation.evidence[1]


def test_unclassified_has_no_valuation_formula():
    scores = score_row(_row("unclassified", operating_margin=0.2, debt_to_equity=0.4, net_cash_to_market_cap=0.3))
    assert scores.valuation.score is None
    assert scores.financials.score == 10


def test_a_bank_is_scored_on_the_industrial_ratios_and_names_the_gap():
    scores = score_row(
        _row(
            "stalwart",
            flags=["financial"],
            operating_margin=0.2,
            debt_to_equity=0.2,
            net_cash_to_market_cap=0.3,
            peg=0.8,
            trailing_pe=10,
        )
    )
    assert scores.financials.score == 10
    assert scores.valuation.score is not None
    assert any("Capital and bad-loan" in line for line in scores.financials.evidence)


def test_a_base_case_below_the_price_cuts_an_attractive_pegy():
    cheap = score_row(_row("fast_grower", peg=0.5, pegy=0.4))
    dear_row = _row(
        "fast_grower",
        peg=0.5,
        pegy=0.4,
        price=40,
        eps_latest=2,
        eps_cagr_3y=0.2,
        dividend_yield=0.02,
    )
    dear = score_row(dear_row)
    assert cheap.valuation.score == 8
    assert dear.valuation.score == 6
    assert any("Discount to base" in line for line in dear.valuation.evidence)
    assert dear_row.inputs["discount_to_base"] < 0


def test_a_quote_that_is_not_in_the_filing_is_dropped():
    text = "The company sells only paint."
    part = quality_from_observations(
        [
            {"kind": "customer_concentration", "quote": "one customer is half of sales"},
            {"kind": "single_business", "quote": "sells only paint"},
            {"kind": "fast_grower", "quote": "sells only paint"},
        ],
        text,
    )
    assert part.score == 6
    assert part.evidence == ["sells only paint"]
    assert part.source == "esef filing"
    blank = quality_from_observations(
        [{"kind": "single_business", "quote": "sells semiconductors"}],
        text,
    )
    assert blank.score is None
    assert blank.evidence == [FILING_REJECTED]


def test_a_going_concern_quote_sets_quality_to_two():
    text = "There is substantial doubt about going concern. The company sells only paint."
    part = quality_from_observations(
        [
            {"kind": "going_concern", "quote": "substantial doubt about going concern"},
            {"kind": "single_business", "quote": "sells only paint"},
        ],
        text,
    )
    assert part.score == 2
    assert "substantial doubt about going concern" in part.evidence


def test_a_settled_row_is_read_and_the_category_stays():
    row = _ready("stalwart", "high", ticker="OR.PA", name="L'Oreal")
    category = row.category
    text = "The company sells only paint."

    def reader(item):
        return FilingText(text=text, period_end="2024-12-31", entity="L'Oreal")

    def examiner(prompt):
        assert "sells only paint" in prompt
        return {"observations": [{"kind": "single_business", "quote": "sells only paint"}]}

    attach_filing(row, reader, examiner=examiner)
    assert row.category == category
    assert row.research.status == "read"
    assert row.research.source == "esef annual report"
    assert row.research.period_end == "2024-12-31"
    assert row.research.quotes[0].quote == "sells only paint"
    assert row.research.half_year_note == "No half-year report was requested."
    assert row.research.presentation_note == "No investor presentation source is configured."
    assert row.scores.quality.score == 6
    assert row.business.sells == "sells only paint"
    assert row.growth.guidance == "No management target was accepted from the filing."


def test_the_filing_prompt_sends_the_matching_sections():
    text = (
        "# Business\n"
        "The company sells only paint.\n\n"
        "# Share options\n"
        "The board granted options to employees under a long incentive plan.\n"
    )
    row = _ready("stalwart", "high", ticker="OR.PA", name="L'Oreal")

    def examiner(prompt):
        assert "<document>" in prompt
        assert "sells only paint" in prompt
        assert "granted options" not in prompt
        return {
            "observations": [
                {"kind": "single_business", "quote": "sells only paint"},
                {"kind": "one_off", "quote": "The board granted options to employees"},
                {"kind": "single_business", "quote": "sells semiconductors"},
            ]
        }

    attach_filing(row, lambda item: FilingText(text=text, period_end="2024-12-31", entity="L'Oreal"), examiner=examiner)
    quotes = [item.quote for item in row.research.quotes]
    assert "sells only paint" in quotes
    assert "The board granted options to employees" in quotes
    assert "sells semiconductors" not in quotes


def test_html_to_text_keeps_a_heading_on_its_own_line():
    raw = "<h1>Business</h1><p>The company sells only paint.</p><h2>Share <span>options</span></h2><p>Granted.</p>"
    text = html_to_text(raw)
    assert text == "# Business\nThe company sells only paint.\n# Share options\nGranted."


def test_a_long_filing_without_headings_keeps_the_matching_passage():
    filler = "Table row " * 3000
    text = filler + " There is substantial doubt about going concern. " + ("x" * 2000) + "ENDMARKER"
    packed = pack_filing(text, ["going_concern"])
    assert "going concern" in packed
    assert "ENDMARKER" not in packed
    assert len(packed) <= PACK_LIMIT


def test_an_unclassified_filing_sets_quality_and_keeps_the_category():
    row = _ready("unclassified", "low", ticker="PAINT.PA", name="Paint SA")
    text = "The company sells only paint."

    def reader(item):
        return FilingText(text=text, period_end="2023-12-31", entity="Paint SA")

    def examiner(prompt):
        assert "sells only paint" in prompt
        return {
            "category": "fast_grower",
            "observations": [{"kind": "single_business", "quote": "sells only paint"}],
        }

    attach_filing(row, reader, examiner=examiner)
    assert row.category == "unclassified"
    assert row.scores.quality.score == 6
    assert row.scores.quality.evidence == ["sells only paint"]
    assert row.research.status == "read"
    assert "2023-12-31" in row.research.note


def test_swiss_listings_and_banks_do_not_call_the_reader():
    called: list[str] = []

    def reader(item):
        called.append(item.ticker)
        raise AssertionError(item.ticker)

    swiss = _ready("unclassified", "low", ticker="NESN.SW", name="Nestle")
    attach_filing(swiss, reader)
    assert called == []
    assert swiss.research.status == "missing"
    assert swiss.research.note == "Swiss listings are outside this index."
    assert swiss.scores.quality.score is None


def test_a_found_filing_stays_blank_without_a_key(monkeypatch):
    monkeypatch.setattr("quantive.research.read_api_key", lambda: None)
    row = _ready("unclassified", "low", ticker="PAINT.PA", name="Paint SA")

    def reader(item):
        return FilingText(text="The company sells only paint.", period_end="2023-12-31", entity="Paint SA")

    attach_filing(row, reader)
    assert row.category == "unclassified"
    assert row.research.status == "read"
    assert row.research.note == "ANTHROPIC_API_KEY is not set."
    assert row.scores.quality.score is None


def test_esef_reader_keeps_one_entity_and_caches_the_report(tmp_path):
    report = "https://filings.xbrl.org/paint/report.xhtml"
    downloaded: list[str] = []

    def get(url, params=None):
        if url.endswith("/api/filings"):
            filt = json.loads(params["filter"])
            assert {"name": "country", "op": "eq", "val": "FR"} in filt
            assert {"name": "entity.name", "op": "contains", "val": "Paint"} in filt
            return _Response(
                {
                    "data": [
                        _filing("9", "4172-12-31", "/paint/future.xhtml"),
                        _filing("1", "2023-12-31", "/paint/report.xhtml"),
                        _filing("2", "2022-12-31", "/other/report.xhtml"),
                    ],
                    "included": [
                        {"type": "entity", "id": "1", "attributes": {"name": "PAINT SA"}},
                        {"type": "entity", "id": "2", "attributes": {"name": "OTHER SA"}},
                        {"type": "entity", "id": "9", "attributes": {"name": "PAINT SA"}},
                    ],
                }
            )
        downloaded.append(url)
        return _Response(text="<html><body><p>The company sells only paint.</p></body></html>")

    row = _ready("unclassified", "low", ticker="PAINT.PA", name="Paint SA")
    reader = EsefReader(cache_dir=tmp_path, get=get)
    found = reader(row)
    again = reader(row)
    assert found == again
    assert found.period_end == "2023-12-31"
    assert found.entity == "PAINT SA"
    assert found.text == "The company sells only paint."
    assert downloaded == [report]


def test_esef_reader_refuses_two_entities():
    def get(url, params=None):
        return _Response(
            {
                "data": [
                    _filing("1", "2023-12-31", "/one.xhtml"),
                    _filing("2", "2023-12-31", "/two.xhtml"),
                ],
                "included": [
                    {"type": "entity", "id": "1", "attributes": {"name": "PAINT SA"}},
                    {"type": "entity", "id": "2", "attributes": {"name": "PAINT HOLDING"}},
                ],
            }
        )

    row = _ready("unclassified", "low", ticker="PAINT.PA", name="Paint SA")
    with pytest.raises(FilingMissing, match="More than one filing entity matched Paint"):
        EsefReader(get=get)(row)


def _ready(category: str, confidence: str, ticker: str, name: str, flags: list[str] | None = None) -> ClassificationRow:
    row = _row(category, confidence, flags)
    row.ticker = ticker
    row.name = name
    row.scores = score_row(row)
    return row


class _Response:
    def __init__(self, payload: dict | None = None, text: str = ""):
        self._payload = payload or {}
        self.text = text
        self.status_code = 200

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None


def _filing(entity_id: str, period_end: str, report_url: str) -> dict:
    return {
        "relationships": {"entity": {"data": {"id": entity_id}}},
        "attributes": {"period_end": period_end, "report_url": report_url},
    }


def test_annual_earnings_are_kept_for_the_cyclical_score():
    raw = RawFinancials(
        ticker="BMW.DE",
        diluted_eps=[8, 2, 2, 2],
        total_revenue=[10, 9, 8, 7],
        operating_income=[1, -1, 2, 1],
    )
    features = build_features(raw, 1)
    assert features.eps_history == [8, 2, 2, 2]
    assert features.operating_income_history[1] == -1
