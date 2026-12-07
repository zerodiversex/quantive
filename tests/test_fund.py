"""Acceptance cases for the research graph and the fund book."""

from datetime import date

import pytest

from quantive.book import build_book
from quantive.committee import KILL_MENU, decide_row
from quantive.data.statements import RawFinancials
from quantive.events import apply_event
from quantive.filings import FilingText
from quantive.mandate import allowed_actions
from quantive.models import (
    ClassificationRow,
    CommitteeOutput,
    EvidenceQuote,
    FilingResearch,
    FundDecision,
    RecordState,
    Story,
)
from quantive.pipeline import run_classification
from quantive.review import review_row
from quantive.score import score_row


def _growing(rate: float = 0.12) -> list[float]:
    start = 1.0
    values = [start]
    for _ in range(3):
        values.append(values[-1] * (1 + rate))
    values.reverse()
    return values


def _provider(names: dict[str, RawFinancials]):
    class Fake:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            return names[ticker]

    class Fx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    return Fake(), Fx()


def _industrial(ticker: str, industry: str = "Household & Personal Products") -> RawFinancials:
    return RawFinancials(
        ticker=ticker,
        name=ticker,
        industry=industry,
        sector="Consumer Defensive",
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


def test_a_valid_company_is_published_with_evidence(tmp_path):
    provider, fx = _provider({"OR.PA": _industrial("OR.PA")})

    def reader(row):
        return FilingText(text="The company sells only cosmetics.", period_end="2024-12-31", entity="OR")

    def examiner(prompt):
        return {"observations": [{"kind": "single_business", "quote": "sells only cosmetics"}]}

    run = run_classification(
        ["OR.PA"],
        provider,
        fx,
        tmp_path,
        narrator=lambda row: Story(status="skipped", note="No classification to explain."),
        reader=reader,
        examiner=examiner,
        news=lambda ticker: [],
    )
    row = run.rows[0]
    assert row.category == "stalwart"
    assert row.scores is not None and row.scores.valuation.score is not None
    assert row.claims and row.claims[0].claim_id == "claim_001"
    assert row.claims[0].verified is True
    assert row.state == RecordState.decided
    assert row.fund is not None and row.fund.action in row.fund.allowed
    assert row.report is not None and row.report.sections
    assert "not the action" in row.fund.thesis


def test_invalid_statements_block_classification_and_valuation(tmp_path):
    short = RawFinancials(
        ticker="PAINT.PA",
        name="Paint",
        industry="Specialty Chemicals",
        currency="EUR",
        diluted_eps=[1.0, 0.8],
        total_revenue=[10, 9],
    )
    provider, fx = _provider({"PAINT.PA": short})
    run = run_classification(
        ["PAINT.PA"],
        provider,
        fx,
        tmp_path,
        narrator=lambda row: Story(status="skipped", note="No classification to explain."),
        reader=lambda row: (_ for _ in ()).throw(AssertionError("no filing")),
        news=lambda ticker: [],
    )
    row = run.rows[0]
    assert row.state == RecordState.blocked
    assert row.category is None
    assert row.scores is None
    assert row.fund is not None and row.fund.action == "pass"
    assert "initiate" not in row.fund.allowed


def test_a_material_review_retries_once():
    row = ClassificationRow(
        ticker="OR.PA",
        category="stalwart",
        category_label="Stalwart",
        confidence="high",
        research_confidence="high",
        state=RecordState.valued,
        inputs={"eps_cagr_3y": 0.12},
        story=Story(status="written", headline="This is a fast grower.", story="Growth."),
        scores=score_row(ClassificationRow(ticker="OR.PA", category="stalwart", inputs={"eps_cagr_3y": 0.12})),
    )
    calls = {"n": 0}

    def rerun() -> None:
        calls["n"] += 1

    review_row(row)
    assert row.material is True
    assert row.confidence == "high"
    if row.material and row.retries == 0:
        row.retries = 1
        rerun()
        review_row(row)
    assert calls["n"] == 1
    assert row.retries == 1
    assert row.category == "stalwart"
    review_row(row)
    assert calls["n"] == 1


def test_a_bank_is_blocked_and_not_initiated(tmp_path):
    bank = _industrial("BNP.PA", industry="Banks - Regional")
    provider, fx = _provider({"BNP.PA": bank})
    run = run_classification(
        ["BNP.PA"],
        provider,
        fx,
        tmp_path,
        narrator=lambda row: Story(status="skipped", note="No classification to explain."),
        reader=lambda row: (_ for _ in ()).throw(AssertionError("no filing")),
        news=lambda ticker: [],
    )
    row = run.rows[0]
    assert row.state == RecordState.blocked
    assert row.category is None
    assert row.scores is None
    assert row.fund.action == "pass"


def test_the_book_weights_only_initiations_and_holds_the_caps():
    rows = []
    for index in range(6):
        row = ClassificationRow(
            ticker=f"S{index}.PA",
            category="stalwart",
            category_label="Stalwart",
            sector="Technology",
            country="FR",
            inputs={"average_daily_value": 1_000_000},
            fund=FundDecision(action="initiate", allowed=["pass", "watch", "initiate"]),
        )
        rows.append(row)
    rows.append(
        ClassificationRow(
            ticker="HOT.PA",
            category="fast_grower",
            flags=["hot_growth"],
            sector="Technology",
            country="FR",
            inputs={"average_daily_value": 1_000_000},
            fund=FundDecision(action="initiate", allowed=["pass", "watch", "initiate"]),
        )
    )
    rows.append(
        ClassificationRow(
            ticker="TURN.PA",
            category="turnaround",
            sector="Industrials",
            country="DE",
            inputs={"average_daily_value": 1_000_000},
            fund=FundDecision(action="initiate", allowed=["pass", "watch", "initiate"]),
        )
    )
    rows.append(
        ClassificationRow(
            ticker="BLOCK.PA",
            category=None,
            state=RecordState.blocked,
            fund=FundDecision(action="pass", allowed=["pass"]),
        )
    )
    rows.append(
        ClassificationRow(
            ticker="SLOW.DE",
            category="slow_grower",
            sector="Utilities",
            country="DE",
            inputs={"average_daily_value": 1_000_000},
            fund=FundDecision(action="initiate", allowed=["pass", "watch", "initiate"]),
        )
    )
    rows.append(
        ClassificationRow(
            ticker="WATCH.PA",
            category="fast_grower",
            pegy_band="poor",
            fund=FundDecision(action="watch", allowed=["pass", "watch"]),
        )
    )
    book = build_book(rows)
    weights = {line.ticker: line.weight for line in book.lines}
    assert weights["BLOCK.PA"] == 0
    assert weights["WATCH.PA"] == 0
    assert weights["TURN.PA"] == 0.015
    assert weights["HOT.PA"] == 0.02
    assert all(weights[f"S{index}.PA"] <= 0.04 for index in range(6))
    assert sum(weights[f"S{index}.PA"] for index in range(6)) + weights["HOT.PA"] <= 0.20 + 1e-9
    assert sum(line.weight for line in book.lines) + book.cash == pytest.approx(1)
    assert book.cash >= 0
    assert book.status == "ok"


def test_a_kill_criterion_marks_the_decision_stale_and_keeps_the_weight():
    row = ClassificationRow(
        ticker="OR.PA",
        name="L'Oreal",
        category="stalwart",
        category_label="Stalwart",
        confidence="high",
        weight=0.02,
        state=RecordState.decided,
        inputs={"eps_cagr_3y": 0.12, "shares": 10},
        fund=FundDecision(
            action="initiate",
            allowed=["pass", "watch", "initiate"],
            kill_criteria=["share_count_increase"],
            thesis="The mandate allows initiate.",
        ),
    )
    row.scores = score_row(row)
    updated, _deferred = apply_event(row, "capital_increase")
    assert updated.category == "stalwart"
    assert updated.state == RecordState.stale
    assert updated.weight == 0.02
    assert updated.fund.action == "initiate"


def test_a_going_concern_quote_blocks_initiation():
    row = ClassificationRow(
        ticker="OR.PA",
        category="stalwart",
        category_label="Stalwart",
        state=RecordState.valued,
        pegy=0.4,
        pegy_band="attractive",
        research_confidence="high",
        research=FilingResearch(
            status="read",
            note="read",
            quotes=[
                EvidenceQuote(
                    kind="going_concern",
                    quote="There is substantial doubt about continuing as a going concern.",
                    source="esef annual report",
                )
            ],
        ),
        scores=score_row(ClassificationRow(ticker="OR.PA", category="stalwart", inputs={"eps_cagr_3y": 0.12})),
    )
    assert allowed_actions(row) == ["pass"]


def test_a_committee_draft_outside_the_mandate_is_dropped():
    row = ClassificationRow(
        ticker="FAST.PA",
        category="fast_grower",
        category_label="Fast grower",
        pegy=None,
        pegy_band=None,
        state=RecordState.valued,
        research_confidence="high",
        scores=score_row(ClassificationRow(ticker="FAST.PA", category="fast_grower", pegy=2)),
    )
    assert "initiate" not in allowed_actions(row)
    decision = decide_row(
        row,
        CommitteeOutput(action="initiate", thesis="Buy at 99.", kill_criteria=["not_a_criterion"], conviction="high"),
    )
    assert decision.action == "watch"
    assert "99" not in decision.thesis
    assert all(item in KILL_MENU for item in decision.kill_criteria)


def test_fewer_than_eight_initiations_are_not_grossed_up():
    row = ClassificationRow(
        ticker="OR.PA",
        category="stalwart",
        country="FR",
        inputs={"average_daily_value": 5},
        fund=FundDecision(action="initiate", allowed=["pass", "watch", "initiate"]),
    )
    book = build_book([row])
    assert book.lines[0].weight == 0.04
    assert book.status == "under_diversified"
    assert book.cash == 0.96
